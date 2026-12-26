"""7 Dec (user, Mumbai; Chennai from 12 Dec): one Zepto indent file with a qty column per store (MH-1, MH-2 …) makes one
indent per store in one go. Each item gets one remark (the day's spec), shared by every store.

Zepto Mumbai file: Article Name | UOM | … | MH-1 | MH-2 | Total Indent | EAN | … | Supply Type | Supply Date.
Zepto Chennai file (12 Dec): Product Code | EAN | Product Name | UOM | Pack Date | MH1 | Inward Type |
MH3 | Inward Type | MH4 | Inward Type (MH1 / MH3 / MH4 -> Zepto MH1 / MH3 / MH4).
Zepto Delhi file (15 Dec, CSV, one store a file): Date ('15 Dec Day' / '15 Dec Night') | MH Code | EAN |
Product Name | UOM | ... | To be Allocated (= qty) | SHIFT. Day -> 'Gurgaon Day', Night -> 'Gurgaon Night'
(the shift is read from the Date column, else the file name).
Lines are matched to our Zepto SKU names: saved link (PO_Item_Map, by EAN or name) → our style
('Kiwi Green - 3 PIECE' → '3PC - Kiwi Green') → close name (yellow). 23 Dec: anything else is a new SKU, added to
the list on Submit, and a spec / remarks column of the file fills the spec (core/new_skus.py).

26 Dec (user): VH WAYKAR (Pune) sends one file for several companies: INDENT DATE on top, then LOCATION | COMPANY NAME |
PRODUCT NAME | SPECIFICATIONS / ORIGIN | (SPEC) | UOM | INDENT QTY. Each company is a delivery point with its own indent
(`read_company`); a company that is not a delivery point yet is added on Submit."""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime

import pandas as pd
import streamlit as st

from core import config, indents, master_add, new_skus, po_reader
from core.masters import Masters
from core.models import IndentHeader, IndentLine, clean_remark
from core.sheets import SheetError, get_backend
from pages_src import common, state

KEY = "zm_file"            # session: {"hash", "name", "file": StoreFile}
STORE_COL = re.compile(r"^mh\d+$")


@dataclass
class StoreFile:
    names: list[str] = field(default_factory=list)          # 'Kiwi Green - 3 PIECE'
    codes: list[str] = field(default_factory=list)          # EAN
    qty: dict[str, list[float]] = field(default_factory=dict)   # 'MH-1' -> qty per item
    remarks: list[str] = field(default_factory=list)        # the file's spec / remarks column ('' = none)
    company: bool = False                                    # a company-wise file (read_company)
    day: str = ""                                            # the date written on top of it
    total: float = 0.0                                       # its own total row
    other: list[str] = field(default_factory=list)          # lines of another location, left out


