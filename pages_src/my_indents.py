"""My indents: list, open, correct, version history, PO freeze."""
from __future__ import annotations

from html import escape

from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from core import config, indents, masters
from core.lots import lot_size
from core.models import IndentLine, clean_remark, fmt_num, fmt_q, to_number  # noqa: F401
from core.auth import User
from core.schema import STATUS_FROZEN, STATUS_LOCKED
from core.sheets import SheetError
from pages_src import common, indent_actions, state

MAX_VERSIONS_SHOWN = 10


def fmt_ts(iso: str) -> str:
    try:
        return datetime.fromisoformat(str(iso)).strftime("%d %b %Y, %H:%M")
    except ValueError:
        return str(iso)


def _open_in_form(cur, load=None) -> None:
    state.open_for_edit(cur, load, created_at=st.session_state.get("mi_created_at", ""))
    v = f" (copied from version {load.version})" if load is not None and load.version != cur.version else ""
    common.flash("info", f"{cur.indent_id} loaded for correction{v}. Change what you need, then press "
                         "Update indent.")
    st.switch_page(common.PAGES["indent"])


def _request_open(cur, load=None) -> None:
    """Ask before replacing unsaved work in the Indent form."""
    ind = state.get()
    same = ind["mode"] == "edit" and ind["indent_id"] == cur.indent_id
    if state.has_unsaved_work() and not (same and load is None):
        st.session_state["mi_confirm"] = (cur.indent_id, load.version if load is not None else None)
        st.rerun()
    if same and load is None:
        st.switch_page(common.PAGES["indent"])
    _open_in_form(cur, load)


def render(user: User) -> None:
    _page(user)


@st.fragment
def _page(user: User) -> None:
    """All indents (Glass redesign, 30 Nov): the list on the left like a mail inbox, the opened indent
    on the right with its stages, items and actions. A fragment: filters rerun only this part."""
    title = "All indents" if user.is_owner or user.city_scoped else "My indents"
    sub = ("Indents of every user in " + ", ".join(user.cities) if user.city_scoped
           else "Open indents first, then PO-frozen ones")
    act = common.page_head(title, sub, user, widths=[1.4])
    if act[0].button("Upload PO", icon=":material/upload_file:", type="primary", width="stretch",
                     key="mi_po_btn", help="Indents waiting for a PO, and the PO upload"):
        st.switch_page(common.PAGES["po"])
    common.show_flash()
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Indents could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    if summ.empty:
        st.info("No submitted indents yet.")
        return
    view = _filters(summ)
    ids = list(view["indent_id"])
    open_id = st.session_state.get("mi_open")
    if open_id not in set(summ["indent_id"]):
        open_id = ids[0] if ids else None
    cur_v = df.merge(summ[["indent_id", "version"]], on=["indent_id", "version"])
    qty_by = pd.to_numeric(cur_v["qty"], errors="coerce").fillna(0).groupby(cur_v["indent_id"]).sum()

    left, right = st.columns([1, 1.15], gap="medium")
    with left:
        if not ids:
            st.info("No indents match these filters.")
        else:
            with common.card("mi_list"):
                for r in view.head(MAX_CARDS).itertuples():
                    with st.container(key=f"mirow_{'on' if r.indent_id == open_id else 'off'}_{r.indent_id}"):
                        c = st.columns([4.4, 1.9, 0.6], vertical_alignment="center")
                        by = str(r.last_edited_by).split("@")[0]
                        c[0].markdown(common.name_sub(f"{r.customer} · {r.store}",
                                                      f"{r.indent_id} · v{r.version} · {_day(r.delivery_date)}"
                                                      f"{' ' + r.expected_time if r.expected_time else ''} · {by}"),
                                      unsafe_allow_html=True)
                        c[1].markdown(common.chip(_status_word(r.status), common.STATUS_TONE.get(r.status, "nt"))
                                      + f"<div class='gl-d' style='margin-top:3px'>{r.lines} items · "
                                        f"{fmt_num(qty_by.get(r.indent_id, 0))}</div>", unsafe_allow_html=True)
                        if c[2].button("", icon=":material/chevron_right:", key=f"mi_o_{r.indent_id}", help="Open",
                                       type="primary" if r.indent_id == open_id else "secondary"):
                            st.session_state["mi_open"] = r.indent_id
                            st.rerun(scope="fragment")
                if len(view) > MAX_CARDS:
                    st.caption(f"First {MAX_CARDS} of {len(view)} · narrow the filters to see the rest")
        from pages_src import bulk_download
        bulk_download.render(user, df, ids, "mi_bulk")
    with right:
        if open_id:
            _panel(df, open_id, user)
    _card_actions(df, user, None)
    indent_actions.show_dialog(user)


def _day(iso) -> str:
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%a %d %b")
    except ValueError:
        return str(iso)


def _status_word(status: str) -> str:
    return {"Frozen": "Frozen · PO in"}.get(status, status)


