"""Pricing (23 Dec, user; TRIAL, Creators only): Price tracker, Demand, PO prices. Numbers: core/pricing.py.

Every page checks `pricing.can_see` itself; the menu section and the addresses exist only for Creators (app.py)."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from core import config, indents, order_reader, po_reader, pricing
from core.auth import User
from core.models import fmt_num
from core.schema import PO_FREEZE, PO_PRICES
from core.sheets import SheetError, get_backend
from pages_src import common

PATHS = ("pricing", "pricing-demand", "pricing-pos")
ALL = "All"
SPANS = {"7 days": 7, "14 days": 14, "30 days": 30}
UNIT = {"pc": "per piece", "kg": "per kg", "box": "per box / tray", "pack": "per pack"}
QTY_UNIT = {"pc": "pcs", "kg": "kg", "box": "boxes", "pack": "packs"}
KEEP = "pr_keep"          # the filters stay the same from one Pricing page to the next


def pages(user: User) -> dict:
    return {"pr_track": st.Page(lambda: _guard(user, _tracker), title="Price tracker", icon="🏷️", url_path=PATHS[0]),
            "pr_demand": st.Page(lambda: _guard(user, _demand), title="Demand", icon="📈", url_path=PATHS[1]),
            "pr_pos": st.Page(lambda: _guard(user, _po_prices), title="PO prices", icon="🧾", url_path=PATHS[2])}


def _guard(user: User, page) -> None:
    if not pricing.can_see(user):
        st.info("This page is not available.")
        return
    common.show_flash()
    st.markdown(CSS, unsafe_allow_html=True)
    page(user)


def _load():
    """(current indent rows, POs, prices, PO list), all from the app's cached tabs."""
    try:
        rows = indents.current_rows(indents.read_lines())
        po_all = indents._cached_tab(PO_FREEZE)
        prices = pricing.latest(indents._cached_tab(PO_PRICES), po_all)
    except SheetError as e:
        common.sheet_error(e, "Data could not be loaded.")
        st.stop()
    return rows, prices, pricing.po_table(indents.live_pos(po_all), rows, prices)


def _title(text: str, sub: str) -> None:
    st.markdown(f"<div class='pr-ttl'>{escape(text)}<span>{escape(sub)}</span></div>", unsafe_allow_html=True)


def _filters(page: str, cities: list[str], parents: list[str], product: bool = True) -> tuple[str, str, str, str, str]:
    """Delivery days, City, Customer, Product in one row. Returns (from, to, city, customer, product), '' = all."""
    today, keep, s = config.now_ist().date(), st.session_state.setdefault(KEEP, {}), st.session_state
    end = today + timedelta(days=1)                           # tomorrow's orders are placed today
    k = {x: f"pr_{page}_{x}" for x in ("span", "a", "b", "city", "cust", "prod")}
    opts = {"city": [ALL, *cities], "cust": [ALL, *pricing.customers()], "prod": [ALL, *parents]}
    if k["a"] not in s:
        s[k["span"]] = keep.get("span", "7 days")
        s[k["a"]], s[k["b"]] = keep.get("a", end - timedelta(days=6)), keep.get("b", end)
    for x, o in opts.items():
        if s.get(k[x]) not in o:
            s[k[x]] = keep.get(x) if keep.get(x) in o else ALL

    def on_span():
        if s.get(k["span"]) in SPANS:
            s[k["a"]], s[k["b"]] = end - timedelta(days=SPANS[s[k["span"]]] - 1), end

    def on_dates():
        s[k["span"]] = None

    with st.container(key=f"pr_bar_{page}"):
        c = st.columns([1.75, 1, 1, 1.25, 1.05] + ([1.15] if product else []), vertical_alignment="bottom", gap="small")
        c[0].segmented_control("Delivery days", list(SPANS), key=k["span"], on_change=on_span)
        a = c[1].date_input("From", key=k["a"], format="DD-MM-YYYY", on_change=on_dates)
        b = c[2].date_input("To", key=k["b"], format="DD-MM-YYYY", on_change=on_dates)
        city = c[3].selectbox("City", opts["city"], key=k["city"])
        cust = c[4].selectbox("Customer", opts["cust"], key=k["cust"])
        prod = c[5].selectbox("Product", opts["prod"], key=k["prod"]) if product else ALL
    keep.update(span=s[k["span"]], a=a, b=b, city=city, cust=cust)
    if product:
        keep["prod"] = prod
    if a > b:
        a, b = b, a
    clean = lambda v: "" if v == ALL else v  # noqa: E731
    return a.isoformat(), b.isoformat(), clean(city), clean(cust), clean(prod)


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%a}<br>{d.day} {d:%b}"