def _norm(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").casefold())


def _num(v) -> float:
    try:
        f = float(v)
        return 0.0 if f != f else f
    except (TypeError, ValueError):
        return 0.0


def _txt(v) -> str:
    """A table cell as text; blank / None / NaN -> ''."""
    try:
        if v is None or pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    t = " ".join(str(v).split())
    return "" if t.casefold() in ("nan", "none") else t


def shift_of(*texts: str) -> str:
    """'Day' / 'Night' from '15 Dec Night' or 'Indent_KW-49_15_Dec_Day.csv' ('' = not said)."""
    for t in texts:
        w = set(re.split(r"[^a-z]+", str(t or "").casefold()))
        if "night" in w:
            return "Night"
        if "day" in w:
            return "Day"
    return ""


def read(data: bytes, file_name: str = "") -> StoreFile | None:
    """None when the file is not a store-wise Zepto file (no 'MH-n' columns, no Delhi 'To be Allocated')."""
    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
    except Exception:  # noqa: BLE001 - not Excel: try CSV (Zepto's newer download)
        sheets = None
        for enc in ("utf-8-sig", "latin-1"):
            try:
                sheets = {"csv": pd.read_csv(io.BytesIO(data), header=None, dtype=object,
                                             sep=None, engine="python", encoding=enc)}
                break
            except Exception:  # noqa: BLE001
                continue
        if sheets is None:
            return None
    for raw in sheets.values():
        values = raw.values.tolist()
        for h in range(min(10, len(values))):
            head = [_norm(x) for x in values[h]]
            name_i = next((i for i, x in enumerate(head) if x in ("articlename", "productname", "itemname")), None)
            cols = [(i, str(values[h][i]).strip()) for i, x in enumerate(head) if STORE_COL.match(x)]
            if name_i is not None and not cols and "tobeallocated" in head:
                # 15 Dec (user, Delhi): one store a file; the qty is 'To be Allocated', the store the shift
                date_i = head.index("date") if "date" in head else None
                first = next((r for r in values[h + 1:] if date_i is not None and date_i < len(r)
                              and _txt(r[date_i])), None)
                shift = shift_of(_txt(first[date_i]) if first else "", file_name)
                if shift:
                    cols = [(head.index("tobeallocated"), shift)]
            if name_i is None or not cols:
                continue
            uom = head.index("uom") if "uom" in head else None
            ean = head.index("ean") if "ean" in head else None
            rem = new_skus.remark_columns(head)
            out = StoreFile(qty={c: [] for _, c in cols})
            for row in values[h + 1:]:
                get = lambda i: row[i] if i is not None and i < len(row) else None  # noqa: E731
                name = " ".join(str(get(name_i) or "").split())
                if not name or name.casefold() == "nan":
                    continue
                q = [_num(get(i)) for i, _ in cols]
                if not any(q):
                    continue
                u = " ".join(str(get(uom) or "").split()) if uom is not None else ""
                code = get(ean)
                code = str(int(code)) if isinstance(code, float) and code == code else str(code or "").strip()
                out.names.append(f"{name} - {u}" if u and u.casefold() != "nan" else name)
                out.codes.append("" if code.casefold() == "nan" else code)
                out.remarks.append(new_skus.remark_of([_txt(get(i)) for i in rem]))
                for (_, c), v in zip(cols, q):
                    out.qty[c].append(v)
            return out
    return None


NO_COMPANY = "No company name"


def _nice(text: str) -> str:
    """'BLOOM AVOCADO' -> 'Bloom Avocado' (only when it is all capitals)."""
    t = " ".join(str(text).split())
    return " ".join(w if len(w) <= 2 else w.capitalize() for w in t.split()) if t.isupper() else t


def read_company(data: bytes, city: str) -> StoreFile | None:
    """26 Dec: the order lines (qty > 0) of a company-wise file; None when no tab has company + product + qty heads."""
    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
    except Exception:  # noqa: BLE001 - not an Excel file
        return None
    for raw in sheets.values():
        values = raw.values.tolist()
        for h in range(min(10, len(values))):
            head = [_norm(x) for x in values[h]]
            at = lambda *names: next((head.index(n) for n in names if n in head), None)  # noqa: E731
            ci, ni, qi = at("companyname", "company"), at("productname", "itemname", "articlename"), \
                at("indentqty", "qty", "quantity", "orderqty")
            if ci is None or ni is None or qi is None:
                continue
            ui, li, spec = at("uom", "unit"), at("location", "city"), new_skus.remark_columns(head)
            spec += [i for i, x in enumerate(head) if x.startswith("specification") and i not in spec]
            out = StoreFile(company=True)
            top = [c for r in values[:h] for c in r if isinstance(c, (datetime, date)) and not pd.isna(c)]
            out.day = top[0].strftime("%Y-%m-%d") if top else ""
            rows = []
            for row in values[h + 1:]:
                get = lambda i: _txt(row[i]) if i is not None and i < len(row) else ""  # noqa: E731
                name, q = get(ni), _num(row[qi] if qi < len(row) else None)
                if q <= 0:
                    continue
                if not name:
                    if any(_txt(c).casefold().startswith("total") for c in row):
                        out.total = q
                    continue
                name = _nice(name) + (f" - {get(ui)}" if get(ui) else "")
                where = get(li)
                if where and where.casefold() not in str(city).casefold():
                    out.other.append(f"{name} ({where})")
                    continue
                rows.append((name, _nice(get(ci)) or NO_COMPANY, q, new_skus.remark_of([get(i) for i in spec])))
            first = {}
            for r in rows:
                first.setdefault(r[1].casefold(), r[1])
            out.qty = {c: [q if r_c.casefold() == k else 0.0 for _, r_c, q, _ in rows] for k, c in first.items()}
            out.names, out.codes = [r[0] for r in rows], [""] * len(rows)
            out.remarks = [r[3] for r in rows]
            return out
    return None


def company_points(m: Masters, hdr: IndentHeader, cols: list[str]) -> tuple[dict[str, str], list[str]]:
    """(company -> delivery point, the ones to add on Submit): the point of the same name, else a new one."""
    have = {" ".join(s.split()).casefold(): s for s in m.stores_for(hdr.city, hdr.customer)}
    where = {c: "" if c == NO_COMPANY else have.get(c.casefold(), c) for c in cols}
    return where, [c for c in cols if where[c] and c.casefold() not in have]


def with_points(m: Masters, hdr: IndentHeader, points: list[str]) -> Masters:
    """A copy of the masters that knows the new delivery points, to check the indents before anything is written."""
    if not points:
        return m
    add = pd.DataFrame([{"City": hdr.city, "Customer": hdr.customer, "Store Name": p} for p in points])
    return replace(m, stores=pd.concat([m.stores, add.reindex(columns=m.stores.columns, fill_value="")],
                                       ignore_index=True))


def store_of(column: str, stores: list[str]) -> str:
    """'MH-1' -> 'Zepto MH1' (the Mumbai Zepto store with MH1 in its name); Delhi 'Day' -> 'Gurgaon Day'."""
    want = _norm(column)
    if want in ("day", "night"):
        hits = [s for s in stores if want in re.split(r"[^a-z]+", s.casefold())]
        return hits[0] if len(hits) == 1 else ""
    hits = [s for s in stores if want in _norm(s)]
    return hits[0] if len(hits) == 1 else ""


def match(names: list[str], codes: list[str], ours: list[str], links: dict[str, str]) -> list[str]:
    """Our SKU name per file line ('' = pick by hand)."""
    exact = {" ".join(n.casefold().split()): n for n in ours}
    links = {" ".join(str(k).casefold().split()): v for k, v in links.items()}
    out = []
    for name, code in zip(names, codes):
        got = ""
        for k in (code, name, name.rsplit(" - ", 1)[0]):
            t = links.get(" ".join(str(k or "").casefold().split()))
            if t and " ".join(t.casefold().split()) in exact:
                got = exact[" ".join(t.casefold().split())]
                break
        if not got:
            got = exact.get(" ".join(master_add.new_sku_name(name).casefold().split()), "")
        if not got:
            got = po_reader.suggest(name, ours) or ""
        out.append(got)
    return out


def variety_list(m: Masters, hdr: IndentHeader, items: list[new_skus.Item]) -> list[str]:
    fruits = list(m.parents(hdr.city, hdr.customer)) + [i.parent for i in items if i.parent]
    return sorted({v for p in fruits for v in m.varieties_for(p)}, key=str.casefold)


def spec_notes(items, specs) -> None:
    """24 Dec (user): the file's specs that the estimate cannot use as they are, or that the mapping does not have. Only
    a note: nothing is changed and Submit is not held up."""
    from core import spec_read
    out = []
    for n, (i, t) in enumerate(zip(items, specs), 1):
        if not str(t or "").strip():
            continue
        r = spec_read.read(t, spec_read.mapped_counts(i.parent), i.parent)
        if r.unclear:
            out.append(f"#{n} {i.text}: **{', '.join(r.unclear)}** not clear, not used. Add c or g.")
        if r.unmapped:
            out.append(f"#{n} {i.text}: **{', '.join(r.unmapped)}** is not in the {i.parent} mapping. Used as typed.")
    if out:
        st.caption("Spec in the file:  \n" + "  \n".join(out))


def match_notes(items: list[new_skus.Item], specs: int) -> None:
    """One line over the table: what is new, what to check, and where the spec came from."""
    new = [i.sku for i in items if i.how == "new"]
    ask = [(n, i) for n, i in enumerate(items, 1) if i.how == "check"]
    if new:
        st.info(f"**{len(new)} new SKU(s)**, added to the SKU list when you press Submit: " + ", ".join(new),
                icon=":material/fiber_new:")
    if ask:
        st.warning(f"**{len(ask)} item(s) not in our SKU list (yellow).** In **Our SKU name**, choose **＋ New** to add "
                   "it as a new SKU, or the SKU of ours it is (remembered for the next file).\n\n"
                   + "\n".join(f"- #{n} **{i.text}** · closest name we have: {i.close}" for n, i in ask))
    st.caption(f"Spec read from the file for {specs} of {len(items)} item(s). You can change it." if specs
               else "The file has no spec / remarks column: type the spec for each item.")


def tinted(base: pd.DataFrame, items: list[new_skus.Item]):
    """Yellow = check, blue = new SKU, red = pick our SKU (only the locked columns can carry a colour)."""
    colour = {"check": "background-color:#fff3c4", "new": "background-color:#dcebfb", "red": "background-color:#fbdcd9"}
    return base.style.apply(lambda r: [colour.get(items[r.name].how, "") if c in ("#", "In the file", "Match") else ""
                                       for c in r.index], axis=1)


def save_new(m: Masters, hdr: IndentHeader, rows: list[dict], user) -> Masters | None:
    """Add the new SKUs, then the masters that know them. None = not added (shown), nothing else is saved."""
    if not rows:
        return m
    try:
        with st.spinner("Adding the new SKUs to the list…"):
            names = new_skus.add(get_backend(), hdr.city, hdr.customer, rows, user.email)
    except SheetError as e:
        st.error(f"Not submitted. The new SKUs could not be added to the list: {e}")
        return None
    if names:
        common.flash("info", f"New SKU(s) added for {hdr.customer} · {hdr.city}: " + ", ".join(names))
    from core import masters
    return masters.load_masters()


def learn_picks(customer: str, items: list[new_skus.Item], picked: list[str]) -> None:
    """A SKU of ours picked by hand for a file name is remembered, so the next file matches by itself."""
    rows = [{"Customer": customer, "PO Item Code": i.code, "PO Item Name": i.text, "Customer SKU Name": p,
             "Updated_At": config.now_iso()}
            for i, p in zip(items, picked)
            if p and new_skus.key(p) != new_skus.key(i.sku) and new_skus.key(p) != new_skus.key(i.own)]
    if rows:
        from pages_src.indent_actions import _learn
        _learn(rows)


def _company_notes(hdr: IndentHeader, f: StoreFile, points: list[str]) -> None:
    if points:
        st.info("New delivery point(s), added when you press Submit: " + ", ".join(points), icon=":material/add_location:")
    if f.day and f.day != hdr.delivery_date:
        # the file's date is =TODAY(), the day it was last saved: only a note
        st.caption(f"File dated {date.fromisoformat(f.day):%a %d %b}. The indents are made for "
                   f"{date.fromisoformat(hdr.delivery_date):%a %d %b}, the date chosen above.")
    if f.other:
        st.warning(f"Left out, not for {hdr.city}: " + ", ".join(f.other))
    read_qty = sum(sum(q) for q in f.qty.values())
    if f.total and not f.other and abs(f.total - read_qty) > 0.01:
        st.warning(f"The file's own total is {f.total:g}, the lines add up to {read_qty:g}. Please check the file.")


def _save_points(m: Masters, hdr: IndentHeader, points: list[str]) -> Masters | None:
    """Add the new delivery points to the Customer List. None = not added (shown), no indent is saved."""
    if not points:
        return m
    from core import bulk_import, masters
    try:
        masters.clear_cache()
        have = {s.casefold() for s in masters.load_masters().stores_for(hdr.city, hdr.customer)}
        todo = [p for p in points if p.casefold() not in have]
        if todo:
            bulk_import.add_to_master(get_backend(), [], [{"City": hdr.city, "Customer": hdr.customer, "Store Name": p}
                                                          for p in todo])
    except SheetError as e:
        st.error(f"Not submitted. The new delivery points could not be added: {e}")
        return None
    masters.clear_cache()
    return masters.load_masters()


def applies(hdr: IndentHeader) -> bool:
    if config.company_file_customer(hdr.customer):
        return bool(hdr.city)
    city = " ".join(str(hdr.city or "").split()).casefold()
    words = config.get("multi_store_file_cities", ["Mumbai", "Chennai", "Delhi"])   # Chennai 12 Dec, Delhi 15 Dec
    words = [words] if isinstance(words, str) else list(words or [])
    return bool(city) and any(str(w).casefold() in city for w in words) \
        and str(hdr.customer or "").strip().casefold().startswith("zepto")


def active() -> bool:
    return bool(st.session_state.get(KEY))


def render(m: Masters, user) -> None:
    """The box on Create indent (Mumbai / Chennai · Zepto, new indents only)."""
    hdr = state.header()
    if not applies(hdr) or state.get()["mode"] != "new":
        st.session_state.pop(KEY, None)
        return
    with st.container(border=True, key="zm_box"):
        company = config.company_file_customer(hdr.customer)
        if company:
            st.markdown(f"**{hdr.customer} indent file** · one indent per company (Swiggy, Zepto …) in one go")
        elif "delhi" in str(hdr.city or "").casefold():
            st.markdown("**Zepto indent file (Day or Night)** · one indent for Gurgaon Day / Gurgaon Night")
        else:
            st.markdown("**Zepto file with several stores (MH-1, MH-2 …)** · one indent per store in one go")
        up = st.file_uploader("Indent file (Excel or CSV)", type=["xlsx", "xls"] + ([] if company else ["csv"]),
                              key=f"zm_up_{st.session_state.get('zm_rev', 0)}", label_visibility="collapsed")
        if up is None:
            st.session_state.pop(KEY, None)
            return
        data = up.getvalue()
        h = hashlib.md5(data + str((hdr.city, hdr.customer)).encode()).hexdigest()
        got = st.session_state.get(KEY)
        if not got or got["hash"] != h:
            f = read_company(data, hdr.city) if company else read(data, up.name)
            if company and (f is None or not f.names):
                st.warning("No order lines found. The file needs the columns COMPANY NAME, PRODUCT NAME, UOM and "
                           "INDENT QTY, with a quantity on at least one line." if f is None or not f.other else
                           f"No line of this file is for {hdr.city}: " + ", ".join(f.other[:8]))
                st.session_state.pop(KEY, None)
                return
            if f is None:
                st.warning("This file has no store columns (MH-1, MH-2 …, or Day / Night with 'To be "
                           "Allocated'). Pick one store above and use Attach the order instead.")
                st.session_state.pop(KEY, None)
                return
            st.session_state[KEY] = got = {"hash": h, "name": up.name, "file": f}
        _table(m, user, hdr, got["file"])


@st.fragment
def _table(m: Masters, user, hdr: IndentHeader, f: StoreFile) -> None:
    stores = m.stores_for(hdr.city, hdr.customer)
    cols = list(f.qty)
    where, points = company_points(m, hdr, cols) if f.company else ({c: store_of(c, stores) for c in cols}, [])
    used = [c for c in cols if sum(f.qty[c]) > 0]
    from pages_src.indent_actions import _item_map
    items = new_skus.read_items(m, hdr.city, hdr.customer, f.names, f.codes, _item_map(hdr.customer),
                                f.remarks if f.company else None)
    st.info(f"{'File with ' + str(len(used)) + ' company(s)' if f.company else 'Zepto file with ' + str(len(used)) + ' store(s)'}: "
            + ", ".join(
        f"{c if f.company else c + ' → ' + (where[c] or 'no store found')} ({sum(1 for q in f.qty[c] if q > 0)} items, {sum(f.qty[c]):g})"
        for c in used) + ". One indent is made for each.", icon=":material/library_add:")
    missing_store = [c for c in used if not where[c]]
    if f.company:
        _company_notes(hdr, f, points)
    if missing_store and f.company:
        bad = [n for n, q in zip(f.names, f.qty[NO_COMPANY]) if q > 0]
        st.error("No company name on: " + ", ".join(bad) + ". Fill it in the file and upload it again.")
    elif missing_store:
        st.error(f"No Zepto delivery point in {hdr.city} for {', '.join(missing_store)}. "
                 "Add it with ＋ Add store location above first.")
    var_all = variety_list(m, hdr, items)
    match_notes(items, sum(1 for r in f.remarks if r))
    spec_notes(items, f.remarks)
    base = pd.DataFrame({
        "#": [str(i + 1) for i in range(len(f.names))],
        "In the file": f.names,
        "Our SKU name ✎": [i.shown or None for i in items],
        "Match": [i.label for i in items],
        **{c: [("" if not q else f"{q:g}") if f.company else int(q) if float(q).is_integer() else q for q in f.qty[c]]
           for c in used},
        "Variety ✎": [i.variety or None for i in items],
        "Cux expected quality / variety / spec ✎": list(f.remarks) or [""] * len(f.names),
    })
    ek = f"zm_ed_{st.session_state.get('zm_rev', 0)}"
    # 10 Dec (Akash): a form, so typing a remark does not rerun the page (keystrokes were lost
    # while it reran). Everything is checked when Submit is pressed.
    with st.form(f"zm_form_{st.session_state.get('zm_rev', 0)}", border=False):
        out = st.data_editor(
            tinted(base, items), hide_index=True, width="stretch", num_rows="fixed", key=ek,
            height=35 * (len(base) + 1) + 3,   # every line visible, no scrolling inside the table
            disabled=["#", "In the file", "Match"] + used,
            column_config={"Our SKU name ✎": st.column_config.SelectboxColumn(
                               options=new_skus.options(m, hdr.city, hdr.customer, items), required=True),
                           "Variety ✎": st.column_config.SelectboxColumn(options=var_all),
                           "Cux expected quality / variety / spec ✎": st.column_config.TextColumn(
                               max_chars=200, required=True)})
        st.caption(("" if f.company else "The spec goes to every store's indent. ") + "Choose the SKU where it is blank, and the variety for "
                   "every apple. Nothing is checked or saved until you press Submit.")
        n_st = len([c for c in used if where[c]])
        b = st.columns([1.4, 1, 3])
        go = b[0].form_submit_button(f"Submit {n_st} indent{'s' if n_st != 1 else ''}", type="primary",
                                     icon=":material/send:", width="stretch",
                                     disabled=bool(missing_store or not n_st))
        clear = b[1].form_submit_button("Clear file", width="stretch")
    if clear:
        st.session_state.pop(KEY, None)
        st.session_state["zm_rev"] = st.session_state.get("zm_rev", 0) + 1
        st.rerun()
    if not go:
        return
    errs, per_store = [], {where[c]: [] for c in used if where[c]}
    added: list[dict] = []
    for i in range(len(out)):
        sku = new_skus.picked(_txt(out["Our SKU name ✎"].iloc[i]))      # 13 Dec: a blank cell is NaN, never the text 'nan'
        rem = clean_remark(_txt(out["Cux expected quality / variety / spec ✎"].iloc[i]))
        var = _txt(out["Variety ✎"].iloc[i])
        if not sku:
            errs.append(f"#{i + 1} {items[i].text}: " + ("choose ＋ New, or the SKU of ours it is"
                                                         if items[i].own else "pick our SKU"))
            continue
        row = new_skus.new_row(m, hdr.city, hdr.customer, sku, items[i], rem)
        if row:
            added.append(row)
        parent = row["Parent SKU"] if row else m.parent_of(hdr.city, hdr.customer, sku)
        if not rem:
            errs.append(f"#{i + 1} {sku}: type the spec")
        if not parent:
            errs.append(f"#{i + 1} {items[i].text}: '{sku}' is another item's new name, choose its own")
            continue
        var = var or new_skus.variety_for(m, hdr.city, hdr.customer, sku, parent)   # only one the name / list fixes
        if m.needs_variety(parent) and not var:
            errs.append(f"#{i + 1} {sku}: choose the variety")
        for c in used:
            q = float(f.qty[c][i] or 0)
            if q > 0 and where[c]:
                per_store[where[c]].append(IndentLine(parent_sku=parent, customer_sku_name=sku,
                                                      variety=var if m.needs_variety(parent) else "",
                                                      lot=row["Lot"] if row
                                                      else m.lot_for(hdr.city, hdr.customer, sku),
                                                      qty=q, price=1.0, remarks=rem))
    for store, lines in per_store.items():       # the same SKU twice in one store: add it up
        merged: dict[tuple, IndentLine] = {}
        for x in lines:
            k = (x.customer_sku_name.casefold(), x.variety.casefold())
            if k in merged:
                merged[k] = IndentLine(**{**merged[k].to_dict(), "qty": float(merged[k].qty) + float(x.qty)})
            else:
                merged[k] = x
        per_store[store] = list(merged.values())
    if not hdr.expected_time:
        errs.append("choose the expected delivery time above")
    if not errs:                                 # check every store first: all or nothing
        m2 = with_points(new_skus.with_new(m, hdr.city, hdr.customer, added), hdr, points)
        for store, lines in per_store.items():
            h = IndentHeader(**{**hdr.to_dict(), "store": store})
            errs += [f"{store}: {x}" for x in indents.validate(h, lines, m2, check_date=True)]
    if errs:
        st.error("Not submitted. Fix these and press Submit again: " + " · ".join(errs[:12])
                 + (f" … (+{len(errs) - 12} more)" if len(errs) > 12 else ""))
        return
    m = save_new(m, hdr, added, user)
    if m is None:
        return
    m = _save_points(m, hdr, points)
    if m is None:
        return
    learn_picks(hdr.customer, items, [new_skus.picked(_txt(x)) for x in out["Our SKU name ✎"]])
    made, failed = [], []
    with st.spinner("Saving the indents…"):
        for store, lines in per_store.items():
            h = IndentHeader(**{**hdr.to_dict(), "store": store})
            bad = indents.validate(h, lines, m, check_date=True)
            if bad:
                failed.append(f"{store}: " + " ".join(bad))
                continue
            try:
                made.append(f"**{indents.submit_new(h, lines, user.email)}** {store} ({len(lines)} items)")
            except SheetError as e:   # duplicate, cutoff or sheet error: shown
                failed.append(f"{store}: {e}")
    if made:
        common.flash("success", "Submitted: " + " · ".join(made))
    if failed:
        common.flash("error", "Not submitted: " + " · ".join(failed))
    if made and not failed:
        st.session_state.pop(KEY, None)
        st.session_state["zm_rev"] = st.session_state.get("zm_rev", 0) + 1
        state.clear_after_submit()
    st.rerun()