def _panel(df: pd.DataFrame, indent_id: str, user: User) -> None:
    """The opened indent: stages, items (Edit / Delete per line), PO and edit actions, history."""
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        return
    h = cur.header
    editable, has_po, why = _state(cur)
    cancelled = cur.status == "Cancelled"
    locked = cur.status == STATUS_LOCKED
    frozen = has_po or cancelled or locked
    try:
        info = indents.po_info(indents.read_po_freeze(), indent_id)
    except SheetError:
        info = {}
    any_po = has_po or bool(info.get("count") or info.get("pos"))
    st.session_state["mi_created_at"] = indents.created_at(df, indent_id)
    with common.card("mi_detail"):
        c = st.columns([4, 1.5], vertical_alignment="center")
        c[0].markdown(f"### {indent_id} · {h.store}")
        c[1].markdown("<div style='text-align:right'>" + common.chip(_status_word(cur.status),
                      common.STATUS_TONE.get(cur.status, "nt")) + "</div>", unsafe_allow_html=True)
        st.caption(f"{h.customer} · {h.city} · delivery {_day(h.delivery_date)}, {h.expected_time} · "
                   f"by {str(cur.submitted_by).split('@')[0]} · version {cur.version}")
        if not cancelled:
            common.html(common.pipe(["y", "y" if cur.version > 1 else "", "y" if any_po else "n",
                                     "y" if has_po else ""], ["Entered", "Edited", "PO", "Frozen"]))
        live = [(i, x) for i, x in enumerate(cur.lines) if to_number(x.qty) > 0]
        for n, (i, x) in enumerate(live, 1):
            sub = " · ".join(b for b in (x.parent_sku, x.variety, lot_size(x.customer_sku_name) or x.lot) if b)
            k = st.columns([4.4, 1, 0.55, 0.55] if editable else [5, 1], vertical_alignment="center")
            k[0].markdown(common.name_sub(f"{n}. {x.customer_sku_name}", sub), unsafe_allow_html=True)
            k[1].markdown(f"<div style='text-align:right;font-weight:700' class='num'>{fmt_q(x.qty)}</div>",
                          unsafe_allow_html=True)
            if editable:
                if k[2].button("", icon=":material/edit:", key=f"cd_e_{indent_id}_{i}", help="Change qty or price"):
                    _ask_line("edit", cur, x.customer_sku_name)
                if k[3].button("", icon=":material/close:", key=f"cd_d_{indent_id}_{i}",
                               help="Delete this item (qty 0, history kept)"):
                    _ask_line("del", cur, x.customer_sku_name)
        if not live:
            st.caption("No items with qty.")
        gone = len(cur.lines) - len(live)
        note = ([f"{gone} item(s) removed (qty 0)"] if gone else []) + ([why] if why else [])
        if note:
            st.caption(" · ".join(note))

        confirm = st.session_state.get("mi_confirm")
        if confirm and confirm[0] == indent_id:
            st.warning("You have unsaved work on Create indent. Opening this indent will replace it.")
            b = st.columns(2)
            if b[0].button("Replace and open", type="primary", width="stretch"):
                st.session_state.pop("mi_confirm", None)
                _open_in_form(cur, indents.snapshot(df, indent_id, confirm[1]) if confirm[1] else None)
            if b[1].button("Keep my work", width="stretch"):
                st.session_state.pop("mi_confirm", None)
                st.rerun()
        elif cancelled:
            st.info("This indent was deleted (Cancelled). It is kept here for history only.")
        else:
            can_replace = has_po and user.is_owner and not indents.is_multi_po(h.customer)
            can_add = has_po and indents.can_add_po(h.customer, cur.status, info)
            b = st.columns(3)
            if (not has_po or can_replace or can_add) and b[0].button(
                    "Replace PO" if can_replace else "Add PO" if can_add or (any_po and indents.is_multi_po(h.customer))
                    else "Upload PO", icon=":material/upload_file:", type="primary", width="stretch",
                    key=f"cd_p_{indent_id}"):
                st.session_state.pop("mi_line", None)
                indent_actions.ask("po", indent_id)
            if b[1].button("Edit items", icon=":material/edit_note:", width="stretch", disabled=not editable,
                           key=f"cd_w_{indent_id}", help="Open the indent on Create indent" if editable else why):
                _request_open(cur)
            if b[2].button("Add item", icon=":material/add:", width="stretch", disabled=not editable,
                           key=f"cd_a_{indent_id}"):
                _ask_line("add", cur, "")
            more = []
            if not frozen:
                more.append("lock")
            if not has_po and indents.is_multi_po(h.customer):
                more.append("end")
            if user.is_owner and indents.owner_can_delete(h.delivery_date):
                more.append("delete")
            if more or user.is_owner:
                with st.popover("More actions", icon=":material/more_horiz:"):
                    if "lock" in more and st.button("Lock (processing started)", icon=":material/lock:",
                                                    key=f"lock_{indent_id}", width="stretch",
                                                    help="Stop all edits. The PO can still be uploaded later."):
                        indent_actions.ask("lock", indent_id)
                    if "end" in more and st.button("End of POs", icon=":material/done_all:", key=f"endpo_{indent_id}",
                                                   width="stretch",
                                                   help="No more POs for this indent: freeze it and show the differences"):
                        indent_actions.ask("end", indent_id)
                    if "delete" in more and st.button("Delete indent", icon=":material/delete:",
                                                      key=f"own_del_{indent_id}", width="stretch",
                                                      help="Owner: allowed until 2 days after the delivery date"):
                        indent_actions.ask("delete", indent_id)
                    if user.is_owner:
                        today = config.now_ist().date()
                        opts = [d for d in ((today + timedelta(days=k)).isoformat() for k in (-2, -1, 0, 1))
                                if d != h.delivery_date]
                        nd = st.selectbox("Move to delivery date", opts, key=f"mvd_{indent_id}",
                                          format_func=lambda d: date.fromisoformat(d).strftime("%a %d %b"))
                        if st.button("Move indent", key=f"mvd_go_{indent_id}", width="stretch"):
                            try:
                                indents.move_date(indent_id, cur.version, nd, user.email)
                            except SheetError as e:
                                st.error(str(e))
                            else:
                                common.flash("success", f"{indent_id} moved to {nd}.")
                                st.rerun()
    with st.expander("History · versions and changes", icon=":material/history:"):
        t = st.tabs(["Versions", "Change log"])
        with t[0]:
            _versions(df, cur, frozen or not editable)
        with t[1]:
            _change_log(indent_id)
    with st.expander("PO", icon=":material/description:", expanded=any_po):
        _po(cur, user)