def _rs(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v < 1000 else f"{v:,.0f}"


def _lakh(v: float) -> str:
    return f"₹{v / 1e7:,.2f} Cr" if v >= 1e7 else f"₹{v / 1e5:,.2f} L" if v >= 1e5 else f"₹{v:,.0f}"


def _tiles(items: list[tuple[str, str, str, str]]) -> None:
    st.markdown("<div class='pr-tiles'>" + "".join(
        f"<div class='pr-tile {tone}'><div class='l'>{escape(a)}</div><div class='v'>{escape(v)}</div>"
        f"<div class='s'>{escape(sub)}</div></div>" for a, v, sub, tone in items) + "</div>", unsafe_allow_html=True)


def _table(head: list[str], body: list[list[str]], left: int) -> None:
    """A compact table; the first `left` columns are text. Cells are ready HTML."""
    st.markdown("<div class='pr-wrap'><table class='pr-t'><thead><tr>"
                + "".join(f"<th class='{'x' if i < left else ''}'>{h}</th>" for i, h in enumerate(head))
                + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join(f"<td class='{'x' if i < left else ''}'>{v}</td>" for i, v in enumerate(r))
                          + "</tr>" for r in body) + "</tbody></table></div>", unsafe_allow_html=True)


def _chg(v: float | None) -> str:
    if v is None:
        return "<span class='mut'>–</span>"
    if abs(v) < 0.005:
        return "<span class='mut'>same</span>"
    return f"<span class='{'up' if v > 0 else 'dn'}'>{'▲' if v > 0 else '▼'} {_rs(abs(v))}</span>"


def _choices(rows: pd.DataFrame) -> tuple[list[str], list[str]]:
    from core import dashboard
    r = rows[rows["customer"].map(pricing.tracked) != ""] if not rows.empty else rows
    if r.empty:
        return [], []
    return sorted({str(x) for x in r["city"] if str(x).strip()}, key=dashboard.rank), \
        sorted({str(x) for x in r["parent_sku"] if str(x).strip()})


# ------------------------------------------------------------------ Price tracker

@st.fragment
def _tracker(user: User) -> None:
    rows, prices, pos = _load()
    _title("Price tracker", "Price on each PO by delivery day · Zepto, Swiggy, Zomato, Flipkart")
    cities, parents = _choices(rows)
    a, b, city, cust, prod = _filters("track", cities, parents)
    got, plist = pricing.pick(prices, a, b, city, cust, prod), pricing.pick(pos, a, b, city, cust)
    n_in = int((plist["status"] == "Prices in").sum()) if not plist.empty else 0
    day = pricing.daily(got, pricing.KEYS)
    mv = pricing.moves(day, pricing.KEYS)
    up, down = sum(1 for m in mv if (m["change"] or 0) > 0), sum(1 for m in mv if (m["change"] or 0) < 0)
    _tiles([("PO value", _lakh(got["value"].sum()) if not got.empty else "–", "of the POs with prices", ""),
            ("Items with a price", str(len(mv)), "city · customer · item", ""),
            ("Price up / down", f"{up} / {down}", "latest PO day vs the one before", ""),
            ("POs with prices", f"{n_in} of {len(plist)}", "all in" if n_in == len(plist) else
             f"{len(plist) - n_in} still to add", "good" if plist.empty or n_in == len(plist) else "warn")])
    if n_in < len(plist) and "pr_pos" in common.PAGES:
        c = st.columns([4, 1.2], vertical_alignment="center")
        c[0].caption(f"{len(plist) - n_in} PO(s) of these days have no prices yet, so the figures below are incomplete.")
        if c[1].button("Add PO prices", icon=":material/add:", type="primary", width="stretch", key="pr_go"):
            st.switch_page(common.PAGES["pr_pos"])
    if got.empty:
        st.info("No prices for these filters yet. Prices come in when a PO file is uploaded, or add past PO files on **PO prices**.")
        return
    t1, t2 = st.tabs(["Price by day", "Same product, by customer"])
    with t1:
        days = sorted(got["delivery_date"].unique())
        head = ["Item", "City", "Customer", "Latest", "Change", *[_day(d) for d in days], "Low – high", "PO qty"]
        body = []
        for m in mv:
            cells, before = [], None
            for d in days:
                r = m["days"].get(d)
                if r is None:
                    cells.append("<span class='mut'>·</span>")
                    continue
                cls = "" if before is None or abs(r["avg"] - before) < 0.005 else "up" if r["avg"] > before else "dn"
                txt = _rs(r["avg"]) if r["hi"] - r["lo"] < 0.005 else f"{_rs(r['lo'])}–{_rs(r['hi'])}"
                cells.append(f"<span class='{cls}' title='{escape(fmt_num(r['qty']))} on PO'>{txt}</span>")
                before = r["avg"]
            body.append([f"{escape(m['item'])}<small>{escape(m['parent_sku'])}</small>", escape(_short(m["city"])),
                         escape(m["customer"]), f"<b>₹{_rs(m['last']['avg'])}</b>", _chg(m["change"]), *cells,
                         f"{_rs(m['lo'])} – {_rs(m['hi'])}", fmt_num(m["qty"])])
        _table(head, body, 3)
        st.caption("₹ per pack, as printed on the PO. Green = higher than the PO before it, red = lower. "
                   "Two figures (55–57) = POs of that day at different prices. **Latest** and **Change** use the average, weighted by qty.")
        st.download_button("Download (CSV)", data=lambda: got.drop(columns=["key"]).to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"PO_prices_{a}_to_{b}.csv", mime="text/csv", on_click="ignore", key="pr_csv")
    with t2:
        _compare(got)


