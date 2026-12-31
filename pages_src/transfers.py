"""Inter-city transfer and Receive transfer pages (5 Dec 2026; owners + warehouse). Logic in core/transfers.py."""
from __future__ import annotations

from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from core import config, indents
from core import transfers as tr
from core.auth import User
from core.models import fmt_num, to_number
from core.sheets import SheetError, get_backend
from pages_src import common


def _sees(user: User, city: str) -> bool:
    return user.sees_all_cities or not user.cities or user.in_my_cities(city)


def _day_label(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    today = config.now_ist().date()
    word = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get((d - today).days)
    return f"{word} · {d.strftime('%a %d %b')}" if word else d.strftime("%a %d %b")


def _tiles(items: list[tuple[str, str]]) -> None:
    st.markdown("<div class='mt-tiles'>" + "".join(
        f"<div class='mt-tile'><div class='lbl'>{escape(a)}</div><div class='val'>{escape(b)}</div></div>"
        for a, b in items) + "</div>", unsafe_allow_html=True)


def _strip(parts: list[tuple[str, str]]) -> None:
    st.markdown("<div class='mt-strip'>" + "".join(
        f"<span><b>{escape(a)}</b>{escape(b)}</span>" for a, b in parts) + "</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------- send
def render_send(user: User) -> None:
    common.show_flash()
    st.markdown("### 🚚 Inter-city transfer")
    st.caption("Indents placed in this city for a customer in another city (Customer city on Create indent). "
               "The facility of each line comes from the Batching sheet's **Take from**.")
    try:
        cur = indents.current_rows(indents.read_lines())
        take = tr.read_take_from()
        sent = tr.read_transfers()
    except SheetError as e:
        common.sheet_error(e)
        return
    cities = [c for c in sorted(set(cur["city"]) if not cur.empty else set(), key=str.casefold)
              if config.stock_facilities(c) and _sees(user, c)]
    if not cities:
        st.info("No city is set up for inter-city transfers yet.")
        return
    city = cities[0] if len(cities) == 1 else (st.pills("From", cities, default=cities[0], key="trs_city")
                                                or cities[0])
    rows = tr.intercity_lines(cur, city)
    today = config.now_ist().date().isoformat()
    days = sorted({str(d)[:10] for d in rows["delivery_date"]} if not rows.empty else set())
    upcoming = [d for d in days if d >= today] or days[-3:]
    if not upcoming:
        st.info(f"No inter-city indents in {city} yet.")
        _sent_list(user, sent, city, None)
        return
    day = st.pills("Delivery date", upcoming, default=upcoming[0], key="trs_day", format_func=_day_label) \
        or upcoming[0]
    rows = rows[rows["delivery_date"].astype(str).str[:10] == day]
    done = tr.sent_keys(sent)
    rows = rows[[(str(i), tr.k(n)) not in done for i, n in zip(rows["indent_id"], rows["customer_sku_name"])]]
    if rows.empty:
        st.success(f"Every inter-city line for {_day_label(day)} is on a transfer.")
        _sent_list(user, sent, city, day)
        return
    tos = sorted({config.customer_city_of(c, x) for c, x in zip(rows["city"], rows["customer_city"])}, key=str.casefold)
    to = tos[0] if len(tos) == 1 else (st.pills("To", tos, default=tos[0], key="trs_to") or tos[0])
    rows = tr.with_source(rows[[tr.k(config.customer_city_of(c, x)) == tr.k(to)
                                for c, x in zip(rows["city"], rows["customer_city"])]], take)
    facs = config.stock_facilities(city)
    hub = facs[0]
    _tiles([("Indents", str(rows["indent_id"].nunique())), ("Lines", str(len(rows))),
            ("Packs indented", fmt_num(rows["qty"].map(to_number).sum())),
            ("Facilities", str(rows["take_from"].replace("", pd.NA).dropna().nunique()))])
    miss = tr.missing(rows)
    if not miss.empty:
        st.error(f"{len(miss)} line(s) have no facility yet: set **Take from** on the Batching sheet first.")
        st.dataframe(common.numbered(pd.DataFrame({"Customer": miss["customer"].values, "Delivery point": miss["store"].values,
                                                   "Customer SKU Name": miss["customer_sku_name"].values})),
                     hide_index=True, width="stretch")
        if "batching" in common.PAGES:
            st.page_link(common.PAGES["batching"], label="Open the Batching sheet", icon="📦")
    n_fac = rows["take_from"].replace("", pd.NA).dropna().nunique()
    labels = {tr.ONE_PER_FACILITY: tr.ONE_PER_FACILITY, tr.TO_HUB: f"Move all to {hub}, one vehicle"}
    mode = tr.ONE_PER_FACILITY
    if n_fac > 1:
        mode = st.segmented_control(f"Lines come from {n_fac} facilities. How do they go?", list(labels),
                                    default=tr.ONE_PER_FACILITY, format_func=labels.get, key="trs_mode") \
            or tr.ONE_PER_FACILITY
        st.caption("A vehicle never picks up from two facilities.")
    for fac, part in tr.groups(rows, mode, hub):
        _group(user, city, to, day, fac, part, mode)
    _sent_list(user, sent, city, day)


def _group(user: User, city: str, to: str, day: str, fac: str, part: pd.DataFrame, mode: str) -> None:
    key = f"trs_{tr.k(fac).replace(' ', '_')}_{day}"
    with st.container(border=True):
        moved = sorted({f for f in part["take_from"] if f and f != fac})
        st.markdown(f"#### From {escape(fac)}")
        if moved:
            st.caption(f"Move to {fac} first from: {', '.join(moved)}.")
        ed = pd.DataFrame({"Indent": part["indent_id"].values, "Customer": part["customer"].values,
                           "Delivery point": part["store"].values, "Customer SKU Name": part["customer_sku_name"].values,
                           "Lot": part["lot"].values, "Indent qty": part["qty"].map(to_number).values,
                           "Send qty": part["qty"].map(to_number).values})
        out = st.data_editor(common.numbered(ed), hide_index=True, width="stretch", key=f"{key}_ed",
                             disabled=[c for c in ["#"] + list(ed.columns) if c != "Send qty"],
                             column_config={"Send qty": st.column_config.NumberColumn("Send qty ✎", min_value=0.0,
                                                                                      step=1.0, format="%g"),
                                            "Indent qty": st.column_config.NumberColumn(format="%g")})
        over = [n for n, a, b in zip(out["Customer SKU Name"], out["Indent qty"], out["Send qty"])
                if to_number(b) > to_number(a)]
        c = st.columns(3)
        vehicle = c[0].text_input("Vehicle number", key=f"{key}_v", placeholder="MH __ ____")
        driver = c[1].text_input("Driver · phone", key=f"{key}_d")
        leaves = c[2].text_input("Leaves at", key=f"{key}_t", placeholder="e.g. 10:30 PM")
        extra_ok = True
        if over:
            extra_ok = st.checkbox(f"Send extra: {', '.join(over)} more than the indent", key=f"{key}_x")
        if st.button(f"Send · lock transfer from {fac}", type="primary", icon=":material/local_shipping:",
                     key=f"{key}_go"):
            if not vehicle.strip():
                st.error("Enter the vehicle number.")
                return
            if not extra_ok:
                st.error("Tick Send extra, or bring the Send qty down to the indent.")
                return
            items = [{"indent_id": a, "customer": b, "store": s_, "customer_sku_name": n, "lot": l_,
                      "indent_qty": q, "send_qty": x}
                     for a, b, s_, n, l_, q, x in zip(out["Indent"], out["Customer"], out["Delivery point"],
                                                      out["Customer SKU Name"], out["Lot"], out["Indent qty"],
                                                      out["Send qty"]) if to_number(x) > 0]
            if not items:
                st.error("Nothing to send: every Send qty is 0.")
                return
            try:
                no = tr.save_transfer(get_backend(), user=user.email, day=day, from_city=city, facility=fac,
                                      to_city=to, mode=mode, items=items, vehicle=vehicle, driver=driver,
                                      leaves_at=leaves)
            except SheetError as e:
                common.sheet_error(e, "Transfer not saved.")
                return
            common.flash("success", f"{no} sent from {fac} to {to} · {len(items)} line(s).")
            st.rerun()


def _sent_list(user: User, sent: pd.DataFrame, city: str, day: str | None) -> None:
    if sent.empty or "from_city" not in sent.columns:
        return
    d = sent[sent["from_city"].map(tr.k) == tr.k(city)]
    if day:
        d = d[d["delivery_date"].astype(str).str[:10] == day]
    if d.empty:
        return
    rec = tr.read_receipts()
    st.markdown("#### Transfers made")
    out = []
    for no, part in d.groupby("transfer_no", sort=False):
        r = part.iloc[0]
        got = any((str(no), tr.k(n)) in rec for n in part["customer_sku_name"])
        out.append({"Transfer": no, "Delivery": _day_label(r["delivery_date"]), "From": r["from_facility"],
                    "To": r["to_city"], "Vehicle": r["vehicle"], "Lines": len(part),
                    "Packs": fmt_num(part["send_qty"].map(to_number).sum()),
                    "Status": "Cancelled" if tr.k(r["status"]) == tr.CANCELLED else ("Received" if got else "Sent"),
                    "By": str(r["saved_by"]).split("@")[0]})
    st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")
    live = [o["Transfer"] for o in out if o["Status"] == "Sent"]
    if not live:
        return
    c = st.columns([2, 1, 1])
    pick = c[0].selectbox("Transfer", live, key="trs_pick", label_visibility="collapsed")
    part = d[d["transfer_no"] == pick]
    note = pd.DataFrame({"Customer": part["customer"].values, "Delivery point": part["store"].values,
                         "Customer SKU Name": part["customer_sku_name"].values, "Lot": part["lot"].values,
                         "Send qty": part["send_qty"].map(to_number).values})
    r = part.iloc[0]
    sub = [f"{r['from_city']} · {r['from_facility']} → {r['to_city']} · delivery {_day_label(r['delivery_date'])}",
           f"Vehicle {r['vehicle']} · driver {r['driver']} · leaves {r['leaves_at']}"]
    from core.pdf_report import table_pdf
    c[1].download_button("Transfer note", lambda: table_pdf(f"Transfer {pick}", sub, common.numbered(note),
                                                            footer="MT Indent - Inter-city transfer"),
                         file_name=f"{pick}.pdf", mime="application/pdf", on_click="ignore",
                         icon=":material/picture_as_pdf:", width="stretch", key="trs_pdf")
    if user.is_owner and c[2].button("Cancel transfer", key="trs_cancel", width="stretch",
                                     help="Its lines can be sent again"):
        try:
            tr.cancel_transfer(get_backend(), part, user.email)
        except SheetError as e:
            common.sheet_error(e, "Not cancelled.")
            return
        common.flash("info", f"{pick} cancelled.")
        st.rerun()


# ---------------------------------------------------------------- receive
def render_receive(user: User) -> None:
    common.show_flash()
    st.markdown("### 📬 Receive transfer")
    st.caption("Count what came in from another city. Short or damaged lines show against the transfer.")
    try:
        sent = tr.read_transfers()
        rec = tr.read_receipts()
    except SheetError as e:
        common.sheet_error(e)
        return
    if sent.empty or "to_city" not in sent.columns:
        st.info("No transfers yet.")
        return
    sent = sent[sent["status"].map(tr.k) == tr.SENT]
    cities = sorted({c for c in sent["to_city"] if _sees(user, c)}, key=str.casefold)
    if not cities:
        st.info("No transfers to your cities yet.")
        return
    city = cities[0] if len(cities) == 1 else (st.pills("Dispatch City", cities, default=cities[0], key="trr_city")
                                                or cities[0])
    d = sent[sent["to_city"].map(tr.k) == tr.k(city)]
    nos = list(dict.fromkeys(reversed(list(d["transfer_no"]))))     # newest first

    def label(no: str) -> str:
        p = d[d["transfer_no"] == no]
        r = p.iloc[0]
        got = all((str(no), tr.k(n)) in rec for n in p["customer_sku_name"])
        return f"{no} · {r['from_city']} · {r['from_facility']} · {_day_label(r['delivery_date'])}" + \
            (" · received ✓" if got else "")
    no = st.selectbox("Incoming", nos, format_func=label, key="trr_no")
    part = d[d["transfer_no"] == no]
    r = part.iloc[0]
    _strip([("Vehicle", str(r["vehicle"])), ("Left", f"{r['from_facility']} {r['leaves_at']}".strip()),
            ("For", " · ".join(dict.fromkeys(f"{c} · {s}" for c, s in zip(part["customer"], part["store"])))),
            ("Delivery", _day_label(r["delivery_date"]))])
    sent_q = part["send_qty"].map(to_number).values
    keys = [(str(no), tr.k(n)) for n in part["customer_sku_name"]]
    ed = pd.DataFrame({"Customer SKU Name": part["customer_sku_name"].values,
                       "Indent qty": part["indent_qty"].map(to_number).values, "Sent": sent_q,
                       "Received": [rec[k_]["received"] if k_ in rec else s for k_, s in zip(keys, sent_q)],
                       "Damaged in transit": [rec[k_]["damaged"] if k_ in rec else 0.0 for k_ in keys]})
    ed["Status"] = [tr.receipt_status(s, g, x) if k_ in rec else "Not counted"
                    for k_, s, g, x in zip(keys, ed["Sent"], ed["Received"], ed["Damaged in transit"])]
    nonce = st.session_state.get("trr_n", 0)
    num = lambda t: st.column_config.NumberColumn(t, min_value=0.0, step=1.0, format="%g")   # noqa: E731
    out = st.data_editor(common.numbered(ed), hide_index=True, width="stretch", key=f"trr_ed_{no}_{nonce}",
                         disabled=["#", "Customer SKU Name", "Indent qty", "Sent", "Status"],
                         column_config={"Received": num("Received ✎"), "Damaged in transit": num("Damaged ✎"),
                                        "Indent qty": st.column_config.NumberColumn(format="%g"),
                                        "Sent": st.column_config.NumberColumn(format="%g")})
    bad = [n for n, g, x in zip(out["Customer SKU Name"], out["Received"], out["Damaged in transit"])
           if to_number(x) > to_number(g)]
    if bad:
        st.error("Damaged cannot be more than received: " + ", ".join(bad))
    if st.button("Save receipt", type="primary", icon=":material/save:", key="trr_save", disabled=bool(bad)):
        items = [{"customer_sku_name": n, "sent": s, "received": g, "damaged": x}
                 for n, s, g, x in zip(out["Customer SKU Name"], out["Sent"], out["Received"], out["Damaged in transit"])]
        try:
            tr.save_receipt(get_backend(), str(no), city, user.email, items)
        except SheetError as e:
            common.sheet_error(e, "Receipt not saved.")
            return
        short = [i["customer_sku_name"] for i in items
                 if tr.receipt_status(to_number(i["sent"]), to_number(i["received"]), to_number(i["damaged"])) != "Match"]
        st.session_state["trr_n"] = nonce + 1
        common.flash("warning" if short else "success",
                     f"Receipt saved for {no}." + (f" Check: {', '.join(short)}." if short else " Everything matched."))
        st.rerun()
    st.caption("After the receipt, the PO, dispatch and returns of these indents carry on as usual.")