MAX_CARDS = 40
_CW = [1.0, 3.0, 0.8, 0.7, 0.7, 0.75, 0.85]


def _state(cur) -> tuple[bool, bool, str]:
    """(editable, has_po, why-not) for an indent."""
    h = cur.header
    has_po = cur.status == STATUS_FROZEN
    frozen = has_po or cur.status in ("Cancelled", STATUS_LOCKED)
    open_ = indents.can_edit(h.delivery_date, customer=h.customer)
    why = ("Deleted" if cur.status == "Cancelled" else "Locked: processing started"
           if cur.status == STATUS_LOCKED else "Frozen with a PO") if frozen else \
        ("" if open_ else f"Editing closed at {indents.deadline_text(h.delivery_date, h.customer)}")
    return open_ and not frozen, has_po, why


def _card(df: pd.DataFrame, indent_id: str, user: User) -> None:
    """One indent with all its line items; Edit / Delete per line, Add item, Upload PO, Open."""
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        return
    h = cur.header
    editable, has_po, why = _state(cur)
    live = [x for x in cur.lines if to_number(x.qty) > 0]
    gone = len(cur.lines) - len(live)
    qty = sum(to_number(x.qty) for x in live)
    with st.container(border=True, key=f"mi_card_{indent_id}"):
        top = st.columns([3, 2], vertical_alignment="center")
        top[0].markdown(f"**{escape(indent_id)} · {escape(h.customer)} · {escape(h.store)}** &nbsp; "
                        f"{common.badge(cur.status)}", unsafe_allow_html=True)
        cc = getattr(h, "customer_city", "") or ""
        route = f" → {escape(cc)}" if cc and cc.strip().casefold() != (h.city or "").strip().casefold() else ""
        top[1].markdown(f"<div class='mt-muted' style='text-align:right'>{escape(h.city)}{route} · {h.delivery_date} · "
                        f"{escape(h.expected_time)} · v{cur.version} · {len(live)} item(s) · "
                        f"{fmt_num(qty)} qty</div>", unsafe_allow_html=True)
        head = st.columns(_CW)
        for col, label in zip(head, ["Parent SKU", "Customer SKU Name", "Lot size", "Qty", "Price", "", ""]):
            col.markdown(f"<span class='mt-muted'>{label}</span>", unsafe_allow_html=True)
        n = 0
        for i, x in enumerate(cur.lines):
            if to_number(x.qty) <= 0:
                continue
            n += 1
            c = st.columns(_CW, vertical_alignment="center")
            c[0].markdown(common.num_label(n, x.parent_sku), unsafe_allow_html=True)
            c[1].markdown(escape(x.customer_sku_name + (f" · {x.variety}" if x.variety else "")) + _remark(x),
                          unsafe_allow_html=True)
            c[2].write(lot_size(x.customer_sku_name) or x.lot)
            c[3].markdown(f"<span class='num'>{fmt_q(x.qty)}</span>", unsafe_allow_html=True)
            c[4].markdown(f"<span class='num'>{x.price:,.2f}</span>", unsafe_allow_html=True)
            if editable:
                if c[5].button("Edit", icon=":material/edit:", key=f"cd_e_{indent_id}_{i}", width="stretch"):
                    _ask_line("edit", cur, x.customer_sku_name)
                if c[6].button("Delete", icon=":material/delete:", key=f"cd_d_{indent_id}_{i}", width="stretch"):
                    _ask_line("del", cur, x.customer_sku_name)
        if not live:
            st.caption("No items with qty.")
        b = st.columns([1, 1, 1, 3], vertical_alignment="center")
        if editable and b[0].button("Add item", icon=":material/add:", key=f"cd_a_{indent_id}", width="stretch"):
            _ask_line("add", cur, "")
        more_po = has_po and indents.is_multi_po(cur.header.customer, cur.indent_id)      # the dialog checks End of POs
        if (not has_po or more_po) and cur.status != "Cancelled" and b[1].button(
                "Add PO" if more_po else "Upload PO", icon=":material/upload_file:", key=f"cd_p_{indent_id}",
                width="stretch"):
            st.session_state.pop("mi_line", None)
            indent_actions.ask("po", indent_id)
        if b[2].button("Open", icon=":material/open_in_full:", key=f"cd_o_{indent_id}", width="stretch",
                       help="Versions, change log, PO, lock, change date"):
            st.session_state["mi_open"] = indent_id
            st.rerun()
        note = [f"{gone} item(s) removed (qty 0)"] if gone else []
        if why:
            note.append(why)
        if note:
            b[3].caption(" · ".join(note))