def _short(city: str) -> str:
    from core import dashboard
    return dashboard.short(city)


def _compare(got: pd.DataFrame) -> None:
    """₹ per piece / kg: packs of different sizes side by side, one column per customer (average over the days)."""
    d = got.copy()
    d["product"] = [p + (f" · {v}" if v else "") for p, v in zip(d["parent_sku"], d["variety"].fillna("").astype(str))]
    custs = [c for c in pricing.customers() if c in set(d["customer"])]
    body = []
    for (prod, unit), g in d.groupby(["product", "unit"], sort=True):
        w = g.assign(_q=g["qty"] * g["per"])
        by = {c: x["value"].sum() / x["_q"].sum() for c, x in w.groupby("customer")}
        best = max(by.values()) if len(by) > 1 else None
        cells = [("<span class='mut'>–</span>" if c not in by else
                  f"<b class='up'>{_rs(by[c])}</b>" if best is not None and by[c] == best else _rs(by[c])) for c in custs]
        gap = _rs(best - min(by.values())) if best is not None else "<span class='mut'>–</span>"
        body.append([escape(prod), UNIT[unit], *cells, gap])
    _table(["Product", "₹", *custs, "Gap"], body, 2)
    st.caption("Average of the days chosen, weighted by quantity. Green = the customer paying the most. Sizes and grades "
               "inside a product are mixed, so read a gap as a pointer, not as proof. Gram packs use the pack weight "
               "in the name (200-250gm = 225 g).")


# ------------------------------------------------------------------ Demand

@st.fragment
def _demand(user: User) -> None:
    rows, prices, pos = _load()
    _title("Demand", "What each customer asked for (indent) and ordered (PO), by delivery day")
    cities, parents = _choices(rows)
    a, b, city, cust, prod = _filters("dem", cities, parents)
    near = rows[(rows["delivery_date"].astype(str) >= a) & (rows["delivery_date"].astype(str) <= b)] if not rows.empty else rows
    dem = pricing.pick(pricing.demand(near, pos), a, b, city, cust, prod)
    if dem.empty:
        st.info("No indents for these filters.")
        return
    c = st.columns([1.3, 1.3, 2.4], vertical_alignment="bottom")
    what = c[0].segmented_control("Quantity", ["Indent", "PO"], default="Indent", key="pr_what") or "Indent"
    view = c[1].segmented_control("Rows", ["Product", "Item"], default="Product", key="pr_view") or "Product"
    col = "asked" if what == "Indent" else "po"
    dem = dem.assign(q=dem[col] * (dem["per"] if view == "Product" else 1.0))
    by = ["parent_sku", "unit"] if view == "Product" else ["item", "city", "customer"]
    days = sorted(dem["delivery_date"].unique())
    today = config.now_ist().date().isoformat()
    body = []
    for key, g in sorted(dem.groupby(by), key=lambda kv: (-kv[1]["q"].sum() if view == "Item" else 0, kv[0])):
        per = g.groupby("delivery_date")["q"].sum()
        tot = per.sum()
        if tot <= 0:
            continue
        cells = [fmt_num(round(per.get(d, 0.0))) if per.get(d, 0.0) else "<span class='mut'>·</span>" for d in days]
        lead = [escape(key[0]), QTY_UNIT[key[1]]] if view == "Product" else \
            [escape(key[0]), escape(_short(key[1])), escape(key[2])]
        body.append([*lead, *cells, f"<b>{fmt_num(round(tot))}</b>", fmt_num(round(tot / len(days)))])
    left = 2 if view == "Product" else 3
    _table([*(["Product", "Unit"] if left == 2 else ["Item (packs)", "City", "Customer"]),
            *[_day(d) for d in days], "Total", "Avg / day"], body, left)
    st.caption(("Packs are turned into pieces / kg by the size in the item name. " if left == 2 else "")
               + ("Days still waiting for POs show less than the final PO qty. " if what == "PO" else "")
               + ("Today and later can still change." if days[-1] >= today else ""))
    _chart(dem, pricing.pick(prices, a, b, city, cust, prod), what)


