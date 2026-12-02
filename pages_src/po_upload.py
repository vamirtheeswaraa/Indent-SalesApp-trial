"""Upload PO: every indent the user can see, waiting for a PO first.

Uploading the customer's PO (PDF) freezes the indent and e-mails the PDF
(see indent_actions._po_dialog). A PO can be added after the edit cutoff.
"""
from __future__ import annotations

from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from core import config, indents
from core.auth import User
from core.schema import STATUS_FROZEN, STATUS_LOCKED, STATUS_SUBMITTED, WAITING_FOR_PO
from core.sheets import SheetError
from pages_src import common, indent_actions

SHOW = ["Waiting for PO", "PO done", "All"]


def _fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    diff = (d - config.now_ist().date()).days
    word = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(diff, "")
    return f"{word} · {d:%a %d %b}" if word else f"{d:%a %d %b %Y}"


def _po_info() -> dict[str, dict]:
    return indents.latest_po()


def _tile(label: str, value, sub: str = "", tone: str = "") -> str:
    return (f"<div class='mt-tile {tone}'><div class='lbl'>{escape(label)}</div>"
            f"<div class='val'>{value}</div><div class='sub'>{escape(sub)}</div></div>")


def _items_table(lines: pd.DataFrame, indent_id: str) -> None:
    rows = lines[lines["indent_id"] == indent_id] if not lines.empty else lines
    if rows.empty:
        st.caption("No items.")
        return
    show = rows[["customer_sku_name", "variety", "lot", "lot_size", "qty", "price", "amount"]].rename(
        columns={"customer_sku_name": "SKU", "variety": "Variety", "lot": "Lot", "lot_size": "Lot size",
                 "qty": "Qty", "price": "Price", "amount": "Amount"})
    st.dataframe(common.numbered(show), hide_index=True, width="stretch")
    st.caption(f"{len(rows)} items · qty {rows['qty'].sum():,.0f} · ₹ {rows['amount'].sum():,.0f}")


def _card(r, lines: pd.DataFrame, po: dict, today: str) -> None:
    waiting = r.status in WAITING_FOR_PO
    late = waiting and str(r.delivery_date) < today
    who = escape(str(r.created_by).split("@")[0])
    with st.container(border=True, key=f"mtcard_po_{r.indent_id}"):
        st.markdown(
            f"<div class='mt-card-head'><b>{escape(r.customer)}</b> · {escape(r.store)} "
            f"{common.badge(r.status)}</div>"
            f"<div class='mt-muted'>{'🔴 ' if late else ''}Delivery <b>{escape(_fmt_day(r.delivery_date))}</b>"
            f" · {escape(str(r.city))}</div>"
            f"<div class='mt-muted'><span class='mt-id'>{escape(r.indent_id)}</span> · by {who} · "
            f"<b>₹ {r.total_amount:,.0f}</b></div>", unsafe_allow_html=True)
        if not waiting:
            p = po.get(r.indent_id, {})
            name = str(p.get("po_file_name", "") or "PO")
            link = str(p.get("po_file_link", "") or "")
            when = str(p.get("confirmed_at", ""))[:16].replace("T", " ")
            by = escape(str(p.get("confirmed_by", "")).split("@")[0])
            shown = escape(name)
            label = f"<a href='{escape(link)}' target='_blank'>{shown}</a>" if link.startswith("http") else shown
            st.markdown(f"<div class='mt-muted'>✅ PO {label} · {escape(when)}{' · ' + by if by else ''}</div>",
                        unsafe_allow_html=True)
        if waiting and r.indent_id in po:
            n = po[r.indent_id]["_pos"]
            st.markdown(f"<div class='mt-muted'>📄 {n} PO{'s' if n != 1 else ''} received so far · "
                        "press End of POs when the last one is in</div>", unsafe_allow_html=True)
        c = st.columns(2)
        with c[0].popover(f"{r.lines} item{'s' if r.lines != 1 else ''}", icon=":material/list:", width="stretch"):
            st.markdown(f"**{r.indent_id}** · {r.customer} · {r.store} · delivery {r.delivery_date}")
            _items_table(lines, r.indent_id)
        if waiting:
            if c[1].button("Upload PO", icon=":material/upload_file:", key=f"po_up_{r.indent_id}",
                           type="primary", width="stretch"):
                indent_actions.ask("po", r.indent_id)
        elif r.status == "Frozen" and indents.is_multi_po(r.customer) and r.indent_id in po \
                and not po[r.indent_id].get("_ended"):
            # 30 Nov: Zepto / Zomato / Swiggy send several POs; one more can be added to a frozen indent
            if c[1].button("Add another PO", icon=":material/library_add:", key=f"po_more_{r.indent_id}",
                           width="stretch"):
                indent_actions.ask("po", r.indent_id)
        else:
            c[1].button("PO done", icon=":material/lock:", key=f"po_dn_{r.indent_id}",
                        disabled=True, width="stretch")