def _ask_line(kind: str, cur, name: str) -> None:
    st.session_state.pop(indent_actions.KEY, None)
    st.session_state["mi_line"] = (kind, cur.indent_id, cur.version, name)
    st.rerun()


def _card_actions(df: pd.DataFrame, user: User, open_id: str | None) -> None:
    """Dialogs opened from the cards (the open indent's own Edit is handled by its detail)."""
    act = st.session_state.get("mi_line")
    if not act:
        return
    cur = indents.snapshot(df, act[1])
    if cur is None or cur.version != act[2]:
        st.session_state.pop("mi_line", None)
        st.warning("This indent changed since you clicked; please try again.")
        return
    if act[0] == "edit":
        _edit_line_dialog(cur, act[3], user)
    elif act[0] == "del":
        _remove_line_dialog(cur, act[3], user)
    elif act[0] == "add":
        _add_line_dialog(cur, user)


def _filters(summ: pd.DataFrame) -> pd.DataFrame:
    """Day switch, status chips with counts, city and customer chips. (Search is the bar on top.)"""
    today = config.now_ist().date()
    days = {"Yesterday": today - timedelta(days=1), "Today": today, "Tomorrow": today + timedelta(days=1)}
    labels = list(days) + ["All dates"]
    c = [st.container(), st.container()]
    with c[0]:
        pick = st.segmented_control("Delivery date", labels, default="Today", key="mi_day2", required=True,
                                    label_visibility="collapsed",
                                    format_func=lambda k: f"{k} · {days[k].strftime('%d %b')}" if k in days else k)
    view = summ
    if pick and pick != "All dates":
        view = view[view["delivery_date"].astype(str) == days[pick].isoformat()]
    groups = [("All", None), ("Waiting for PO", ["Submitted"]), ("Locked", ["Locked"]), ("Frozen", ["Frozen"]),
              ("Cancelled", ["Cancelled"])]
    opts = [f"{g} · {len(view) if v is None else int(view['status'].isin(v).sum())}" for g, v in groups]
    opts = [o for o, (g, v) in zip(opts, groups) if v is None or not o.endswith(" · 0")]
    with c[1]:
        stp = st.pills("Status", opts, default=opts[0], key=f"mi_st_{pick}", label_visibility="collapsed")
    if stp and not stp.startswith("All · "):
        v = dict(groups)[stp.rsplit(" · ", 1)[0]]
        view = view[view["status"].isin(v)]
    cities = sorted(summ["city"].unique())
    if len(cities) > 1:
        keep_c = st.session_state.get("mi_city_keep", "All cities")
        cc = st.pills("City", ["All cities"] + cities, default=keep_c if keep_c in cities else "All cities",
                      key="mi_city", label_visibility="collapsed")
        st.session_state["mi_city_keep"] = cc or "All cities"
        if cc and cc != "All cities":
            view = view[view["city"] == cc]
    one_city = sorted(view["city"].unique()) if len(cities) > 1 else cities
    facs = config.facilities(one_city[0]) if len(one_city) == 1 else []
    if facs and "facility" in view.columns:     # 27 Nov: each facility's indents listed apart
        keep_f = st.session_state.get("mi_fac_keep", facs[0])
        fc = st.pills("Facility", facs, default=keep_f if keep_f in facs else facs[0], key="mi_fac",
                      label_visibility="collapsed") or facs[0]
        st.session_state["mi_fac_keep"] = fc
        view = view[view["facility"] == fc]
    counts = view["customer"].value_counts()
    if len(counts) > 1:
        copts = [f"All customers · {len(view)}"] + [f"{k} · {n}" for k, n in sorted(counts.items())]
        keep = st.session_state.get("mi_cust_keep", "")
        start = next((o for o in copts if o.rsplit(" · ", 1)[0] == keep), copts[0])
        k = f"mi_cust_{pick}_{stp}"
        if k in st.session_state and st.session_state[k] not in copts:
            st.session_state.pop(k)
        cu = st.pills("Customer", copts, default=start, key=k, label_visibility="collapsed")
        st.session_state["mi_cust_keep"] = cu.rsplit(" · ", 1)[0] if cu and not cu.startswith("All customers") else ""
        if cu and not cu.startswith("All customers"):
            view = view[view["customer"] == cu.rsplit(" · ", 1)[0]]
    return view