def _chart(dem: pd.DataFrame, got: pd.DataFrame, what: str) -> None:
    """One product: quantity per day over the price per day, on the same days (two charts, never two scales in one)."""
    import altair as alt
    col = "asked" if what == "Indent" else "po"
    d = dem.assign(base=dem[col] * dem["per"])
    top = d.groupby(["parent_sku", "unit"])["base"].sum().sort_values(ascending=False)
    # the products with prices first, so the chart opens on one that can show both
    priced = set(zip(got["parent_sku"], got["unit"])) if not got.empty else set()
    opts = sorted([k for k in top.index if top[k] > 0], key=lambda k: (k not in priced, -top[k]))
    if not opts:
        return
    st.markdown("#### Quantity and price together")
    k = st.selectbox("Product", opts, format_func=lambda k: f"{k[0]} · {QTY_UNIT[k[1]]}", key="pr_chart")
    qty = d[(d["parent_sku"] == k[0]) & (d["unit"] == k[1])].groupby(["delivery_date", "customer"], as_index=False)["base"].sum()
    custs = pricing.customers()
    scale = alt.Scale(domain=custs, range=COLOURS[:len(custs)])
    days = sorted(d["delivery_date"].unique())
    x = alt.X("delivery_date:O", sort=days, scale=alt.Scale(domain=days), title=None,
              axis=alt.Axis(labelAngle=0, labelOverlap=True, labelExpr="slice(datum.value, 8, 10) + '/' + slice(datum.value, 5, 7)"))
    colour = alt.Color("customer:N", scale=scale, legend=alt.Legend(title=None, orient="top"))
    bars = alt.Chart(qty).mark_bar(size=22 if len(days) <= 14 else 12).encode(
        x=x, y=alt.Y("base:Q", title=f"{what} qty ({QTY_UNIT[k[1]]})"), color=colour,
        tooltip=[alt.Tooltip("delivery_date:N", title="Day"), "customer:N", alt.Tooltip("base:Q", title="Qty", format=",.0f")]
    ).properties(height=210)
    p = pricing.daily(got[(got["parent_sku"] == k[0]) & (got["unit"] == k[1])], ["customer"], "unit_price") \
        if not got.empty else pd.DataFrame()
    if p.empty:
        st.altair_chart(bars, width="stretch")
        st.caption("No prices for this product in these days yet: add its PO files on **PO prices**.")
        return
    line = alt.Chart(p).mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2).encode(
        x=x, y=alt.Y("avg:Q", title=f"₹ {UNIT[k[1]]}", scale=alt.Scale(zero=False, nice=True)), color=colour,
        tooltip=[alt.Tooltip("delivery_date:N", title="Day"), "customer:N", alt.Tooltip("avg:Q", title="₹", format=",.2f")]
    ).properties(height=190)
    st.altair_chart(alt.vconcat(bars, line).resolve_scale(color="shared"), width="stretch")


# ------------------------------------------------------------------ PO prices