def render(user: User) -> None:
    _page(user)


@st.fragment
def _page(user: User) -> None:
    """Upload PO (Glass redesign, 30 Nov): the queue on the left, the chosen indent's PO upload on the
    right (the same PO window as before, shown in place). A fragment: filters rerun only this part."""
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Indents could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    summ = summ[summ["status"].isin([STATUS_SUBMITTED, STATUS_LOCKED, STATUS_FROZEN])] if not summ.empty else summ
    lines = indents.current_rows(df) if not df.empty else pd.DataFrame(columns=["indent_id"])
    po = _po_info()
    waiting = summ[summ["status"].isin(WAITING_FOR_PO)] if not summ.empty else summ
    done = summ[summ["status"] == STATUS_FROZEN] if not summ.empty else summ
    today = config.now_ist().date().isoformat()
    overdue = waiting[waiting["delivery_date"].astype(str) < today] if not waiting.empty else waiting
    act = common.page_head("Upload PO", f"{len(waiting)} indent(s) waiting · uploading freezes the indent and sends "
                           "the PO mail · a PO can be added after the edit cutoff", user, widths=[1.4])
    if act[0].button("Create indent", icon=":material/add:", width="stretch", key="po_new"):
        st.switch_page(common.PAGES["indent"])
    common.show_flash()
    if summ.empty:
        st.info("No indents yet. Indents appear here as soon as they are submitted.")
        indent_actions.show_dialog(user)
        return

    left, right = st.columns([1, 1.25], gap="medium")
    with left:
        opts = [f"Waiting · {len(waiting)}", f"Past delivery · {len(overdue)}", f"Done · {len(done)}",
                f"All · {len(summ)}"]
        pick = st.pills("Show", opts, default=opts[0], key="po_show2", label_visibility="collapsed") or opts[0]
        base = {"Waiting": waiting, "Past delivery": overdue, "Done": done, "All": summ}[pick.rsplit(" · ", 1)[0]]
        f = st.columns(2)
        days = sorted(set(base["delivery_date"].astype(str)) | {today}, reverse=True)   # 2 Dec: today always offered
        day = f[0].selectbox("Delivery date", ["All dates"] + days, key="po_day", label_visibility="collapsed",
                             index=1 + days.index(today),
                             format_func=lambda d: d if d == "All dates" else _fmt_day(d))
        cities = sorted(set(base["city"].astype(str)))
        city = f[1].selectbox("City", ["All cities"] + cities, key="po_city",
                              label_visibility="collapsed") if len(cities) > 1 else None
        rows = base
        if day != "All dates":
            rows = rows[rows["delivery_date"].astype(str) == day]
        if city and city != "All cities":
            rows = rows[rows["city"] == city]
        custs = sorted(set(rows["customer"].astype(str)))
        if len(custs) > 1:
            cust = st.pills("Customer", ["All customers"] + custs, default="All customers", key="po_cust",
                            label_visibility="collapsed")
            if cust and cust != "All customers":
                rows = rows[rows["customer"] == cust]
        if rows.empty:
            st.caption("No indents are waiting for a PO here. 🎉" if pick.startswith("Waiting")
                       else "Nothing matches these filters.")
            sel = None
        else:
            rows = rows.assign(_w=(~rows["status"].isin(WAITING_FOR_PO)).astype(int),
                               _d=rows["delivery_date"].astype(str))
            rows = pd.concat([rows[rows["_w"] == 0].sort_values(["_d", "expected_time", "customer", "store"]),
                              rows[rows["_w"] == 1].sort_values(["_d", "customer", "store"],
                                                                ascending=[False, True, True])])
            ids = list(rows["indent_id"])
            sel = st.session_state.get("po_sel")
            if sel not in ids:
                sel = ids[0]
            with common.card("po_list"):
                for r in rows.head(60).itertuples():
                    w = r.status in WAITING_FOR_PO
                    late = w and str(r.delivery_date) < today
                    with st.container(key=f"porow_{'on' if r.indent_id == sel else 'off'}_{r.indent_id}"):
                        c = st.columns([4.4, 1.7, 0.6], vertical_alignment="center")
                        c[0].markdown(common.name_sub(f"{r.customer} · {r.store}",
                                                      f"{r.indent_id} · {r.lines} items · {_fmt_day(r.delivery_date)}"
                                                      f"{' · ' + r.expected_time if r.expected_time else ''}"),
                                      unsafe_allow_html=True)
                        n_po = po.get(r.indent_id, {}).get("_pos", 0)
                        c[1].markdown(common.chip("Past delivery" if late else "Waiting" if w else "PO in",
                                                  "bad" if late else "wt" if w else "ok")
                                      + (f"<div class='gl-d' style='margin-top:3px'>{n_po} PO(s) so far</div>"
                                         if w and n_po else ""), unsafe_allow_html=True)
                        if c[2].button("", icon=":material/chevron_right:", key=f"po_o_{r.indent_id}", help="Open",
                                       type="primary" if r.indent_id == sel else "secondary"):
                            st.session_state["po_sel"] = r.indent_id
                            st.rerun(scope="fragment")
            from pages_src import bulk_download
            bulk_download.render(user, df, ids, "po_bulk", po)
    with right:
        if sel:
            _panel(summ[summ["indent_id"] == sel].iloc[0], lines, po, user)
    indent_actions.show_dialog(user)