def _detail(df: pd.DataFrame, indent_id: str, user: User) -> None:
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        return
    h = cur.header
    st.markdown(f"#### {indent_id} &nbsp; {common.badge(cur.status)} &nbsp; "
                f"<span class='mt-muted'>version {cur.version}</span>", unsafe_allow_html=True)
    st.markdown(
        "<div class='mt-strip'>"
        f"<span><b>Date</b>{h.delivery_date}</span><span><b>City</b>{h.city}</span>"
        f"<span><b>Customer</b>{h.customer}</span><span><b>Store</b>{h.store}</span>"
        f"<span><b>Time</b>{h.expected_time}</span>"
        f"<span><b>Last saved</b>{fmt_ts(cur.submitted_at)} by {cur.submitted_by}</span></div>",
        unsafe_allow_html=True)
    cancelled = cur.status == "Cancelled"
    locked = cur.status == STATUS_LOCKED
    has_po = cur.status == STATUS_FROZEN
    frozen = has_po or cancelled or locked
    created = indents.created_at(df, indent_id)
    st.session_state["mi_created_at"] = created
    open_ = indents.can_edit(cur.header.delivery_date, customer=h.customer)
    deadline = indents.deadline_text(cur.header.delivery_date, h.customer)
    why = (("Deleted" if cancelled else "Locked: processing started" if locked else "Frozen with a PO")
           if frozen else f"Editing closed at {deadline}") if (frozen or not open_) else ""
    _line_rows(cur, user, editable=open_ and not frozen, why=why)
    confirm = st.session_state.get("mi_confirm")
    if confirm and confirm[0] == indent_id:
        load_v = confirm[1]
        st.warning("You have unsaved work on the Indent page. Opening this indent will replace it.")
        c = st.columns([1, 1, 3])
        if c[0].button("Replace and open", type="primary"):
            st.session_state.pop("mi_confirm", None)
            _open_in_form(cur, indents.snapshot(df, indent_id, load_v) if load_v else None)
        if c[1].button("Keep my work"):
            st.session_state.pop("mi_confirm", None)
            st.rerun()
    elif cancelled:
        st.info("This indent was deleted (Cancelled). It is kept here for history only.")
    else:
        c = st.columns([1.2, 1, 0.9, 0.9, 1.8])
        can = open_ and not frozen
        if c[0].button("Edit whole indent", icon=":material/edit_note:", type="primary", disabled=not can,
                       help="Open the indent on the Indent page to change delivery details or add items"
                       if can else why):
            _request_open(cur)
        can_replace = has_po and user.is_owner and not indents.is_multi_po(h.customer, indent_id)
        can_add = has_po and indents.can_add_po(h.customer, cur.status,
                                               indents.po_info(indents.read_po_freeze(), indent_id), indent_id)
        if c[1].button("Replace PO" if can_replace else "Add PO" if can_add else "Upload PO",
                       icon=":material/upload_file:", disabled=has_po and not (can_replace or can_add),
                       help="Owner: upload the PO again; the new one replaces the old" if can_replace
                       else "This customer sends several POs: add the next one" if can_add
                       else "Upload the customer's PO (PDF)" if not has_po else "PO already uploaded"):
            indent_actions.ask("po", indent_id)
        if not frozen and c[3].button("Lock", icon=":material/lock:", key=f"lock_{indent_id}",
                                      help="Processing started: stop all edits. The PO can still be "
                                           "uploaded later."):
            indent_actions.ask("lock", indent_id)
        if not has_po and indents.is_multi_po(h.customer, indent_id) and not indents.po_window(indent_id) \
                and c[3].button(
                "End of POs", icon=":material/done_all:", key=f"endpo_{indent_id}",
                help="No more POs for this indent: freeze it and show the differences"):
            indent_actions.ask("end", indent_id)
        if user.is_owner and indents.owner_can_delete(cur.header.delivery_date):
            if c[2].button("Delete", icon=":material/delete:", key=f"own_del_{indent_id}",
                           help="Owner: delete this indent (allowed until 2 days after the delivery date, "
                                "also after the cutoff and after a PO)"):
                indent_actions.ask("delete", indent_id)
        if user.is_owner:
            with c[4].popover("Change date", icon=":material/event:"):
                today = config.now_ist().date()
                opts = [(today + timedelta(days=k)).isoformat() for k in (-2, -1, 0, 1)]
                opts = [d for d in opts if d != h.delivery_date]
                nd = st.selectbox("New delivery date", opts, key=f"mvd_{indent_id}",
                                  format_func=lambda d: date.fromisoformat(d).strftime("%a %d %b"))
                if st.button("Move indent", key=f"mvd_go_{indent_id}", type="primary"):
                    try:
                        indents.move_date(indent_id, cur.version, nd, user.email)
                    except SheetError as e:
                        st.error(str(e))
                    else:
                        common.flash("success", f"{indent_id} moved to {nd}.")
                        st.rerun()
        if has_po:
            c[4].caption("Frozen with a PO: read-only.")
        elif locked:
            c[4].caption("Locked (processing started). A PO can still be uploaded.")
        elif not open_:
            c[4].caption(f"Editing closed at {deadline} (delivery-day cutoff). A PO can still be uploaded.")
        else:
            c[4].caption(f"Editable until **{deadline}**.")

    indent_actions.show_dialog(user)
    tabs = st.tabs(["Versions", "Change log", "PO"])
    with tabs[0]:
        _versions(df, cur, frozen or not open_)
    with tabs[1]:
        _change_log(indent_id)
    with tabs[2]:
        _po(cur, user)