@st.cache_data(show_spinner=False, max_entries=300, ttl=3600)
def _read_file(data: bytes) -> dict:
    r = po_reader.read_pdf(data)
    who = order_reader.whose(r.text, {c: v for c, v in config.customer_aliases().items() if c in pricing.customers()}
                             | {"Zomato": ["zomato", "hyperpure"]})
    return {"lines": r.lines, "number": r.po_number, "date": r.delivery_date, "checks": r.checks,
            "customer": next(iter(who)) if len(who) == 1 else ""}


def match_file(name: str, got: dict, pos: pd.DataFrame) -> dict:
    """The PO in the app this file belongs to (by PO number, else file name); {} when it is not there."""
    if pos.empty:
        return {}
    key = pricing.po_key(got["number"]) if got["number"] else ""
    m = pos[pos["key"] == key] if key else pos.iloc[0:0]
    if got["customer"] and len(m):
        m = m[m["customer"] == got["customer"]]
    if not len(m):
        m = pos[pos["file"].str.casefold() == name.strip().casefold()]
    return m.iloc[0].to_dict() if len(m) else {}


def _po_prices(user: User) -> None:
    rows, prices, pos = _load()
    _title("PO prices", "Add PO files to read their prices; nothing on the indents changes")
    cities, parents = _choices(rows)
    with st.container(border=True):
        n = st.session_state.get("pr_up_n", 0)
        files = st.file_uploader("PO files (PDF), as many as you like", type=["pdf"], accept_multiple_files=True,
                                 key=f"pr_files_{n}")
        if files:
            _review(user, files, rows, prices, pos, cities, parents)
        else:
            st.caption("Past POs and POs uploaded on the live app: drop their PDFs here. City, customer, delivery point and "
                       "date come from the PO already in the app, found by its number.")
    _po_list(user, rows, pos, cities, parents)


def _review(user: User, files, rows, prices, pos, cities, parents) -> None:
    seen, recs, bar = set(), [], st.progress(0.0, "Reading the POs…")
    have = set(zip(prices["customer"], prices["key"])) if not prices.empty else set()
    for i, f in enumerate(files):
        got = _read_file(f.getvalue())
        bar.progress((i + 1) / len(files), f"Reading the POs… {i + 1} of {len(files)}")
        hit = match_file(f.name, got, pos)
        cust = hit.get("customer") or got["customer"]
        key = (cust, hit.get("key") or pricing.po_key(got["number"], f.name))
        priced = [x for x in got["lines"] if pricing.line_price(x)]
        if key in seen:
            note = "Same PO twice: skipped"
        elif not priced:
            note = "No prices found in this file" if got["lines"] else "Could not read the item lines"
        elif key in have:
            note = "Already in: replaces it"
        elif hit:
            note = "Ready"
        else:
            note = "Not in the app: fill city, customer and date"
        ok = bool(priced) and key not in seen
        seen.add(key)
        recs.append({"Add": ok and key not in have, "File": f.name, "PO number": hit.get("po_number") or got["number"],
                     "Customer": cust or None, "City": hit.get("city") or None, "Delivery point": hit.get("store", ""),
                     "Delivery date": pd.to_datetime(hit.get("delivery_date") or got["date"] or None).date()
                     if (hit.get("delivery_date") or got["date"]) else None,
                     "Items": len(got["lines"]), "Priced": len(priced),
                     "Value": sum(pricing.line_price(x) * x.qty for x in priced),
                     "Note": note + (" · check: " + got["checks"][0] if priced and got["checks"] else ""),
                     "_got": got, "_hit": hit, "_ok": ok})
    bar.empty()
    show = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in recs])
    ed = st.data_editor(
        show, hide_index=True, width="stretch", key=f"pr_rev_{st.session_state.get('pr_up_n', 0)}_{len(files)}",
        disabled=["File", "Delivery point", "Items", "Priced", "Value", "Note"],
        column_config={"Customer": st.column_config.SelectboxColumn(options=pricing.customers()),
                       "City": st.column_config.SelectboxColumn(options=cities),
                       "Delivery date": st.column_config.DateColumn(format="DD-MM-YYYY"),
                       "Value": st.column_config.NumberColumn(format="₹%.0f"),
                       "Note": st.column_config.TextColumn(width="large")})
    chosen = [(e, r) for e, r in zip(ed.to_dict("records"), recs) if e["Add"] and r["_ok"]]
    bad = [e["File"] for e, _ in chosen if not e["Customer"] or not e["City"] or pd.isna(e["Delivery date"])]
    if bad:
        st.warning("Fill customer, city and delivery date (or untick): " + ", ".join(bad))
    if st.button(f"Save prices of {len(chosen)} PO(s)", type="primary", icon=":material/save:",
                 disabled=not chosen or bool(bad), key="pr_save"):
        from pages_src.indent_actions import _item_map
        out, at = [], config.now_iso()
        for e, r in chosen:
            hit, cust = r["_hit"], e["Customer"]
            info = pricing.sku_info(rows, cust)
            po_qty = hit.get("qty_json") if hit and hit.get("customer") == cust else None
            lines, links = r["_got"]["lines"], _item_map(cust)
            if po_qty:
                skus = pricing.assign(lines, po_qty, links)
            else:
                names = sorted({str(x) for x in rows.loc[(rows["customer"].map(pricing.tracked) == cust)
                                                         & (rows["city"] == e["City"]), "customer_sku_name"]})
                import copy
                skus = [x.sku if x.how in ("map", "name") else ""
                        for x in po_reader.match(copy.deepcopy(lines), names, links)]
            head = {"delivery_date": e["Delivery date"].isoformat(), "city": e["City"], "customer": cust,
                    "store": hit.get("store", ""), "indent_id": hit.get("indent_id", ""),
                    "po_number": str(e["PO number"] or "").strip(), "po_file_name": e["File"]}
            out += pricing.rows_for(lines, skus, head=head, info=info, parents=parents, by=user.email, at=at, source="File")
        _save(out, f"Prices of {len(chosen)} PO(s) saved ({len(out)} items).")