def _panel(r, lines: pd.DataFrame, po: dict, user: User) -> None:
    """The chosen indent: the PO window in place when a PO can go in, else what came in."""
    waiting = r.status in WAITING_FOR_PO
    more = (r.status == "Frozen" and indents.is_multi_po(r.customer) and r.indent_id in po
            and not po[r.indent_id].get("_ended"))
    replace = r.status == "Frozen" and user.is_owner and not indents.is_multi_po(r.customer)
    with common.card(f"po_panel_{r.indent_id}"):
        c = st.columns([4, 1.4], vertical_alignment="center")
        c[0].markdown(f"### {r.customer} · {r.store} · {r.indent_id}")
        c[1].markdown("<div style='text-align:right'>" + common.chip("Waiting" if waiting else "PO in",
                                                                   "wt" if waiting else "ok") + "</div>",
                      unsafe_allow_html=True)
        st.caption(f"Delivery {_fmt_day(r.delivery_date)}{', ' + r.expected_time if r.expected_time else ''} · "
                   f"{r.city} · by {str(r.created_by).split('@')[0]}")
        with st.expander(f"{r.lines} item(s) on the indent", icon=":material/list:"):
            _items_table(lines, r.indent_id)
        if not waiting:
            p = po.get(r.indent_id, {})
            name = str(p.get("po_file_name", "") or "PO")
            link = str(p.get("po_file_link", "") or "")
            when = str(p.get("confirmed_at", ""))[:16].replace("T", " ")
            shown = escape(name)
            label = f"<a href='{escape(link)}' target='_blank'>{shown}</a>" if link.startswith("http") else shown
            common.html(f"<div class='gl-d'>✅ PO {label} · {escape(when)} · "
                        f"{escape(str(p.get('confirmed_by', '')).split('@')[0])}</div>")
        if waiting or more or replace:
            if not waiting:
                show = st.toggle("Add another PO" if more else "Replace the PO (owner)", key=f"po_more_{r.indent_id}")
                if not show:
                    return
            body = getattr(indent_actions._po_dialog, "__wrapped__", None)
            open_ = st.session_state.get(indent_actions.KEY)
            if open_ and open_[1] == r.indent_id:
                st.caption("The PO window for this indent is open.")
            elif body is None:
                if st.button("Upload PO", icon=":material/upload_file:", type="primary", key=f"po_up_{r.indent_id}"):
                    indent_actions.ask("po", r.indent_id)
            else:
                body(r.indent_id, user)