def _versions(df: pd.DataFrame, cur, frozen: bool) -> None:
    vers = indents.versions(df, cur.indent_id)
    total = len(vers)
    vers = vers.head(MAX_VERSIONS_SHOWN)
    head = st.columns([0.6, 1, 1.6, 2.2, 0.6, 1, 0.9])
    for col, label in zip(head, ["Ver", "Status", "Saved at", "By", "Items", "Amount", ""]):
        col.markdown(f"<span class='mt-muted'>{label}</span>", unsafe_allow_html=True)
    for _, v in vers.iterrows():
        c = st.columns([0.6, 1, 1.6, 2.2, 0.6, 1, 0.9])
        c[0].write(f"v{v['version']}")
        c[1].write(v["status"])
        c[2].write(fmt_ts(v["submitted_at"]))
        c[3].write(v["submitted_by"])
        c[4].write(str(v["lines"]))
        c[5].write(f"{v['amount']:,.2f}")
        note = str(v.get("change_note", "") or "")
        if note:
            c[3].caption(note)
        if c[6].button("Load", icon=":material/history:", key=f"load_{cur.indent_id}_{v['version']}",
                       disabled=frozen,
                       help="Copy this version into the form. It is saved only when you press Update."):
            _request_open(cur, indents.snapshot(df, cur.indent_id, int(v["version"])))
    if total > MAX_VERSIONS_SHOWN:
        st.caption(f"Showing the last {MAX_VERSIONS_SHOWN} of {total} versions. All versions stay in the sheet.")


def _change_log(indent_id: str) -> None:
    try:
        log = indents.read_change_log()
    except SheetError as e:
        common.sheet_error(e)
        return
    log = log[log["indent_id"] == indent_id]
    if log.empty:
        st.caption("No changes recorded yet (version 1 only).")
        return
    show = pd.DataFrame({
        "When": log["changed_at"].map(fmt_ts), "From→To": "v" + log["from_version"] + "→v" + log["to_version"],
        "By": log["changed_by"], "Change": log["change_type"].str.replace("_", " "),
        "SKU": log["customer_sku_name"], "Field": log["field"],
        "Old": log["old_value"], "New": log["new_value"]}).iloc[::-1]
    st.dataframe(show, hide_index=True, width="stretch")


def _po(cur, user: User) -> None:
    try:
        po = indents.read_po_freeze()
    except SheetError:
        po = pd.DataFrame()
    mine = po[po["indent_id"] == cur.indent_id] if not po.empty else po
    if not mine.empty and "kind" in mine.columns:
        mine = mine[mine["kind"].astype(str).str.strip().str.lower() != "end"]
    if mine.empty:
        st.caption("No PO yet. Use **Upload PO** above (or on the home screen) to add the customer's PO.")
        return
    info = indents.po_info(po, cur.indent_id)
    st.dataframe(pd.DataFrame({
        "PO number": mine["po_number"], "File": mine["po_file_name"],
        "Qty": mine["po_total_qty"], "By": mine["confirmed_by"],
        "At": mine["confirmed_at"].map(fmt_ts)}), hide_index=True, width="stretch")
    if indents.is_multi_po(cur.header.customer, cur.indent_id) and not info["ended"]:
        st.caption("More POs can still be added. Use **Add and freeze** on the last one."
                   if indents.po_window(cur.indent_id) else
                   "More POs can still be added. Press **End of POs** after the last one.")
    rows = indents.po_vs_indent(cur.lines, info, customer=cur.header.customer)
    bad = [r for r in rows if not r["ok"]]
    if bad:
        st.warning(f"{len(bad)} item(s) differ between the indent and the PO(s):")
        st.dataframe(pd.DataFrame([{"#": i + 1, "Customer SKU Name": r["customer_sku_name"],
                                    "Indent qty": fmt_q(r["indent_qty"]), "PO qty": fmt_q(r["po_qty"]),
                                    "Difference": ("+" if r["diff"] > 0 else "") + fmt_num(r["diff"])}
                                   for i, r in enumerate(bad)]), hide_index=True, width="stretch")
    elif rows:
        st.success("The PO(s) match the indent.")
    r = mine.iloc[-1]
    link = str(r.get("po_file_link", "") or "")
    if link.startswith("http"):
        st.link_button("Open latest PO file", link, icon=":material/picture_as_pdf:")
    with st.expander("Re-send the PO e-mail", icon=":material/forward_to_inbox:"):
        from core import mailer
        st.caption("If the SO / PO e-mail did not go out, choose the same PDF again to re-send it.")
        up = st.file_uploader("PO file (PDF)", type=["pdf"], key=f"resend_{cur.indent_id}")
        if st.button("Send PO e-mail", icon=":material/send:", disabled=up is None,
                     key=f"resend_btn_{cur.indent_id}"):
            with st.spinner("Sending…"):
                po_no = str(r.get("po_number", "") or "")
                qty = indents._qty_json(r.get("po_qty_json", "")) or None
                ok, msg = mailer.send_so_mail(cur, up.name, up.getvalue(), user.email, po_number=po_no,
                                              po_qty=qty)
            (st.success if ok else st.error)(msg)


# ------------------------------------------------------------ per-line edit / delete

_W = [1.0, 2.5, 0.9, 0.6, 0.9, 0.6, 0.8, 0.9, 0.85, 0.95]


def _remark(x) -> str:
    """30 Nov: the item's remark as a small muted line under its name ('' when none)."""
    return f"<div class='mt-muted' style='font-size:0.8rem'>Remarks: {escape(x.remarks)}</div>" if x.remarks else ""