def _save(out: list[dict], msg: str) -> None:
    try:
        with st.spinner("Saving…"):
            get_backend().append_dicts(PO_PRICES, out)
    except SheetError as e:
        st.error(f"Not saved. {e}")
        return
    st.session_state["pr_up_n"] = st.session_state.get("pr_up_n", 0) + 1       # an empty upload box again
    common.flash("success", msg)
    st.rerun()


def _po_list(user: User, rows, pos, cities, parents) -> None:
    st.markdown("#### POs in the app")
    a, b, city, cust, _ = _filters("pos", cities, parents, product=False)
    p = pricing.pick(pos, a, b, city, cust)
    if p.empty:
        st.info("No POs for these filters.")
        return
    n = p["status"].value_counts()
    opts = [x for x in ("Add file", "Type prices", "Prices in") if n.get(x)]
    st.session_state.setdefault("pr_status", None)
    if st.session_state["pr_status"] not in opts:
        st.session_state["pr_status"] = None
    st_ = st.pills("Status", opts, key="pr_status", format_func=lambda x: f"{x} · {n[x]}")
    if st_:
        p = p[p["status"] == st_]
    p = p.reset_index(drop=True)
    show = pd.DataFrame({"Delivery date": pd.to_datetime(p["delivery_date"]).dt.date, "City": p["city"],
                         "Customer": p["customer"], "Delivery point": p["store"], "PO number": p["po_number"],
                         "PO file": p["file"], "Items": p["items"], "PO qty": p["qty"], "Value": p["value"].astype(float),
                         "Prices": p["status"]})
    st.caption("**Add file** = the PO came as a file: drop that PDF above. **Type prices** = it was typed, so there is no file. "
               "Tick a PO to type or correct its prices.")
    ev = st.dataframe(show, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"pr_list_{st.session_state.get('pr_up_n', 0)}_{a}_{b}_{city}_{cust}_{st_}",
                      column_config={"Delivery date": st.column_config.DateColumn(format="DD-MM-YYYY"),
                                     "Value": st.column_config.NumberColumn(format="₹%.0f")})
    if ev.selection.rows and ev.selection.rows[0] < len(p):
        _type_prices(user, p.iloc[ev.selection.rows[0]].to_dict(), rows, parents)