def _line_rows(cur, user: User, editable: bool, why: str = "") -> None:
    with st.container(key=f"mtmob_lines_{cur.indent_id}"):
        for i, x in enumerate(cur.lines):
            with st.container(border=True, key=f"mtcard_li_{cur.indent_id}_{i}"):
                size = lot_size(x.customer_sku_name)
                qty = int(x.qty) if float(x.qty).is_integer() else x.qty
                st.markdown(
                    f"<div class='mt-card-head'><b>{escape(x.customer_sku_name)}</b></div>"
                    f"<div class='mt-muted'>{escape(x.parent_sku)}{' · ' + escape(x.variety) if x.variety else ''}"
                    f"{' · ' + escape(size) if size else ''}</div>"
                    f"<div>Qty <b>{qty}</b> {escape(x.lot)} × ₹{x.price:,.2f} = <b>₹{x.amount:,.2f}</b></div>"
                    + _remark(x),
                    unsafe_allow_html=True)
                if st.button("Edit qty / price", icon=":material/edit:", key=f"lme_{cur.indent_id}_{i}",
                             disabled=not editable, width="stretch"):
                    st.session_state.pop(indent_actions.KEY, None)
                    st.session_state["mi_line"] = ("edit", cur.indent_id, cur.version, x.customer_sku_name)
                    st.rerun()
    with st.container(key=f"mtdesk_lines_{cur.indent_id}"):
        _line_table(cur, editable, why)
    st.caption(f"{len(cur.lines)} item(s) · Total amount ₹ {cur.total_amount:,.2f}"
               + ("" if editable else " · read-only"))
    action = st.session_state.get("mi_line")
    if action and action[1] == cur.indent_id:
        if action[2] != cur.version:  # someone saved in between
            st.session_state.pop("mi_line", None)
            st.warning("This indent changed since you clicked; please try again.")
        elif action[0] == "edit":
            _edit_line_dialog(cur, action[3], user)


def _line_table(cur, editable: bool, why: str) -> None:
    has_variety = any(x.variety for x in cur.lines)
    head = st.columns(_W)
    labels = ["Parent SKU", "Customer SKU Name", "Variety" if has_variety else "", "Lot", "Lot Size",
              "Qty", "Price", "Amount", "", ""]   # last column: nothing (items are never removed)
    for col, label in zip(head, labels):
        col.markdown(f"<span class='mt-muted'>{label}</span>", unsafe_allow_html=True)
    for i, x in enumerate(cur.lines):
        c = st.columns(_W, vertical_alignment="center")
        c[0].markdown(common.num_label(i + 1, x.parent_sku), unsafe_allow_html=True)
        c[1].markdown(escape(x.customer_sku_name) + _remark(x), unsafe_allow_html=True)
        c[2].write(x.variety if has_variety else "")
        c[3].write(x.lot)
        c[4].write(lot_size(x.customer_sku_name) or "—")
        c[5].markdown(f"<span class='num'>{int(x.qty) if float(x.qty).is_integer() else x.qty}</span>",
                      unsafe_allow_html=True)
        c[6].markdown(f"<span class='num'>{x.price:,.2f}</span>", unsafe_allow_html=True)
        c[7].markdown(f"<span class='num'>{x.amount:,.2f}</span>", unsafe_allow_html=True)
        if c[8].button("Edit", icon=":material/edit:", key=f"le_{cur.indent_id}_{i}",
                       disabled=not editable, width="stretch",
                       help="Change the qty (0 = no indent) or price of this item" if editable else why):
            st.session_state.pop(indent_actions.KEY, None)
            st.session_state["mi_line"] = ("edit", cur.indent_id, cur.version, x.customer_sku_name)
            st.rerun()


def _save_lines(cur, new_lines: list[IndentLine], user: User, what: str) -> None:
    try:
        with st.spinner("Saving a new version…"):
            v, _ = indents.submit_update(cur.indent_id, cur.version, cur.header, new_lines, user.email)
    except indents.SheetError as e:
        st.error(f"Not saved. {e}")
        return
    st.session_state.pop("mi_line", None)
    common.flash("success", f"{what} {cur.indent_id} is now version {v}.")
    st.rerun()