def _type_prices(user: User, po: dict, rows, parents) -> None:
    raw = pricing.latest(indents._cached_tab(PO_PRICES))
    old = raw[(raw["customer"] == po["customer"]) & (raw["key"] == po["key"])]
    was = {str(k).casefold(): v for k, v in zip(old["item"], old["price"])}
    items = [(k, q) for k, q in po["qty_json"].items() if q > 0]
    st.markdown(f"**{po['customer']} · {po['store']} · PO {po['po_number'] or 'without a number'}**")
    ed = st.data_editor(pd.DataFrame({"Item": [k for k, _ in items], "PO qty": [q for _, q in items],
                                      "Price ₹": [was.get(" ".join(k.split()).casefold()) for k, _ in items]},
                                     ).astype({"Price ₹": "float64"}),
                        hide_index=True, width="stretch", disabled=["Item", "PO qty"],
                        key=f"pr_type_{po['customer']}_{po['key']}_{po['indent_id']}",
                        column_config={"Price ₹": st.column_config.NumberColumn(min_value=0.0, format="%.2f")})
    left = int((ed["Price ₹"].fillna(0) <= 0).sum())
    if left:
        st.caption(f"{left} item(s) without a price will be left out.")
    # a PO line kept under its own name (not one of the items above) stays as it is when the rest is corrected
    names = {" ".join(k.split()).casefold() for k, _ in items}
    if st.button("Save these prices", type="primary", icon=":material/save:", key="pr_type_save", disabled=left == len(ed)):
        lines = [po_reader.POLine(name=r["Item"], qty=float(r["PO qty"]), unit_cost=float(r["Price ₹"]))
                 for r in ed.to_dict("records") if pd.notna(r["Price ₹"]) and r["Price ₹"] > 0]
        extra = old[~old["item"].str.casefold().isin(names)]
        lines += [po_reader.POLine(name=r["item"], qty=r["qty"], unit_cost=r["price"]) for r in extra.to_dict("records")]
        skus = [x.name if " ".join(x.name.split()).casefold() in names else "" for x in lines]
        head = {k: po[k] for k in ("delivery_date", "city", "customer", "store", "indent_id", "po_number")}
        out = pricing.rows_for(lines, skus, head={**head, "po_file_name": po["file"] or "No PO file (typed in the app)"},
                               info=pricing.sku_info(rows, po["customer"]), parents=parents, by=user.email,
                               at=config.now_iso(), source="Typed")
        _save(out, f"PO {po['po_number']}: {len(out)} price(s) saved.")


COLOURS = ["#1c6b49", "#d9822b", "#3b6fb6", "#8a5aa8", "#5b6b62", "#b0413e"]
CSS = """<style>
.pr-ttl{font-size:1.5rem;font-weight:700;line-height:1.1;color:#1f2a24;margin:.2rem 0 .5rem}
.pr-ttl span{display:block;font-size:.85rem;font-weight:400;color:#5b6b62;margin-top:4px}
.pr-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:.6rem 0 .8rem}
.pr-tile{background:#1f2328;border-radius:14px;padding:.7rem .95rem}
.pr-tile .l{font-size:.8rem;color:#c9d1d9;font-weight:600}.pr-tile .s{font-size:.78rem;color:#9da7b1}
.pr-tile .v{font-size:1.6rem;font-weight:700;line-height:1.25;color:#6cb6ff;font-variant-numeric:tabular-nums}
.pr-tile.good .v{color:#3fb950}.pr-tile.warn .v{color:#e3b341}
.pr-wrap{overflow:auto;max-height:600px;border:1px solid #d6e2dc;border-radius:12px;background:#fff;margin:.3rem 0 .4rem}
.pr-t{width:100%;border-collapse:separate;border-spacing:0;font-size:.88rem;margin:0}
.pr-t th{position:sticky;top:0;z-index:2;background:#f3f7f5;color:#4a5a51;font-size:.78rem;font-weight:600;line-height:1.2;
  text-align:right;padding:7px 9px;border:0;border-bottom:1px solid #d6e2dc;white-space:nowrap}
.pr-t td{text-align:right;padding:6px 9px;border:0;border-bottom:1px solid #eef3f0;color:#1f2a24;white-space:nowrap;
  font-variant-numeric:tabular-nums}
.pr-t th.x,.pr-t td.x{text-align:left}
.pr-t td:first-child{white-space:normal;min-width:200px;position:sticky;left:0;background:#fff;z-index:1}
.pr-t th:first-child{left:0;z-index:3}
.pr-t td small{display:block;color:#5b6b62;font-size:.76rem}
.pr-t tr:last-child td{border-bottom:0}
.pr-t .up{color:#17734a;font-weight:600}.pr-t .dn{color:#b3261e;font-weight:600}.pr-t .mut{color:#97a39c}
@media (max-width:700px){.pr-tiles{grid-template-columns:1fr 1fr}.pr-tile .v{font-size:1.25rem}
  .pr-t td:first-child{min-width:130px}}
</style>"""