@st.dialog("Edit item", dismissible=False)
def _edit_line_dialog(cur, name: str, user: User) -> None:
    line = next((x for x in cur.lines if x.customer_sku_name == name), None)
    if line is None:
        st.session_state.pop("mi_line", None)
        st.rerun()
    st.markdown(f"**{name}**  \n<span class='mt-muted'>{line.parent_sku} · lot {line.lot}"
                f"{' · ' + lot_size(name) if lot_size(name) else ''}</span>", unsafe_allow_html=True)
    try:
        mm = masters.load_masters()
        varieties = mm.varieties_for(line.parent_sku)
        fixed = mm.variety_from_name(line.parent_sku, name)
    except indents.SheetError:
        varieties, fixed = [], ""
    variety = line.variety
    if fixed:
        variety = st.selectbox("Variety", [fixed], index=0, disabled=True,
                               help="Taken from the customer SKU name; cannot be changed")
    elif line.variety:
        st.selectbox("Variety", [line.variety], index=0, disabled=True,
                     help="On a saved indent only qty and price can be changed")
    elif varieties:
        variety = st.selectbox("Variety", varieties, index=None, placeholder="Choose")
    c = st.columns(2)
    qty = c[0].number_input("Qty", min_value=0, step=1, format="%d",
                            value=int(line.qty) if float(line.qty).is_integer() and line.qty >= 0 else 0,
                            help="Set 0 when there is no indent for this item. Items cannot be removed.")
    price = c[1].number_input("Price / lot", min_value=0.01, step=1.0, value=float(line.price) or 0.01)
    remarks = clean_remark(st.text_input("Remarks", value=line.remarks, max_chars=200, placeholder="Optional"))
    new = IndentLine(parent_sku=line.parent_sku, customer_sku_name=name, variety=variety or "",
                     lot=line.lot, qty=float(qty), price=float(price), remarks=remarks)
    changes = []
    if remarks != line.remarks:
        changes.append(f"Remarks: {line.remarks or '—'} → {remarks or '—'}")
    if int(to_number(line.qty)) != int(qty):
        changes.append(f"Qty: {line.qty:g} → {qty}")
    if round(line.price, 2) != round(float(price), 2):
        changes.append(f"Price: {line.price:,.2f} → {price:,.2f}")
    if (variety or "") != line.variety:
        changes.append(f"Variety: {line.variety or '—'} → {variety}")
    st.markdown("**Changes:** " + ("; ".join(changes) if changes else "none yet")
                + f"  \nAmount: ₹ {new.amount:,.2f}")
    b = st.columns(2)
    if b[0].button("✓ Save changes", type="primary", width="stretch",
                   disabled=not changes or (bool(varieties) and not variety)):
        lines = [new if x.customer_sku_name == name else x for x in cur.lines]
        _save_lines(cur, lines, user, "Item updated:")
    if b[1].button("Cancel", width="stretch"):
        st.session_state.pop("mi_line", None)
        st.rerun()


@st.dialog("Delete item", dismissible=False)
def _remove_line_dialog(cur, name: str, user: User) -> None:
    line = next((x for x in cur.lines if x.customer_sku_name == name), None)
    if line is None:
        st.session_state.pop("mi_line", None)
        st.rerun()
    st.markdown(f"Remove **{escape(name)}** (qty {fmt_q(line.qty)}) from {cur.indent_id}?", unsafe_allow_html=True)
    st.caption("Its qty becomes 0; the history stays in the change log.")
    b = st.columns(2)
    if b[0].button("Delete item", type="primary", icon=":material/delete:", width="stretch"):
        gone = IndentLine(parent_sku=line.parent_sku, customer_sku_name=name, variety=line.variety,
                          lot=line.lot, qty=0.0, price=float(line.price), remarks=line.remarks)
        _save_lines(cur, [gone if x.customer_sku_name == name else x for x in cur.lines], user, "Item deleted:")
    if b[1].button("Cancel", width="stretch"):
        st.session_state.pop("mi_line", None)
        st.rerun()


@st.dialog("Add item", dismissible=False)
def _add_line_dialog(cur, user: User) -> None:
    h = cur.header
    key = lambda n: " ".join(str(n).split()).casefold()  # noqa: E731
    have = {key(x.customer_sku_name) for x in cur.lines if to_number(x.qty) > 0}
    try:
        mm = masters.load_masters()
    except indents.SheetError as e:
        st.error(str(e))
        return
    st.markdown(f"**{cur.indent_id}** · {escape(h.customer)} · {escape(h.store)}", unsafe_allow_html=True)
    parent = st.selectbox("Parent SKU", mm.parents(h.city, h.customer), index=None, placeholder="Choose")
    names = [n for n in mm.sku_names(h.city, h.customer, parent) if key(n) not in have] if parent else []
    name = st.selectbox("Customer SKU Name", names, index=None, placeholder="Choose",
                        help="Only SKUs of this customer that are not on the indent yet")
    variety = ""
    if parent and name and mm.needs_variety(parent):
        fixed = mm.default_variety(h.city, h.customer, name)
        if fixed:
            variety = st.selectbox("Variety", [fixed], disabled=True)
        else:
            variety = st.selectbox("Variety", mm.varieties_for(parent), index=None, placeholder="Choose") or ""
    c = st.columns(2)
    qty = c[0].number_input("Qty", min_value=1, step=1, format="%d", value=1)
    price = c[1].number_input("Price / lot", min_value=0.01, step=1.0, value=1.0)
    remarks = clean_remark(st.text_input("Remarks", max_chars=200, placeholder="Optional"))
    b = st.columns(2)
    ok = bool(name) and (not (parent and mm.needs_variety(parent)) or bool(variety))
    if b[0].button("Add item", type="primary", icon=":material/add:", width="stretch", disabled=not ok):
        new = IndentLine(parent_sku=parent, customer_sku_name=name, variety=variety,
                         lot=mm.lot_for(h.city, h.customer, name), qty=float(qty), price=float(price),
                         remarks=remarks)
        lines = [x for x in cur.lines if key(x.customer_sku_name) != key(name)] + [new]
        _save_lines(cur, lines, user, f"{name} added:")
    if b[1].button("Cancel", width="stretch"):
        st.session_state.pop("mi_line", None)
        st.rerun()
