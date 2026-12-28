"""Indent-level actions shared by the home screen and All indents:
Upload PO, End of POs (multi-PO customers), Lock (processing started) and
Delete (marks it Cancelled)."""
from __future__ import annotations

import copy
import re

from html import escape

import pandas as pd
import streamlit as st

from core import alerts, config, indents, mailer, multi_po_file, po_reader, pricing, who
from core.masters import load_masters
from core.auth import User
from core.models import fmt_num, fmt_q
from core.schema import PO_ITEM_MAP, STATUS_FROZEN, WAITING_FOR_PO
from core.sheets import SheetError, get_backend
from pages_src import common, state

KEY = "indent_action"   # (action, indent_id) while a dialog is open
OPENED = "po_opened"      # counts PO windows opened, so their boxes start empty
SEEN = "po_seen_page"    # the page the PO window was last shown on
PAGE = "cur_page"        # the page of this run (set by app.py)


def ask(action: str, indent_id: str) -> None:
    for k in ("pending_action", "review_open", "home_open", "mi_line"):
        st.session_state.pop(k, None)   # only one dialog at a time
    if action == "po":
        _clear_po_state(indent_id)      # 10 Dec: the PO window always opens empty (nothing kept from a cancel)
    st.session_state.pop(SEEN, None)
    st.session_state[KEY] = (action, indent_id)
    st.rerun()


def _close() -> None:
    st.session_state.pop(KEY, None)
    st.session_state.pop("po_replace", None)
    st.session_state.pop(SEEN, None)


def cancel_po() -> None:
    """10 Dec (user): Cancel, Esc, the X and going back (phone) all drop what was typed in the PO window;
    nothing is saved and the next Upload PO starts empty."""
    action = st.session_state.get(KEY)
    if action and action[0] == "po":
        _clear_po_state(action[1])
        _close()


def left_page(page: str) -> None:
    """Called once per run with the page being shown: the PO window was open on another page (the user went
    back or picked another page) -> that is a cancel."""
    seen = st.session_state.get(SEEN)
    if seen is not None and seen != page:
        cancel_po()
    st.session_state[PAGE] = page


def ask_replace(indent_id: str, confirmed_at: str) -> None:
    """7 Dec: open the PO window to replace one PO of a frozen indent (owners, new PO window)."""
    st.session_state["po_replace"] = {indent_id: confirmed_at}
    ask("po", indent_id)


PO_QTY_CSS = """<style>
[class*="st-key-poqty"] [data-testid="stNumberInputContainer"]{background:#FFF8DB !important;border:1.5px solid #E8B10A !important;border-radius:6px !important}
[class*="st-key-poqty"] [data-testid="stNumberInputContainer"] *{background-color:transparent !important}
[class*="st-key-poqty"] [data-testid="stNumberInputStepUp"],[class*="st-key-poqty"] [data-testid="stNumberInputStepDown"]{display:none}
.po-h{font-size:.8rem;color:#6B6F7B}.po-c{font-size:.9rem}.po-r{font-size:.9rem;text-align:right}
</style>"""


def _unsaved_here(indent_id: str) -> bool:
    ind = state.get()
    return ind["mode"] == "edit" and ind["indent_id"] == indent_id and state.changed_vs_base()


def _strip(cur) -> None:
    h = cur.header
    st.markdown(
        "<div class='mt-strip'>"
        f"<span><b>Indent</b>{cur.indent_id}</span><span><b>Delivery</b>{h.delivery_date}</span>"
        f"<span><b>Customer</b>{h.customer}</span><span><b>Store</b>{h.store}</span>"
        f"<span><b>Items</b>{len(cur.lines)}</span></div>", unsafe_allow_html=True)


def _prefill(indent_id: str) -> dict:
    return st.session_state.setdefault("po_prefill", {}).setdefault(indent_id, {})


def _clear_po_state(indent_id: str) -> None:
    pf = st.session_state.get("po_prefill", {})
    pf.pop(indent_id, None)
    for k in [k for k in pf if str(k).startswith(f"{indent_id}>")]:   # other warehouses of a multi-PO file
        pf.pop(k, None)
    st.session_state.get("po_files", {}).pop(indent_id, None)
    for k in [k for k in st.session_state if str(k).startswith(f"po_no_{indent_id}")]:
        st.session_state.pop(k, None)
    st.session_state[OPENED] = st.session_state.get(OPENED, 0) + 1
    st.session_state.pop("po_mismatch", None)


def _diff_table(rows: list[dict]) -> None:
    st.dataframe(pd.DataFrame([{
        "#": i + 1, "Customer SKU Name": r["customer_sku_name"], "Indent qty": fmt_q(r["indent_qty"]),
        "PO qty": fmt_q(r["po_qty"]),
        "Difference": ("+" if r["diff"] > 0 else "") + fmt_num(r["diff"])} for i, r in enumerate(rows)]),
        hide_index=True, width="stretch", column_config={"#": st.column_config.NumberColumn("#", width=40)})


@st.dialog("Upload PO", dismissible=True, on_dismiss=cancel_po, width="large")
def _po_dialog(indent_id: str, user: User) -> None:
    st.session_state[SEEN] = st.session_state.get(PAGE)
    df = indents.read_lines()
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        _close()
        st.rerun()
    _strip(cur)
    line = who.html(who.current_all().get(indent_id))      # 24 Dec: who / when
    if line:
        st.markdown(who.CSS + line, unsafe_allow_html=True)
    window = indents.po_window(indent_id)       # 7 Dec (Mumbai): upload or type, Add PO / Add and freeze
    multi = indents.is_multi_po(cur.header.customer, indent_id)
    info = indents.po_info(indents.read_po_freeze(), indent_id) if multi else None
    need_no = window and config.po_number_needed(cur.header.city, cur.header.customer)
    swap = st.session_state.get("po_replace", {}).get(indent_id) if window and user.can_fix_po else None
    old_po = {}
    if swap:
        old_po = next((x for x in indents.po_parts(indents.read_po_freeze(), indent_id) if x["at"] == str(swap).strip()),
                      None)
        if old_po is None:
            swap, old_po = None, {}
    blocked = ""
    replacing = cur.status == STATUS_FROZEN and user.is_owner and not multi
    adding = multi and indents.can_add_po(cur.header.customer, cur.status, info, indent_id)   # frozen by an earlier PO
    if swap:
        st.warning(f"Replacing PO **{old_po.get('number') or 'without a number'}**: the PO you add here takes its "
                   "place. The indent stays frozen.")
    elif replacing:
        st.warning("This indent already has a PO. Uploading again **replaces** it (only the new PO counts).")
    elif adding:
        pass
    elif cur.status not in WAITING_FOR_PO:
        blocked = f"This indent is {cur.status.lower()}; no more POs can be added."
    elif _unsaved_here(indent_id):
        blocked = ("You have unsaved changes to this indent on the Indent page. "
                   "Update or discard them first.")
    if blocked and not swap:
        st.warning(blocked)
        if st.button("Close", width="stretch"):
            _close()
            st.rerun()
        return
    if window and not swap:
        st.info(f"{cur.header.customer}: upload the PO or type its quantities ({info['pos']} received so far). "
                + ("This indent is already frozen; the new PO is **added** to the earlier one(s)." if adding else
                   "**Add PO** keeps the indent open for more POs; **Add and freeze** closes it."),
                icon=":material/library_add:")
    elif multi:
        st.info(f"{cur.header.customer}: add every PO for this indent, one at a time "
                f"({info['pos']} received so far). " + (
                    "This indent is already frozen; the new PO is **added** to the earlier one(s)." if adding else
                    "Press **End of POs** after the last one; the indent is then frozen and the differences "
                    "are shown."), icon=":material/library_add:")
    pre = _prefill(indent_id)
    can_freeze = config.can_freeze(cur.header.customer) and not multi and not replacing
    shots = can_freeze or (window and config.can_freeze(cur.header.customer))
    if window and not need_no and not info["pos"] and not pre.get("po_qty") and "init" not in pre:
        # no PO number expected (Bigbasket, Reliance, …): the quantities start from the indent, as Freeze did
        pre["po_qty"] = {x.customer_sku_name: float(x.qty) for x in cur.lines}
    ways = ["Upload PO", "Freeze"] if config.po_first(cur.header.customer) else ["Freeze", "Upload PO"]
    how = st.selectbox("PO", ways, key=f"po_how_{indent_id}_{st.session_state.get(OPENED, 0)}") if can_freeze else "Upload PO"
    no_po = how == "Freeze"
    if no_po:
        st.info("No PO file needed. The quantities below start from the indent: change only what differs, "
                "then press **Freeze**. What you freeze is the PO (unchanged = same as the indent).",
                icon=":material/lock:")
        if not pre.get("po_qty") and "init" not in pre:
            pre["po_qty"] = {x.customer_sku_name: float(x.qty) for x in cur.lines}

    # 1. the PO file (read automatically when it is a text PDF)
    c = st.columns([1, 1.6])
    files = st.session_state.setdefault("po_files", {})
    by_hand = False
    newer = window and new_window()          # 14 Dec: the "Upload PO new" page (PO names matched to the indent)
    if newer and not no_po:
        # 14 Dec (user): "Upload File" or "Type by hand"; typing by hand drops a file chosen before
        by_hand = c[1].segmented_control("PO quantities", [WAY_FILE, WAY_HAND], default=WAY_FILE,
                                         key=f"po_way_{indent_id}_{st.session_state.get(OPENED, 0)}",
                                         label_visibility="collapsed") == WAY_HAND
    if no_po or by_hand:
        files.pop(indent_id, None)
    else:
        up = c[1].file_uploader(("PO file (PDF, Excel or screenshot)" if shots else "PO file (PDF or Excel)")
                                + (" · optional" if window else ""),
                                type=["pdf", "xlsx", "xls", "csv"] + (["png", "jpg", "jpeg", "webp"] if shots else []),
                                key=f"po_file_{indent_id}_{st.session_state.get(OPENED, 0)}")
        if up is not None:
            files[indent_id] = (up.name, up.getvalue())
        elif indent_id in files:
            c[1].caption(f"Using **{files[indent_id][0]}** chosen earlier (choose another file to replace it).")
    file_name, file_bytes = files.get(indent_id, (None, None))
    ext = (file_name or "").rsplit(".", 1)[-1].casefold()
    is_pdf, is_sheet = ext == "pdf", ext in ("xlsx", "xls", "csv")
    read = (_read(file_bytes) if is_pdf else _read_sheet(file_bytes, ext, cur.header.store)) \
        if file_bytes and (is_pdf or is_sheet) else None
    multi_file = None          # 28 Dec (user): one file, a PO per page, each on its own indent (Amazon Mumbai)
    if (read is not None and is_pdf and window and not swap and not replacing
            and multi_po_file.on(cur.header.city, cur.header.customer)):
        pos = _read_pos(file_bytes)
        if len(pos) > 1:
            multi_file = _multi_overview(cur, pos, indent_id)
            read = multi_file["mine"] or po_reader.POReadResult(
                lines=[], checks=[f"No page of this file is for {cur.header.store}: type the quantities, or open "
                                  "the Upload PO of an indent named above."])
            if multi_file["mine"] is not None:
                file_name = f"{file_name} · page {multi_file['page']}"
    if file_bytes and not (is_pdf or is_sheet):
        with st.expander("The screenshot", expanded=False):
            st.image(file_bytes, width=360)
    no_key = f"po_no_{indent_id}_{st.session_state.get(OPENED, 0)}"     # new box on every open: nothing kept
    if pre.get("po_number") and no_key not in st.session_state:
        st.session_state[no_key] = pre["po_number"]                     # back from "fix the indent to match"
    if read and read.po_number and not st.session_state.get(no_key):
        st.session_state[no_key] = read.po_number
    po_number = c[0].text_input("PO number *" if need_no else "PO number", key=no_key,
                                placeholder="as printed on the PO")
    pre["po_number"] = po_number
    so_far = (info or {}).get("qty") or {}
    if swap:                                           # the PO being replaced no longer counts
        so_far = {k: v - float(old_po.get("qty", {}).get(k, 0)) for k, v in so_far.items()}
    so_far = {k.strip().casefold(): v for k, v in so_far.items()}

    learned: list[dict] = []
    plan: dict = {}
    if read and read.lines and newer:
        this_po, learned, plan = _match_table(cur, read, po_number, indent_id, pre, so_far,
                                              place_known=multi_file is not None)
    elif read and read.lines:
        this_po, learned, plan = _read_table(cur, read, po_number, indent_id, user)
    else:
        if read is not None:
            st.warning(" ".join(read.checks) or "No item lines found in this file: type the quantities.")
        this_po = _manual_table(cur, pre, indent_id, multi, so_far, boxes=window)
    _earlier_pos(cur, indent_id, this_po, first=window)
    tot_i = sum(float(x.qty) for x in cur.lines)
    st.caption(f"Indent total **{fmt_num(tot_i)}** · this PO **{fmt_num(sum(this_po.values()))}**"
               + (f" · earlier POs **{fmt_num(sum(so_far.values()))}**" if multi else ""))

    # 3. differences (multi-PO: shown after End of POs)
    diffs = [] if multi else [r for r in indents.po_vs_indent(cur.lines, {"qty": this_po}, customer=cur.header.customer) if not r["ok"]]
    if diffs:
        st.warning(f"**{len(diffs)} item(s) differ from the indent.** The PO is still uploaded; the "
                   "difference is flagged on the indent and in the hourly tracker.")
        _diff_table(diffs)
    all_pos = dict((info or {}).get("qty") or {})
    for k, v in (old_po.get("qty") or {}).items():
        all_pos[k] = all_pos.get(k, 0.0) - v
    for k, v in this_po.items():
        all_pos[k] = all_pos.get(k, 0.0) + v
    win_diffs = [r for r in indents.po_vs_indent(cur.lines, {"qty": all_pos}, customer=cur.header.customer)
                 if not r["ok"]] if window and this_po else []
    if win_diffs and info["pos"]:          # 10 Dec: on the first PO the colour table above already shows it
        with st.expander(f"{len(win_diffs)} item(s) differ from the indent (all POs together)"):
            _diff_table(win_diffs)

    mail_on = mailer.po_mail_on()          # 23 Dec: PO e-mails stopped for now
    if mail_on:
        to = ", ".join(mailer.po_recipients(cur.header))
        st.caption(("Each PO is e-mailed (SO / PO) at once to " if multi else
                    "Uploading freezes the indent. The SO / PO e-mail goes at once to ")
                   + (to or "nobody yet (add recipients on the Access page)") + ".")
    elif not multi:
        st.caption("Uploading freezes the indent.")
    mail_again = mail_on and replacing and st.checkbox("E-mail the replaced PO again", value=False, key=f"po_mail_{indent_id}")
    b = st.columns(3 if multi else 2)
    label = "Add PO" if window else "Replace PO" if replacing else "Add this PO" if multi else ("Upload with differences" if diffs else "Upload PO")
    if no_po:
        label = "Freeze with differences" if diffs else "Freeze"
        file_name = "No PO file (frozen in the app)"
    if window and not file_bytes:
        file_name = "No PO file (typed in the app)"
    if swap:
        why = st.text_input("Reason for replacing *", key=f"po_why_{indent_id}", placeholder="wrong PO uploaded")
        need = [w for w, ok in (("type the PO number", po_number.strip() or not need_no),
                                ("type the PO qty of at least one item", this_po),
                                ("give the reason", why.strip())) if not ok]
        if need:
            st.caption("To replace: " + " and ".join(need) + ".")
        b = st.columns(2)
        if b[0].button("Replace PO", icon=":material/swap_horiz:", type="primary", width="stretch",
                       disabled=bool(need)):
            dup = indents.po_duplicate(indents.read_po_freeze(), indent_id, po_number,
                                       file_name if file_bytes else "", skip_at=swap)
            if dup:
                st.error(dup)
                return
            link, note = "", ""
            folder = config.po_drive_folder_id()
            backend = get_backend()
            if file_bytes and (folder or backend.mode == "local"):
                try:
                    link = backend.upload_pdf(f"{indent_id} - {file_name}", file_bytes, folder)
                except SheetError as e:
                    note = f" The file itself was not stored: {e}"
            try:
                with st.spinner("Replacing the PO…"):
                    _learn(learned)
                    this_po, note_new = _name_new_items(backend, cur, this_po, user)
                    indents.replace_po(indent_id, swap, file_name, user.email, po_file_link=link, po_qty=this_po,
                                       po_number=po_number.strip(), reason=why)
            except SheetError as e:
                st.error(f"PO not replaced. {e}")
                return
            pricing.after_po(cur, read, po_number, this_po, user.email, file_name, _item_map(cur.header.customer))
            snap = indents.snapshot(indents.read_lines(fresh=True), indent_id) or cur
            with st.spinner("E-mailing the SO / PO…" if mail_on else "Saving…"):
                sent, mail_msg = mailer.send_so_mail(snap, file_name, file_bytes, user.email,
                                                     po_number=po_number.strip(), po_qty=this_po)
            alerts.after_end_of_pos(snap, indents.po_info(indents.read_po_freeze(), indent_id))
            _clear_po_state(indent_id)
            _close()
            common.flash("success", f"{indent_id}: PO {old_po.get('number') or ''} replaced by "
                         f"PO {po_number or file_name}. The indent stays frozen." + note + note_new)
            if mail_msg:
                common.flash("success" if sent else "warning", mail_msg)
            st.rerun()
        if b[1].button("Cancel", width="stretch"):
            _clear_po_state(indent_id)
            _close()
            st.rerun()
        return
    only_freeze = bool(window and not this_po and not file_bytes and info["pos"] > 0
                       and cur.status in WAITING_FOR_PO)       # the last PO was added with Add PO: just freeze
    need = [w for w, ok in (("type the PO number", po_number.strip() or not need_no),
                            ("choose the PO file", file_bytes or no_po or window),
                            ("type the PO qty of at least one item", this_po)) if not ok]
    from_file = bool(read and read.lines)
    # 10 Dec (user): to freeze, every indent item needs a PO qty (0 = not coming); a file fills the 0s itself
    missing = [r["customer_sku_name"] for r in indents.po_vs_indent(cur.lines, {"qty": all_pos},
                                                                    customer=cur.header.customer)
               if r["po_qty"] is None] if window else []
    if window:
        if missing and (this_po or info["pos"]):
            st.caption(f"{len(missing)} item(s) have no PO qty yet. **Add PO** keeps them waiting for the next PO. "
                       + ("**Add and freeze** sets them to 0 (not in the file)." if from_file else
                          "To freeze, type **0** for an item that is not coming."))
        others = [o for o in (multi_file or {}).get("others", []) if o["use"]]
        n_all = len(others) + 1
        add = b[0].button(f"Add {n_all} POs" if others else label, icon=":material/upload_file:", width="stretch",
                          key=f"po_add_{indent_id}")
        and_freeze = b[1].button(f"Add and freeze all {n_all}" if others else "Add and freeze", icon=":material/lock:",
                                 type="primary", width="stretch", key=f"po_addfz_{indent_id}")
        if add or and_freeze:
            zero_fill = bool(this_po) and info["pos"] > 0 and all(v == 0 for v in this_po.values())
            errs = po_errors(freeze=bool(and_freeze), only_freeze=only_freeze, has_number=bool(po_number.strip()),
                             need_number=need_no and not zero_fill, typed=len(this_po), missing=len(missing),
                             from_file=from_file)
            if errs:
                st.error(" ".join(errs))
                add = and_freeze = False
            elif and_freeze and missing and from_file:
                this_po = {**this_po, **{k: 0.0 for k in missing}}
    else:
        if need:
            st.caption("To upload: " + " and ".join(need) + ".")
        add = b[0].button(label, icon=":material/upload_file:", type="primary", width="stretch",
                          disabled=bool(need))
        and_freeze = False
    if and_freeze and only_freeze:
        try:
            with st.spinner("Freezing…"):
                indents.end_pos(indent_id, cur.version, user.email)
        except SheetError as e:
            st.error(f"Not done. {e}")
            return
        alerts.after_end_of_pos(cur, info)
        _clear_po_state(indent_id)
        _close()
        common.flash("success", f"{indent_id} is frozen with {info['pos']} PO(s).")
        st.rerun()
    if add or and_freeze:
        # 15 Dec (user): the same PO number / file cannot be added twice (this indent or another one)
        zeros_only = bool(this_po) and not file_bytes and all(float(v or 0) == 0 for v in this_po.values())
        dup = indents.po_duplicate(indents.read_po_freeze(), indent_id, po_number,
                                   file_name if file_bytes else "", same_indent=not replacing)
        if dup and zeros_only:      # only 0s typed to close the indent: kept, without repeating the number
            dup, po_number = "", ""
        if dup:
            st.error(dup)
            add = and_freeze = False
    if add or and_freeze:
        link, note = "", ""
        folder = config.po_drive_folder_id()
        backend = get_backend()
        if file_bytes and (folder or backend.mode == "local"):
            try:
                with st.spinner("Saving the PO file…"):
                    link = backend.upload_pdf(f"{indent_id} - {file_name}", file_bytes, folder)
            except SheetError as e:
                note = f" The file itself was not stored: {e}"
        try:
            with st.spinner("Saving the PO…"):
                _learn(learned)
                cur, note_plan = _apply_plan(backend, cur, plan, user)
                note += note_plan
                this_po, note_new = _name_new_items(backend, cur, this_po, user)
                note += note_new
                v, frozen_now = indents.freeze(indent_id, cur.version, file_name, user.email, po_file_link=link,
                                               po_qty=this_po, po_number=po_number.strip(),
                                               po_has_extra=any(k not in {x.customer_sku_name for x in cur.lines}
                                                                for k in this_po), replace=replacing)
        except SheetError as e:
            st.error(f"PO not saved. {e}")
            return
        if state.get()["mode"] == "edit" and state.get()["indent_id"] == indent_id:
            state.start_new()
        ended = ""
        if and_freeze:
            try:
                with st.spinner("Freezing…"):
                    now = indents.snapshot(indents.read_lines(fresh=True), indent_id) or cur
                    indents.end_pos(indent_id, now.version, user.email)
                ended = " The indent is frozen."
            except SheetError as e:
                ended = f" The PO is saved but the indent was NOT frozen: {e}"
        snap = indents.snapshot(indents.read_lines(fresh=True), indent_id) or cur
        # 23 Dec: the PO's prices are kept for the Pricing pages (background, never blocks; core/pricing.py)
        pricing.after_po(cur, read, po_number, this_po, user.email, file_name, _item_map(cur.header.customer))
        alerts.after_po(cur, this_po, multi)       # 26 Nov: device alerts (background, never blocks)
        if and_freeze and ended.endswith("frozen."):
            alerts.after_end_of_pos(snap, indents.po_info(indents.read_po_freeze(), indent_id))
        if replacing and not mail_again:
            sent, mail_msg = True, "No e-mail sent (PO replaced)." if mail_on else ""
        else:
            with st.spinner("E-mailing the SO / PO…" if mail_on else "Saving…"):
                sent, mail_msg = mailer.send_so_mail(snap, file_name, file_bytes, user.email,
                                                     po_number=po_number.strip(), po_qty=this_po)
        for o in (multi_file or {}).get("others", []) if multi_file else []:
            if o["use"]:
                common.flash(*_save_other(o, file_name.rsplit(" · page ", 1)[0], user, bool(and_freeze)))
        _clear_po_state(indent_id)
        _close()
        what = f"PO {po_number or file_name}"
        common.flash("success" if not ended or ended.endswith("frozen.") else "warning",
                     f"{indent_id}: {what} added.{ended}"
                     + (f" {len(win_diffs)} item(s) differ from the indent." if win_diffs and ended else "") + note
                     if and_freeze else
                     f"{indent_id}: {what} added. Add the next PO, or use Add and freeze on the last one." if window
                     else f"{indent_id}: {what} added. Add the next PO or press End of POs." if multi
                     else f"{indent_id} is frozen with {what} (version {v})."
                     + (f" {len(diffs)} item(s) differ from the indent." if diffs else "") + note)
        if mail_msg:
            common.flash("success" if sent else "warning", mail_msg)
        st.rerun()
    if multi and not window and b[1].button("End of POs", icon=":material/done_all:", width="stretch",
                             disabled=info["pos"] == 0,
                             help="No more POs for this indent: freeze it and show the differences"):
        st.session_state[KEY] = ("end", indent_id)
        st.rerun()
    if b[-1].button("Cancel", width="stretch", key=f"po_cancel_{indent_id}"):
        cancel_po()
        _close()
        st.rerun()


def po_errors(*, freeze: bool, only_freeze: bool, has_number: bool, need_number: bool, typed: int,
              missing: int, from_file: bool) -> list[str]:
    """10 Dec (user): what stops **Add PO** / **Add and freeze** in the PO window.
    - Add PO: the PO number (where it is a must) and at least one qty; the other items may stay blank.
    - Add and freeze: every indent item needs a qty on some PO, typed 0 when it is not coming. A file fills
      those 0s itself. With earlier POs and nothing new typed it only freezes (no number needed)."""
    errs = []
    if not (freeze and only_freeze):
        if need_number and not has_number:
            errs.append("Type the PO number.")
        if not typed:
            errs.append("Type the PO qty of at least one item, or upload the PO file.")
    if freeze and missing and not from_file:
        errs.append(f"{missing} item(s) have no PO qty. Type 0 for an item that is not coming, then freeze.")
    return errs


def _name_new_items(backend, cur, this_po: dict, user: User) -> tuple[dict, str]:
    """24 Nov: an item on the PO that is not on the indent gets a name in our style ('Plum - 2 pcs' ->
    '2PC - Plum') and, when its fruit is known, is added to the master (All Cux City + New) so it can
    be picked on later indents. The PO is saved either way."""
    from core import master_add, masters
    on_indent = {" ".join(x.customer_sku_name.split()).casefold() for x in cur.lines}
    out, add = {}, []
    try:
        m = masters.load_masters()
        parents = sorted({str(p) for p in m.sku["Parent SKU"] if str(p).strip()})
    except Exception:  # noqa: BLE001 - naming is a convenience; never block the PO
        m, parents = None, []
    for k, v in this_po.items():
        if " ".join(str(k).split()).casefold() in on_indent:
            out[k] = v
            continue
        name = master_add.new_sku_name(str(k)) or str(k)
        out[name] = out.get(name, 0.0) + v
        parent = master_add.guess_parent(name, parents) if parents else ""
        if m is not None and parent and not m.parent_of(cur.header.city, cur.header.customer, name):
            add.append({"Parent SKU": parent, "Customer SKU Name": name, "Variety": "",
                        "Lot": master_add.lot_of(name)})
    if not add:
        return out, ""
    try:
        master_add.add_items(backend, cur.header.city, cur.header.customer, add, user.email)
        masters.clear_cache()
    except Exception:  # noqa: BLE001
        return out, ""
    return out, f" {len(add)} new item(s) added to the SKU list."


NOT_OURS = "— not in our list"


def _date_note(read, h) -> None:
    """15 Dec: the PO prints a delivery date (Zomato Hyperpure) that is not the indent's -> yellow note."""
    d = getattr(read, "delivery_date", "") or ""
    if not d or str(h.delivery_date)[:10] == d:
        return
    try:
        from datetime import date as _d
        show = lambda x: _d.fromisoformat(str(x)[:10]).strftime("%d %b %Y")  # noqa: E731
        st.warning(f"The PO's delivery date is **{show(d)}**, but this indent is for **{show(h.delivery_date)}**.")
    except ValueError:
        st.warning(f"The PO's delivery date is **{d}**, but this indent is for **{h.delivery_date}**.")


@st.cache_data(show_spinner="Reading the PO…", max_entries=20)
def _read(data: bytes):
    return po_reader.read_pdf(data)


@st.cache_data(show_spinner="Reading the PO…", max_entries=20)
def _read_pos(data: bytes):
    return po_reader.read_pdf_pos(data)


MULTI_CSS = """<style>
.mpf-t{width:100%;border-collapse:collapse;font-size:.88rem}.mpf-t th{text-align:left;color:#666;font-weight:500;
padding:.3rem .4rem;border-bottom:1px solid #ddd}.mpf-t td{padding:.35rem .4rem;border-bottom:1px solid #eee;vertical-align:middle}
.mpf-me{background:#EAF2FD}.mpf-c{border-radius:6px;padding:.05rem .45rem;font-size:.8rem;white-space:nowrap;
display:inline-block;margin:.05rem .1rem}.mpf-g{background:#d8f0d8;color:#1d5a1d}.mpf-r{background:#F8C9C9;color:#7a1f1f}
.mpf-o{background:#FFD3A1;color:#6b3a00}.mpf-y{background:#FFE89A;color:#5a4400}.mpf-n{background:#eee;color:#444}
</style>"""


def _po_plan(snap, po) -> tuple[dict, list[dict], int]:
    """One page laid on its indent, as the PO window lays a file on the indent it is opened from: PO qty per
    indent item (a PO line with no item = a new line in our style), the compare rows, lines to check."""
    h = snap.header
    try:
        m = load_masters()
    except Exception:  # noqa: BLE001
        m = None

    def parent_of(name: str) -> str:
        return (m.parent_of(h.city, h.customer, name) if m is not None else "") or ""
    got = match_lines(snap.lines, po.lines, _candidates(snap), _item_map(h.customer), parent_of, place_known=True)
    qty: dict[str, float] = {}
    check = 0
    for e in got:
        name = snap.lines[e["at"]].customer_sku_name if e["at"] is not None else (e["known"] or _our(e["name"]))
        qty[name] = qty.get(name, 0.0) + float(e["qty"] or 0)
        check += e["at"] is not None and e["how"] != "sure"
    return qty, indents.po_vs_indent(snap.lines, {"qty": qty}, customer=h.customer), check


def _short(name: str) -> str:
    """'1Pc - Avocado' -> 'Avocado (1Pc)': the fruit first, so a short result line reads at a glance."""
    head, sep, rest = name.partition(" - ")
    return f"{rest} ({head})" if sep and len(head) <= 8 else name


def _result(rows: list[dict]) -> str:
    """28 Dec 5 PM (user: 'clustered, hard to understand'): what differs, in words, with the item names."""
    bits = []
    for x in rows:
        ind, po_q = x["indent_qty"], x["po_qty"]
        n = escape(_short(x["customer_sku_name"]))
        if ind is None:
            bits.append(f"<span class='mpf-c mpf-o'>+ {n} · {fmt_num(po_q)} (not on indent)</span>")
        elif po_q is None:
            bits.append(f"<span class='mpf-c mpf-r'>{n} not on PO</span>")
        elif not x["ok"]:
            d = x["diff"]
            bits.append(f"<span class='mpf-c {'mpf-r' if d < 0 else 'mpf-y'}'>{n} "
                        f"{'' if d < 0 else '+'}{fmt_num(d)}</span>")
    return " ".join(bits) or "<span class='mpf-c mpf-g'>✓ Same as indent</span>"


def _multi_overview(cur, pos: list, indent_id: str) -> dict:
    """28 Dec (user-approved preview): the file's POs, one row per page: warehouse read from the page, our
    indent of that delivery point on this indent's day, PO qty and how it compares. This indent's page is
    laid out below as usual; every other page can be ticked to be added with it (Add N POs / Add and freeze all)."""
    h = cur.header
    try:
        stores = load_masters().stores_for(h.city, h.customer)
    except Exception:  # noqa: BLE001
        stores = []
    df = indents.read_lines()
    now = indents.current_rows(df)
    po_tab = indents.read_po_freeze()
    mine, page, others, rows = None, 0, [], []
    for k, po in enumerate(pos, start=1):
        store = multi_po_file.site_store(po.text, stores)
        iid = multi_po_file.find_indent(now, h.city, h.customer, store, h.delivery_date) if store else ""
        snap = indents.snapshot(df, iid) if iid else None
        r = {"page": k, "po": po, "store": store, "iid": iid, "snap": snap, "use": False, "why": "", "qty": {}}
        if iid == indent_id:
            mine, page = po, k
            r["why"] = "this indent"
        elif not store:
            r["why"] = "warehouse not found on the page"
        elif snap is None:
            r["why"] = f"no indent for {store} on this day"
        else:
            info = indents.po_info(po_tab, iid)
            open_ = snap.status in WAITING_FOR_PO or indents.can_add_po(snap.header.customer, snap.status, info, iid)
            dup = indents.po_duplicate(po_tab, iid, po.po_number) if po.po_number else ""
            if not open_:
                r["why"] = f"{iid} is {snap.status.lower()}"
            elif dup:
                r["why"] = "PO already added"
            else:
                r["qty"], r["rows"], r["check"] = _po_plan(snap, po)
                done = (info or {}).get("qty") or {}
                r["so_far"] = {k.strip().casefold(): v for k, v in done.items()}
        rows.append(r)
    for r in rows:   # this indent's page too, so every warehouse gets the same one-line result
        if r["iid"] == indent_id and r["snap"] is not None:
            r["mine_qty"], r["rows"], r["check"] = _po_plan(r["snap"], r["po"])
    st.markdown(MULTI_CSS, unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown(f"**This file has {len(pos)} POs** · {h.customer} · delivery {h.delivery_date}. "
                    "Each PO goes to the indent of its own warehouse.")
        top = st.container()      # filled last: the results follow the names mapped below
        others = [r for r in rows if r["iid"] != indent_id]
        for r in others:
            if not r["qty"]:
                continue
            with st.expander(f"Map names · {r['store']} · {r['iid']} · PO {r['po'].po_number or '—'}",
                             expanded=bool(r["check"])):
                pre = st.session_state.setdefault("po_prefill", {}).setdefault(f"{indent_id}>{r['iid']}", {})
                qty, r["learned"], _ = _match_table(r["snap"], r["po"], r["po"].po_number, r["iid"], pre,
                                                    r.get("so_far", {}), place_known=True, compact=True)
                r["qty"] = qty
                r["rows"] = indents.po_vs_indent(r["snap"].lines, {"qty": qty}, customer=r["snap"].header.customer)
        with top:
            body = []
            for r in rows:
                me = r["iid"] == indent_id
                res = _result(r["rows"]) if r.get("rows") is not None and (me or r["qty"]) \
                    else f"<span class='mpf-c mpf-r'>{escape(r['why'])}</span>"
                body.append(f"<tr class='{'mpf-me' if me else ''}'><td><b>{escape(r['store'] or '—')}</b>"
                            + (" <span class='mpf-c mpf-n'>this indent · map below</span>" if me else "")
                            + f"</td><td>{escape(r['iid'] or '—')}</td><td>{escape(r['po'].po_number or '—')}</td>"
                            f"<td style='text-align:right'>{fmt_num(r['po'].total_qty)}</td><td>{res}</td></tr>")
            st.markdown("<table class='mpf-t'><tr><th>Warehouse</th><th>Indent</th><th>PO no.</th>"
                        "<th style='text-align:right'>PO qty</th><th>Compared with the indent</th></tr>"
                        + "".join(body) + "</table>", unsafe_allow_html=True)
            if any(r["qty"] for r in others):
                st.markdown("<div class='po-h' style='margin-top:.5rem'>Add these POs too (untick to leave one for "
                            "later) · open a warehouse below to check its names</div>", unsafe_allow_html=True)
                cols = st.columns(max(len(others), 1))
                for c_, r in zip(cols, others):
                    r["use"] = c_.checkbox(f"{r['store']} · {r['iid']}", value=bool(r["qty"]),
                                           disabled=not r["qty"],
                                           key=f"mpf_{indent_id}_{st.session_state.get(OPENED, 0)}_{r['page']}")
    return {"mine": mine, "page": page, "others": rows if mine is not None else []}


def _save_other(r: dict, file_name: str, user: User, and_freeze: bool) -> tuple[str, str]:
    """Add one page of a multi-PO file to its own indent (as Add PO / Add and freeze would there)."""
    iid, snap, po = r["iid"], r["snap"], r["po"]
    qty = dict(r["qty"])
    try:
        backend = get_backend()
        _learn(r.get("learned") or [])
        qty, _ = _name_new_items(backend, snap, qty, user)
        if and_freeze:       # 10 Dec rule: from a file, items not on it are 0
            for x in snap.lines:
                qty.setdefault(x.customer_sku_name, 0.0)
        indents.freeze(iid, snap.version, f"{file_name} · page {r['page']}", user.email, po_qty=qty,
                       po_number=po.po_number, po_has_extra=any(k not in {x.customer_sku_name for x in snap.lines}
                                                                for k in qty))
        if and_freeze:
            now = indents.snapshot(indents.read_lines(fresh=True), iid) or snap
            indents.end_pos(iid, now.version, user.email)
        alerts.after_po(snap, qty, True)
    except SheetError as e:
        return "warning", f"{iid}: PO {po.po_number} (page {r['page']}) NOT saved: {e}"
    return "success", f"{iid}: PO {po.po_number} (page {r['page']}) added" + (" and frozen." if and_freeze else ".")


@st.cache_data(show_spinner="Reading the PO…", max_entries=20)
def _read_sheet(data: bytes, ext: str, store: str = ""):
    """24 Nov: a PO sent as Excel / CSV: item + qty columns read like an attached order (same matching
    and checks as a PDF PO). Unreadable -> no lines, quantities typed by hand."""
    return read_sheet(data, ext, store)


def read_sheet(data: bytes, ext: str, store: str = ""):
    import io

    import pandas as pd
    from core import order_reader
    try:
        if ext == "csv":
            got = order_reader.sheet_lines(pd.read_csv(io.BytesIO(data), header=None, dtype=object).values.tolist())
            text = ""
        else:
            got = order_reader._excel(data, store)
            text = got.text or ""
    except Exception as e:  # noqa: BLE001 - any unreadable file
        return po_reader.POReadResult(lines=[], checks=[f"Could not read this file ({e}). Type the quantities."])
    if got is None or not got.lines:
        return po_reader.POReadResult(lines=[], checks=["No item and qty columns found in this file: "
                                                        "type the quantities."])
    return po_reader.POReadResult(lines=list(got.lines), text=text,
                                  po_number=got.po_number or po_reader._po_number(text),
                                  delivery_date=got.delivery_date)


def _candidates(cur) -> list[str]:
    names = [x.customer_sku_name for x in cur.lines]
    try:
        m = load_masters()
        h = cur.header
        for p in m.parents(h.city, h.customer):
            names += m.sku_names(h.city, h.customer, p)
    except Exception:  # noqa: BLE001 - the indent's own items are enough to match
        pass
    return list(dict.fromkeys(names))


def _item_map(customer: str) -> dict[str, str]:
    try:
        df = indents._cached_tab(PO_ITEM_MAP)
    except SheetError:
        return {}
    if df.empty:
        return {}
    df = df[df["Customer"].astype(str).str.strip().str.casefold() == customer.strip().casefold()]
    out = {}
    for r in df.to_dict("records"):
        for k in (r.get("PO Item Code"), r.get("PO Item Name")):
            if str(k or "").strip() and str(r.get("Customer SKU Name") or "").strip():
                out[str(k).strip()] = str(r["Customer SKU Name"]).strip()
    return out


def _norm(s) -> str:
    return " ".join(str(s or "").split()).casefold()


def _learn(rows: list[dict]) -> None:
    """Save the user's matches to PO_Item_Map, so the next PO matches by itself."""
    if rows:
        try:
            get_backend().append_dicts(PO_ITEM_MAP, rows)
            indents.clear_cache()
        except SheetError:
            pass


HOW = {"map": "✓ saved match", "name": "✓ same name", "close": "✓ close name", "guess": "? best guess",
       "fruit": "🟡 same fruit · confirm", "new": "🆕 new name", "": "✗ pick SKU"}


def fruit_match_on(customer: str, city: str) -> bool:
    """25 Nov (user): only Swiggy Bangalore POs are matched by fruit ('Bulk Semiripe Imported Avocado' ->
    the indent's avocado), with a confirm tick. Secret `fruit_match` {customer: [city word]}."""
    rules = config.get("fruit_match", {"Swiggy": ["Bangalore"]}) or {}
    for cust, words in dict(rules).items():
        if _norm(customer).startswith(_norm(cust)):
            words = [words] if isinstance(words, str) else list(words or [])
            return not words or any(_norm(w) in _norm(city) for w in words)
    return False


def same_fruit(po_name: str, indent_lines: list, taken: set[str], po_qty: float | None = None) -> str | None:
    """The indent line of the fruit named in the PO line (lines already matched by name on this PO skipped).
    The fruit is a Parent SKU of the indent ('Avocado', 'Blueberries') or, when the PO gives only the variety
    ('Fuji 1 Pc'), the variety of an indent line. Best line: same variety, then most shared words, then the
    qty closest to the PO qty (biggest qty when the PO qty is not known). None = the PO names no fruit of it."""
    n = _norm(po_name)
    pwords = set(re.findall(r"[a-z]+", n))
    fruits = sorted({(x.parent_sku or "").strip() for x in indent_lines if (x.parent_sku or "").strip()},
                    key=len, reverse=True)
    fruit = next((f for f in fruits if _norm(f)[:-1 if _norm(f).endswith("y") else None] in n), None)   # berries

    def variety_of(x) -> set[str]:
        return {w for w in re.findall(r"[a-z]+", _norm(getattr(x, "variety", "") or "")) if len(w) > 2}
    if not fruit:                                          # 'Fuji 1 Pc': the variety names the fruit
        hit = [x for x in indent_lines if variety_of(x) & pwords]
        if not hit:
            return None
        fruit = hit[0].parent_sku
    pool = [x for x in indent_lines if _norm(x.parent_sku) == _norm(fruit)]
    free = [x for x in pool if _norm(x.customer_sku_name) not in taken] or pool
    words = pwords - {_norm(fruit), "pc", "pcs", "piece", "pieces", "kg", "g", "gm", "box", "bulk", "pack"}

    def score(x):
        q = float(x.qty or 0)
        return (len(variety_of(x) & pwords), len(words & set(re.findall(r"[a-z]+", _norm(x.customer_sku_name)))),
                -abs(q - po_qty) if po_qty else q)
    return max(free, key=score).customer_sku_name


NEW_ITEM = "— new item (not on indent)"


def _fruit_words(text: str) -> set[str]:
    words = set(re.findall(r"[a-z]+", str(text or "").casefold()))
    return words | {w[:-3] + "y" for w in words if w.endswith("ies")} | {w[:-1] for w in words if w.endswith("s")}


def po_parent(name: str, parents: list[str]) -> str:
    """4 Dec: the Parent SKU named in a PO line ('Bulk PP Avocado 1.00 Piece' -> 'Avocado'; 'Blueberries' matches
    'Blueberry'); the longest when several; '' when the name names none."""
    from core import master_add
    words = _fruit_words(name)
    for w, parent in master_add.PARENT_HINTS.items():
        if set(w.split()) <= words and parent in parents:
            return parent
    hits = [p for p in parents if p and _fruit_words(p) and _fruit_words(p) <= words]
    return max(hits, key=len) if hits else ""


def _read_table(cur, read, po_number: str, indent_id: str, user: User) -> tuple[dict, list[dict], dict]:
    """4 Dec (user): the lines read from the PO, every customer. 'Our SKU' offers only this customer's SKU names of
    the line's own fruit (Parent SKU) plus the PO's own name in our style ('Bulk PP Avocado 1.00 Piece' ->
    '1PC - Bulk PP Avocado'). A name we know (saved link / same name) starts on it, any other line starts on the
    PO's own name. A PO name that is not in the sheet yet is ALWAYS added to All Cux City + New for this city +
    customer under its fruit (spec copied from the SKU it is mapped to, else empty), and the choice is saved to
    PO_Item_Map so the next PO matches by itself. Keeping the new name, 'Indent item' can rename an indent item
    to it. Returns (PO qty per SKU, links to save, plan {'new': [...], 'rename': {...}})."""
    from core import master_add
    h = cur.header
    cands = _candidates(cur)
    known = {_norm(c): c for c in cands}
    lines = po_reader.match(read.lines, cands, _item_map(h.customer),
                            prefer=[x.customer_sku_name for x in cur.lines])
    own = {_norm(x.customer_sku_name): x for x in cur.lines}
    try:
        m = load_masters()
        cust_parents = list(m.parents(h.city, h.customer))
        all_parents = sorted({str(p) for p in m.sku["Parent SKU"] if str(p).strip()})
    except Exception:  # noqa: BLE001
        m, cust_parents, all_parents = None, [], []

    def parent_of_sku(name: str) -> str:
        line = own.get(_norm(name))
        if line is not None and line.parent_sku:
            return line.parent_sku
        return (m.parent_of(h.city, h.customer, name) if m is not None else "") or ""

    rows = []
    for x in lines:
        nn = master_add.new_sku_name(x.name) or " ".join(str(x.name).split())
        is_new = _norm(nn) not in known
        if not (x.how in ("map", "name") and x.sku):
            if is_new:
                x.sku, x.how = nn, "new"
            else:
                x.sku, x.how = known[_norm(nn)], "name"
        parent = ((parent_of_sku(x.sku) if x.how in ("map", "name") else "")
                  or po_parent(x.name, cust_parents) or po_parent(x.name, all_parents))
        same = [c for c in cands if parent and _norm(parent_of_sku(c)) == _norm(parent)]
        opts = list(dict.fromkeys(([nn] if is_new else []) + (same if parent else cands)
                                  + ([x.sku] if x.sku else [])))
        rows.append({"x": x, "nn": nn, "is_new": is_new, "parent": parent, "opts": opts + [NOT_OURS]})
    ok = not read.checks
    msg = (f"**Read from the PDF:** {len(lines)} line(s) · qty **{fmt_num(read.total_qty)}**"
           + (f" · PO value ₹{read.total:,.2f}" if read.total else "")
           + (" · totals check ✓" if ok and read.total else ""))
    (st.success if ok else st.warning)(msg + ("" if ok else "\n\n" + "\n".join(f"- {c}" for c in read.checks)))
    _date_note(read, h)
    store = po_reader.store_hint(po_number, config.po_store_prefixes())
    if store and store.strip().casefold() != h.store.strip().casefold():
        st.error(f"PO number {po_number} looks like **{store}**, but this indent is for **{h.store}**.")
    key0 = f"po_read_{indent_id}_{hash(read.po_number)}_{len(lines)}"
    widths = [0.35, 2.6, 0.7, 3.2, 2.2, 1.3, 1.2]
    with st.container(border=True):
        for col, head in zip(st.columns(widths), ["#", "On the PO", "Qty", "Our SKU", "Indent item", "Match",
                                                   "Vs indent"]):
            col.caption(f"**{head}**")
        picks, inds = [], []
        taken = {_norm(r["x"].sku) for r in rows if r["x"].how in ("map", "name")}
        for i, r in enumerate(rows):
            x = r["x"]
            c = st.columns(widths, vertical_alignment="center")
            c[0].write(str(i + 1))
            c[1].write(x.name + (f"  \n:gray[{x.code}]" if x.code else ""))
            c[2].write(fmt_num(x.qty))
            pick = c[3].selectbox("Our SKU", r["opts"], index=r["opts"].index(x.sku) if x.sku in r["opts"] else 0,
                                  key=f"{key0}_sku_{i}", label_visibility="collapsed",
                                  format_func=lambda o, nn=r["nn"], new=r["is_new"]: f"🆕 {o}" if new and o == nn else o)
            ind = None
            if pick == r["nn"] and r["is_new"]:
                free = [y.customer_sku_name for y in cur.lines if _norm(y.customer_sku_name) not in taken
                        and (not r["parent"] or _norm(y.parent_sku) == _norm(r["parent"]))]
                ind = c[4].selectbox("Indent item", [NEW_ITEM] + free, key=f"{key0}_ind_{i}",
                                     label_visibility="collapsed",
                                     help="Keep it as a new item, or choose the indent item this PO name replaces "
                                          "(that item is renamed to the PO's name, its spec is copied)")
            else:
                c[4].caption("—")
            how = x.how if pick == x.sku else ("new" if pick == r["nn"] and r["is_new"] else "map")
            c[5].caption(("✓ your pick" if how == "map" and pick != x.sku else HOW.get(how, ""))
                         + (" · ⚠ hard to read" if x.unsure else ""))
            y = copy.copy(x)
            y.sku = pick if pick != NOT_OURS else ""
            c[6].caption(_vs_indent(y, own))
            picks.append(pick)
            inds.append(ind)
    if any(r["is_new"] for r in rows):
        st.caption(f"🆕 = the PO's own name: it is added to the SKU list of {h.customer} · {h.city} under its fruit "
                   "(spec copied from the SKU you map it to, else empty). Keep it, or pick one of our names of the "
                   "same fruit. Every choice is remembered for the next PO.")
    if any(not r["parent"] for r in rows if r["is_new"]):
        st.caption("🔴 The fruit of a 🆕 line was not found in its name: it can't be added to the SKU list; "
                   "pick one of our SKUs for it.")
    this_po: dict[str, float] = {}
    learned, plan = [], {"new": [], "rename": {}}
    stamp = config.now_iso()
    for r, pick, ind in zip(rows, picks, inds):
        x = r["x"]
        key = pick if pick and pick != NOT_OURS else x.name
        this_po[key] = this_po.get(key, 0.0) + x.qty
        target = ind if isinstance(ind, str) and ind != NEW_ITEM else ""
        if r["is_new"] and r["parent"] and r["nn"] not in [n["name"] for n in plan["new"]]:
            spec_from = target or (pick if pick and pick != NOT_OURS and pick != r["nn"] else "")
            plan["new"].append({"name": r["nn"], "parent": r["parent"], "from": spec_from})
        if target and target not in plan["rename"]:
            plan["rename"][target] = r["nn"]
        if not pick or pick == NOT_OURS:
            continue
        if _norm(pick) != _norm(x.name) and not (x.how == "map" and pick == x.sku):
            learned.append({"Customer": h.customer, "PO Item Code": x.code, "PO Item Name": x.name,
                            "Customer SKU Name": pick, "Updated_At": stamp})
    return this_po, learned, plan


NEW_PO_PAGE = "upload-po-new"


def new_window() -> bool:
    """14 Dec (user): the PO window with the PO names matched to the indent's items. Tried for a few hours on its own
    page "Upload PO new"; 14 Dec 10:20 PM (user) it is THE Upload PO window on every page (the old one is gone).
    Secret `po_new_everywhere = false` brings the old window back."""
    if st.session_state.get(PAGE) == NEW_PO_PAGE:
        return True
    return bool(config.get("po_new_everywhere", True))


WAY_FILE, WAY_HAND = "Upload File", "Type by hand"
NO_PO_LINE = -1            # "Not on this PO"
NEW_LINE = -1              # "New line item" (a PO line kept off every indent item)

PO_NAME_CSS = """<style>
[class*="st-key-ponmg"] div[data-baseweb="select"] > div,[class*="st-key-ponmg"] .react-aria-ComboBox > div[role="group"],
[class*="st-key-poxnm"] [data-testid="stTextInputRootElement"]{background:#FFF8DB !important;border:1.5px solid #E8B10A !important;border-radius:6px !important}
[class*="st-key-ponmg"] input,[class*="st-key-poxnm"] input{background:transparent !important}
.po-x{background:#FFF1E0;border-radius:6px;padding:.35rem .5rem;font-size:.9rem}
</style>"""


def _our(name: str) -> str:
    from core import master_add
    try:
        return master_add.new_sku_name(name) or name
    except Exception:  # noqa: BLE001
        return name


def _unit(name: str) -> str:
    from core import master_add
    try:
        return _norm(master_add.lot_of(master_add.new_sku_name(name) or name))
    except Exception:  # noqa: BLE001
        return ""


def match_lines(indent_lines: list, po_lines: list, cands: list[str], item_map: dict | None = None,
                parent_of=None, done: set | None = None, place_known: bool = False) -> list[dict]:
    """14 Dec (user): the PO lines laid against the indent's items; the indent's names are never changed.
    Each entry: name, names (every PO name clubbed in it), code, qty, how ('sure' = saved link / same name,
    'auto' = close name, 'guess' = same fruit, '' = no indent item), at (index of the indent line or None),
    cand (indent lines of the same fruit: where it is offered), known (one of our SKU names that is not on
    this indent, else '').
    - A PO line that is sure of its indent item sits on it; two such lines for one item are added up.
    - Any other line is offered only on the indent items of its fruit (Parent SKU, or the variety when the PO
      names only that). It starts on the closest free one when the lot agrees (pcs with pcs, kg with kg); a
      PO line can sit on one indent item only, so a line already used is not put on a second item.
    - `done` = indent lines already complete from the earlier POs: they get no guess (the line starts as a new
      line item and is still offered on them)."""
    lines = po_reader.match([copy.copy(x) for x in po_lines], cands, item_map or {},
                            prefer=[x.customer_sku_name for x in indent_lines])
    own: dict[str, int] = {}
    for i, x in enumerate(indent_lines):
        own.setdefault(_norm(x.customer_sku_name), i)
    parents = sorted({(x.parent_sku or "").strip() for x in indent_lines if (x.parent_sku or "").strip()})
    out: list[dict] = []
    sure_at: dict[int, dict] = {}
    for x in lines:
        i = own.get(_norm(x.sku)) if x.sku else None
        if x.how in ("map", "name") and i is not None:
            if i in sure_at:                                   # the same item twice on the PO: added up
                sure_at[i]["qty"] += float(x.qty or 0)
                sure_at[i]["names"].append(x.name)
                sure_at[i]["parts"].append(float(x.qty or 0))
                continue
            e = {"name": x.name, "names": [x.name], "parts": [float(x.qty or 0)], "code": x.code,
                 "qty": float(x.qty or 0), "how": "sure", "saved": x.how == "map", "at": i, "cand": [i], "known": ""}
            sure_at[i] = e
            out.append(e)
            continue
        # one of our names that is not on this indent: only a saved link or the very same name counts
        known = x.sku if x.sku and (x.how == "map" or (x.how == "name" and _norm(_our(x.name)) == _norm(x.sku))) else ""
        parent = (parent_of(known) if known and parent_of else "") or po_parent(x.name, parents)
        if parent:
            cand = [k for k, y in enumerate(indent_lines) if _norm(y.parent_sku) == _norm(parent)]
        else:                                                  # 'Fuji 1 Pc': only the variety is named
            words = set(re.findall(r"[a-z]+", _norm(x.name)))
            cand = [k for k, y in enumerate(indent_lines)
                    if {w for w in re.findall(r"[a-z]+", _norm(y.variety or "")) if len(w) > 2} & words]
        out.append({"name": x.name, "names": [x.name], "parts": [float(x.qty or 0)], "code": x.code,
                    "qty": float(x.qty or 0), "how": "", "saved": False, "at": None, "cand": cand,
                    "known": known, "_sku": i, "_how": x.how})
    taken = set(sure_at)
    skip = {"pc", "pcs", "piece", "pieces", "kg", "g", "gm", "box", "bulk", "pack", "pp", "imported"}
    for e in out:
        if e["how"] == "sure" or e["known"]:
            continue
        free = [k for k in e["cand"] if k not in taken]
        hinted = e.pop("_sku", None)
        how = e.pop("_how", "")
        unit = _unit(e["name"])
        fits = [k for k in free if k not in (done or ())
                and (not unit or not _norm(indent_lines[k].lot) or _norm(indent_lines[k].lot) == unit)]
        if hinted is not None and hinted in fits:              # the reader's own close / best-guess name
            e["at"], e["how"] = hinted, ("auto" if how == "close" else "guess")
        elif fits:
            words = set(re.findall(r"[a-z]+", _norm(e["name"]))) - skip

            def score(k, words=words, q=e["qty"]):
                y = indent_lines[k]
                return (len(words & set(re.findall(r"[a-z]+", _norm(y.customer_sku_name)))),
                        -abs(float(y.qty or 0) - q))
            e["at"], e["how"] = max(fits, key=score), "guess"
        if e["at"] is not None:
            taken.add(e["at"])
    for e in out:
        e.pop("_sku", None)
        e.pop("_how", None)
    if place_known:
        # 28 Dec (multi-PO file): a PO name linked to another of our SKUs (Amazon's "2PC - Fresh Daily Apple ...") goes on this indent's free
        # item of the same fruit and lot when there is one (to check, as a guess); otherwise it stays a new line
        taken = {e["at"] for e in out if e["at"] is not None}
        for e in out:
            if e["at"] is not None:
                continue
            unit = _unit(e["name"])
            free = [k for k in e["cand"] if k not in taken
                    and (not unit or not _norm(indent_lines[k].lot) or _norm(indent_lines[k].lot) == unit)]
            if free:
                words = set(re.findall(r"[a-z]+", _norm(e["name"])))
                e["at"] = max(free, key=lambda k: (len(words & set(re.findall(r"[a-z]+", _norm(indent_lines[k].customer_sku_name)))),
                                                   -abs(float(indent_lines[k].qty or 0) - e["qty"])))
                e["how"] = "guess"
                taken.add(e["at"])
    return out


def _match_state(pre: dict, read, lines: list[dict]) -> dict:
    sig = f"{read.po_number}|{len(lines)}|{round(sum(e['qty'] for e in lines), 2)}"
    ms = pre.get("match")
    if not ms or ms.get("sig") != sig:
        ms = pre["match"] = {"sig": sig, "at": {k: e["at"] for k, e in enumerate(lines)}, "rev": 0}
    return ms


def _pick_row(ms: dict, row: int, key: str) -> None:
    """A row's 'Name in the PO' was changed: the PO line moves to this indent item (and off any other)."""
    pick = st.session_state.get(key, NO_PO_LINE)
    for k, at in ms["at"].items():
        if at == row:
            ms["at"][k] = None
    if pick is not None and pick >= 0:
        ms["at"][pick] = row
    ms["rev"] += 1


def _pick_extra(ms: dict, k: int, key: str) -> None:
    """A PO line that is not in the indent was given an indent item (or made a new line item again)."""
    row = st.session_state.get(key, NEW_LINE)
    ms["at"][k] = None if row is None or row < 0 else row
    ms["rev"] += 1


def _match_table(cur, read, po_number: str, indent_id: str, pre: dict, so_far: dict,
                 place_known: bool = False, compact: bool = False) -> tuple[dict, list[dict], dict]:
    """14 Dec (user-approved previews): after Upload File the indent's items keep their names and each shows the
    PO name matched to it ('Name in the PO': a list of the PO's lines of that fruit, the closest first, and
    'Not on this PO') with the PO qty in its yellow box, editable. Yellow name = a guess to check. A PO line with
    no indent item (or set to 'Not on this PO' everywhere) is a new line item below: the PO's name in our style,
    indent 0. Names confirmed here are remembered (PO_Item_Map). Returns (PO qty per SKU, links, plan)."""
    from core import master_add
    h = cur.header
    try:
        m = load_masters()
    except Exception:  # noqa: BLE001
        m = None

    def parent_of(name: str) -> str:
        return (m.parent_of(h.city, h.customer, name) if m is not None else "") or ""
    done = {i for i, x in enumerate(cur.lines)
            if float(x.qty or 0) > 0 and so_far.get(x.customer_sku_name.strip().casefold(), 0) >= float(x.qty or 0)}
    lines = match_lines(cur.lines, read.lines, _candidates(cur), _item_map(h.customer), parent_of, done,
                        place_known=place_known)
    ms = _match_state(pre, read, lines)
    at = ms["at"]
    on_row = {row: k for k, row in at.items() if row is not None}
    to_check = sum(1 for k, row in at.items() if row is not None and lines[k]["how"] != "sure")
    extras = [k for k, row in at.items() if row is None]
    ok = not read.checks
    msg = (f"**Read from the file:** {len(read.lines)} line(s) · qty **{fmt_num(read.total_qty)}**"
           + (" · totals check ✓" if ok and read.total else "")
           + f" · {len(on_row) - to_check} matched by name"
           + (f", **{to_check} to check (yellow)**" if to_check else "")
           + (f", **{len(extras)} not in this indent**" if extras else ""))
    if compact:   # 28 Dec: another warehouse's page of a multi-PO file, mapped inside the overview
        st.caption(msg.replace("**", "") + " · check the yellow names, change any qty that is wrong")
    else:
        (st.success if ok else st.warning)(msg + ("" if ok else "\n\n" + "\n".join(f"- {c}" for c in read.checks)))
        _date_note(read, h)
        store = po_reader.store_hint(po_number, config.po_store_prefixes())
        if store and store.strip().casefold() != h.store.strip().casefold():
            st.error(f"PO number {po_number} looks like **{store}**, but this indent is for **{h.store}**.")
        st.markdown("**Quantities on this PO** · from the file: check the yellow names, change any qty that is wrong")
    st.markdown(PO_QTY_CSS + PO_NAME_CSS, unsafe_allow_html=True)
    opened = st.session_state.get(OPENED, 0)
    tag = f"{indent_id}_{opened}_{abs(hash(ms['sig'])) % 100000}"

    def label(k: int) -> str:
        if k < 0:
            return "Not on this PO"
        e = lines[k]
        more = f" ({len(e['parts'])} lines)" if len(e["parts"]) > 1 else ""
        return f"{e['name']}{more} · {fmt_num(e['qty'])}"
    w = [0.45, 3.4, 3.9, 0.8, 1.1, 1.1, 1.5]
    for c_, t in zip(st.columns(w), ("#", "Customer SKU Name", "Name in the PO", "Lot", "Indent qty", "Earlier POs",
                                     "PO qty")):
        c_.markdown(f"<div class='po-h'>{t}</div>", unsafe_allow_html=True)
    po_qty: dict[str, float | None] = {}
    for i, x in enumerate(cur.lines):
        c = st.columns(w, vertical_alignment="center")
        c[0].markdown(f"<div class='po-c'>{i + 1}</div>", unsafe_allow_html=True)
        c[1].markdown(f"<div class='po-c'>{escape(x.customer_sku_name)}"
                      + (f" <span class='po-h'>· {escape(x.variety)}</span>" if x.variety else "") + "</div>",
                      unsafe_allow_html=True)
        mine = on_row.get(i)
        opts = [k for k, e in enumerate(lines) if (i in e["cand"] and at[k] is None) or k == mine] + [NO_PO_LINE]
        sure = mine is not None and lines[mine]["how"] == "sure"
        key = f"ponm_{tag}_{ms['rev']}_{i}"
        with c[2].container(key=f"ponm{'s' if sure or len(opts) == 1 else 'g'}_{tag}_{i}"):
            st.selectbox("Name in the PO", opts, index=opts.index(mine) if mine is not None else len(opts) - 1,
                         format_func=label, key=key, label_visibility="collapsed", disabled=len(opts) == 1,
                         on_change=_pick_row, args=(ms, i, key))
        c[3].markdown(f"<div class='po-c'>{escape(str(x.lot))}</div>", unsafe_allow_html=True)
        c[4].markdown(f"<div class='po-r'>{fmt_num(x.qty)}</div>", unsafe_allow_html=True)
        c[5].markdown(f"<div class='po-r'>{fmt_num(so_far.get(x.customer_sku_name.strip().casefold(), 0))}</div>",
                      unsafe_allow_html=True)
        was = lines[mine]["qty"] if mine is not None else None
        with c[6].container(key=f"poqty_m_{tag}_{i}"):
            v = st.number_input("PO qty", min_value=0, step=1, value=None if was is None else int(round(was)),
                                key=f"poqm_{tag}_{i}_{'n' if mine is None else mine}",
                                label_visibility="collapsed", placeholder="type qty")
        if v is not None:
            name = x.customer_sku_name
            po_qty[name] = po_qty.get(name, 0.0) + float(v)
    this_po: dict[str, float] = dict(po_qty)
    free_rows = [i for i in range(len(cur.lines)) if i not in on_row]
    with st.expander(f"Items on the PO that are not in this indent · {len(extras)}", expanded=bool(extras)):
        if not extras:
            st.caption("None. A PO line set to **Not on this PO** on its indent item comes here as a new line item.")
        else:
            xw = [3, 3.2, 1.3, 2.6]
            for c_, t in zip(st.columns(xw), ("Name in the PO", "Saved as (new line item, indent 0)", "PO qty",
                                              "Or put it on an indent item")):
                c_.markdown(f"<div class='po-h'>{t}</div>", unsafe_allow_html=True)
        for k in extras:
            e = lines[k]
            c = st.columns(xw, vertical_alignment="center")
            c[0].markdown(f"<div class='po-x'>{escape(e['name'])}</div>", unsafe_allow_html=True)
            with c[1].container(key=f"poxnm_{tag}_{k}"):
                nm = st.text_input("Saved as", value=e["known"] or master_add.new_sku_name(e["name"]) or e["name"],
                                   key=f"poxn_{tag}_{k}", label_visibility="collapsed")
            with c[2].container(key=f"poqty_x_{tag}_{k}"):
                q = st.number_input("PO qty", min_value=0, step=1, value=int(round(e["qty"])),
                                    key=f"poxq_{tag}_{k}", label_visibility="collapsed")
            rows = [NEW_LINE] + free_rows
            xkey = f"poxr_{tag}_{ms['rev']}_{k}"
            c[3].selectbox("Indent item", rows, index=0, key=xkey, label_visibility="collapsed",
                           format_func=lambda r: "— new line item" if r < 0 else cur.lines[r].customer_sku_name,
                           on_change=_pick_extra, args=(ms, k, xkey))
            nm = " ".join(str(nm or "").split()) or e["name"]
            if q is not None:
                this_po[nm] = this_po.get(nm, 0.0) + float(q)
    learned, stamp = [], config.now_iso()
    for row, k in on_row.items():
        e, ours = lines[k], cur.lines[row].customer_sku_name
        if e["saved"]:
            continue
        for n in dict.fromkeys(e["names"]):
            if _norm(n) != _norm(ours):
                learned.append({"Customer": h.customer, "PO Item Code": e["code"] if n == e["name"] else "",
                                "PO Item Name": n, "Customer SKU Name": ours, "Updated_At": stamp})
    return this_po, learned, {"new": [], "rename": {}}


def _spec_of(backend, city: str, customer: str, name: str) -> dict:
    """The New-tab spec (variety, repacking, size, origin) of one of our SKUs, to copy to its new name."""
    from core import importer
    from core.sheets import norm_header
    try:
        values = backend.read_values(importer.PROD_BASE) or []
    except Exception:  # noqa: BLE001
        return {}
    if not values:
        return {}
    head = [norm_header(h) for h in values[0]]
    want = {"variety": "variety", "specrepacking": "Spec-Repacking", "specsize": "Spec-Size",
            "specorigin": "Spec-Origin"}

    def col(row, k):
        return str(row[head.index(k)]).strip() if k in head and head.index(k) < len(row) else ""
    for row in values[1:]:
        if (_norm(col(row, "customerskuname")) == _norm(name) and _norm(col(row, "customer")) == _norm(customer)
                and _norm(col(row, "city")) in ("", _norm(city))):
            return {v: col(row, k) for k, v in want.items() if col(row, k)}
    return {}


def _apply_plan(backend, cur, plan: dict, user: User):
    """4 Dec: new PO names -> SKU list of this city + customer (spec copied from the item it replaces, else
    empty) and indent items renamed to the PO's name (qty kept; a new version). Returns (fresh cur, note)."""
    from core import master_add, masters
    from core.models import IndentLine
    if not plan or not (plan.get("new") or plan.get("rename")):
        return cur, ""
    h, note = cur.header, ""
    lines_by = {x.customer_sku_name: x for x in cur.lines}
    try:
        m = masters.load_masters()
        parents = sorted({str(p) for p in m.sku["Parent SKU"] if str(p).strip()})
    except Exception:  # noqa: BLE001
        m, parents = None, []
    plain, specd = [], []
    for n in plan.get("new", []):
        src = lines_by.get(n["from"])
        parent = (n.get("parent") or (src.parent_sku if src else "")
                  or (master_add.guess_parent(n["name"], parents) if parents else ""))
        if not parent or (m is not None and m.parent_of(h.city, h.customer, n["name"])):
            continue
        variety = src.variety if src else (m.default_variety(h.city, h.customer, n["from"])
                                           if m is not None and n["from"] and hasattr(m, "default_variety") else "")
        item = {"Parent SKU": parent, "Customer SKU Name": n["name"], "Variety": variety or "",
                "Lot": master_add.lot_of(n["name"])}
        spec = _spec_of(backend, h.city, h.customer, n["from"]) if n["from"] else {}
        (specd if spec else plain).append({**item, "Spec": spec} if spec else item)
    try:
        if plain:
            master_add.add_items(backend, h.city, h.customer, plain, user.email)
        if specd:
            master_add.add_items(backend, h.city, h.customer, specd, user.email, highlight=False)
        if plain or specd:
            masters.clear_cache()
            note += f" {len(plain) + len(specd)} new name(s) added to the SKU list."
    except Exception:  # noqa: BLE001 - never block the PO
        pass
    ren = {k: v for k, v in (plan.get("rename") or {}).items() if k in lines_by}
    if ren:
        new_lines = []
        for x in cur.lines:
            if x.customer_sku_name in ren:
                nn = ren[x.customer_sku_name]
                new_lines.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=x.customer_sku_name,
                                            variety=x.variety, lot=x.lot, qty=0, price=x.price, remarks=x.remarks))
                new_lines.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=nn, variety=x.variety,
                                            lot=master_add.lot_of(nn) or x.lot, qty=x.qty, price=x.price,
                                            remarks=x.remarks))
            else:
                new_lines.append(x)
        try:
            indents.submit_update(cur.indent_id, cur.version, h, new_lines, user.email, po_fix=True)
            cur = indents.snapshot(indents.read_lines(fresh=True), cur.indent_id) or cur
            _strip(cur)
            note += " Renamed on the indent: " + "; ".join(f"{a} → {b}" for a, b in ren.items()) + "."
        except Exception as e:  # noqa: BLE001 - the PO is still saved; the item shows as 'not on indent'
            note += f" The indent item(s) could not be renamed ({e})."
    return cur, note


def _vs_indent(x, own: dict) -> str:
    line = own.get(_norm(x.sku))
    if line is None:
        return "not on indent" if x.sku else ""
    ind = float(line.qty or 0)
    return f"{fmt_num(x.qty)} ≤ {fmt_num(ind)} ✓" if x.qty <= ind + 1e-9 else f"⚠ {fmt_num(x.qty)} > {fmt_num(ind)}"


def _earlier_pos(cur, indent_id: str, this_po: dict, first: bool = False) -> None:
    """24 Nov: POs already uploaded for this indent (Swiggy: several) and, per item, what is still pending
    after them and this PO. 10 Dec (user): with `first` the same colour view shows on the first PO too,
    as soon as a qty is typed or read (indent vs this PO, new lines in orange)."""
    earlier = indents.po_list(indents.read_po_freeze(), indent_id)
    if not earlier and not (first and this_po):
        return
    rows = indents.po_progress(cur.lines, earlier, this_po)
    heads = [f"PO {p['number'] or i + 1}" for i, p in enumerate(earlier)]
    tab = []
    for r in rows:
        pend = r["pending"]
        state = ("Not on indent" if r["indent"] is None else "Done" if abs(pend) < 1e-9
                 else f"Pending {fmt_num(pend)}" if pend > 0 else f"Extra {fmt_num(-pend)}")
        tab.append({"Customer SKU name": r["name"],
                    "Indent": "" if r["indent"] is None else fmt_num(r["indent"]),
                    **{h: "" if q is None else fmt_num(q) for h, q in zip(heads, r["pos"])},
                    "This PO": "" if r["this"] is None else fmt_num(r["this"]),
                    "Pending": "" if r["indent"] is None else fmt_num(max(pend, 0)), "Status": state})
    df = pd.DataFrame(tab)
    pending = sum(1 for t in tab if t["Status"].startswith("Pending"))
    colour = {"Done": "#d8f0d8", "Not on indent": "#FFD3A1"}

    def paint(r):
        c = colour.get(r["Status"]) or ("#F8C9C9" if r["Status"].startswith("Pending") else "#FFE89A")
        return [f"background-color: {c}; color: #1a1a1a"] * len(r)
    title = (f"Earlier POs · {len(earlier)} uploaded · {pending} item(s) still pending" if earlier else
             f"Indent vs this PO · {pending} item(s) still pending")
    with st.expander(title, expanded=True):
        if earlier:
            st.caption(" · ".join(f"**{h}** {p['at'][:16]} by {who.name_of(p['by'])}"
                                  for h, p in zip(heads, earlier)))
        st.dataframe(common.numbered(df).style.apply(paint, axis=1), hide_index=True, width="stretch")


def _qty_boxes(cur, pre: dict, indent_id: str, so_far: dict, saved: dict) -> dict:
    """7 Dec (user, Mumbai): the PO qty of every item is its own yellow box, so people see where to type."""
    st.markdown(PO_QTY_CSS, unsafe_allow_html=True)
    w = [0.5, 5, 1, 1.3, 1.3, 1.7]
    h = st.columns(w)
    for c_, t in zip(h, ("#", "Customer SKU Name", "Lot", "Indent qty", "Earlier POs", "PO qty")):
        c_.markdown(f"<div class='po-h'>{t}</div>", unsafe_allow_html=True)
    out = {}
    for i, x in enumerate(cur.lines):
        c = st.columns(w, vertical_alignment="center")
        c[0].markdown(f"<div class='po-c'>{i + 1}</div>", unsafe_allow_html=True)
        c[1].markdown(f"<div class='po-c'>{escape(x.customer_sku_name)}</div>", unsafe_allow_html=True)
        c[2].markdown(f"<div class='po-c'>{escape(str(x.lot))}</div>", unsafe_allow_html=True)
        c[3].markdown(f"<div class='po-r'>{fmt_num(x.qty)}</div>", unsafe_allow_html=True)
        c[4].markdown(f"<div class='po-r'>{fmt_num(so_far.get(x.customer_sku_name.strip().casefold(), 0))}</div>",
                      unsafe_allow_html=True)
        was = saved.get(x.customer_sku_name)
        with c[5].container(key=f"poqty_{indent_id}_{i}"):
            v = st.number_input("PO qty", min_value=0, step=1, value=None if was is None else int(round(was)),
                                key=f"poq_{indent_id}_{pre.get('rev', 0)}_{i}", label_visibility="collapsed",
                                placeholder="type qty")
        out[x.customer_sku_name] = None if v is None else float(v)
    return out


def _manual_table(cur, pre: dict, indent_id: str, multi: bool, so_far: dict, boxes: bool = False) -> dict:
    st.markdown("**Quantities on this PO** · as on the customer's PO; leave blank if an item is not on it")
    if "init" not in pre:
        pre["init"] = dict(pre.get("po_qty", {}))
        st.session_state["po_ed_rev"] = pre["rev"] = st.session_state.get("po_ed_rev", 0) + 1
    saved = pre["init"]
    if boxes:
        po_qty = _qty_boxes(cur, pre, indent_id, so_far, saved)
        pre["po_qty"] = po_qty
        return _with_extras(po_qty, indent_id, pre)
    base = pd.DataFrame([{"#": i + 1, "Customer SKU Name": x.customer_sku_name, "Lot": x.lot,
                          "Indent qty": int(x.qty) if float(x.qty).is_integer() else x.qty,
                          **({"Earlier POs": fmt_num(so_far.get(x.customer_sku_name.strip().casefold(), 0))}
                             if multi else {}),
                          "PO qty": saved.get(x.customer_sku_name)} for i, x in enumerate(cur.lines)])
    base["PO qty"] = pd.to_numeric(base["PO qty"], errors="coerce")
    ed = st.data_editor(base, key=f"po_ed_{indent_id}_{pre.get('rev', 0)}", hide_index=True, width="stretch",
                        disabled=[c_ for c_ in base.columns if c_ != "PO qty"],
                        column_config={"#": st.column_config.NumberColumn("#", width=40, format="%d"),
                                       "PO qty": st.column_config.NumberColumn(min_value=0, step=1,
                                                                               format="%d")})
    po_qty = {r["Customer SKU Name"]: (None if pd.isna(r["PO qty"]) else float(r["PO qty"]))
              for r in ed.to_dict("records")}
    pre["po_qty"] = po_qty
    return _with_extras(po_qty, indent_id, pre)


def _with_extras(po_qty: dict, indent_id: str, pre: dict) -> dict:
    with st.expander("Items on the PO that are not in this indent"):
        ex = st.data_editor(pd.DataFrame({"Item on PO": pd.Series(dtype=str), "PO qty": pd.Series(dtype=float)}),
                            key=f"po_extra_{indent_id}_{pre.get('rev', 0)}", num_rows="dynamic",
                            hide_index=True, width="stretch",
                            column_config={"PO qty": st.column_config.NumberColumn(min_value=0, step=1,
                                                                                   format="%d")})
    this_po = {k: v for k, v in po_qty.items() if v is not None}
    this_po.update({str(r["Item on PO"]).strip(): float(r["PO qty"]) for r in ex.to_dict("records")
                    if str(r.get("Item on PO") or "").strip() and not pd.isna(r.get("PO qty"))})
    return this_po


@st.dialog("End of POs?", dismissible=False, width="large")
def _end_dialog(indent_id: str, user: User) -> None:
    cur = indents.snapshot(indents.read_lines(fresh=True), indent_id)
    if cur is None or cur.status not in WAITING_FOR_PO:
        _close()
        st.rerun()
    _strip(cur)
    info = indents.po_info(indents.read_po_freeze(), indent_id)
    rows = indents.po_vs_indent(cur.lines, info, customer=cur.header.customer)
    bad = [r for r in rows if not r["ok"]]
    st.write(f"**{info['pos']} PO(s)** received" + (f": {', '.join(info['numbers'])}" if info["numbers"] else "")
             + ". After this, no more POs can be added and the indent is frozen.")
    if bad:
        st.warning(f"**{len(bad)} item(s) differ** between the indent and all POs together:")
        _diff_table(bad)
    else:
        st.success("All POs together match the indent.")
    b = st.columns(2)
    if b[0].button("Yes, end of POs", icon=":material/done_all:", type="primary", width="stretch"):
        try:
            with st.spinner("Freezing…"):
                indents.end_pos(indent_id, cur.version, user.email)
        except SheetError as e:
            st.error(f"Not done. {e}")
            return
        alerts.after_end_of_pos(cur, info)
        _close()
        common.flash("success", f"{indent_id}: end of POs, indent frozen."
                     + (f" {len(bad)} item(s) differ; see the hourly tracker." if bad else ""))
        st.rerun()
    if b[1].button("Cancel", width="stretch"):
        _close()
        st.rerun()


@st.dialog("Lock indent?", dismissible=False)
def _lock_dialog(indent_id: str, user: User) -> None:
    cur = indents.snapshot(indents.read_lines(fresh=True), indent_id)
    if cur is None:
        _close()
        st.rerun()
    _strip(cur)
    st.write("Processing has started: the indent can no longer be edited. The PO can still be uploaded "
             "later" + (", and the SO / PO e-mail still goes out then." if mailer.po_mail_on() else "."))
    b = st.columns(2)
    if b[0].button("Yes, lock", icon=":material/lock:", type="primary", width="stretch"):
        try:
            with st.spinner("Locking…"):
                indents.lock(indent_id, cur.version, user.email)
        except SheetError as e:
            st.error(f"Not locked. {e}")
            return
        if state.get()["mode"] == "edit" and state.get()["indent_id"] == indent_id:
            state.start_new()
        _close()
        common.flash("success", f"{indent_id} locked. Upload its PO when it comes.")
        st.rerun()
    if b[1].button("Cancel", width="stretch"):
        _close()
        st.rerun()


@st.dialog("Delete indent?", dismissible=False)
def _delete_dialog(indent_id: str, user: User) -> None:
    df = indents.read_lines(fresh=True)
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        _close()
        st.rerun()
    _strip(cur)
    st.write("The indent is marked **Deleted (Cancelled)**: it leaves production, batching and the "
             "e-mails, and the store / delivery date becomes free for a new indent. All versions stay "
             "in the Google Sheet.")
    if cur.status == "Frozen":
        st.warning("This indent already has a PO. The PO record stays in PO_Freeze; no e-mail is sent.")
    b = st.columns(2)
    if b[0].button("Yes, delete", icon=":material/delete:", type="primary", width="stretch"):
        try:
            with st.spinner("Deleting…"):
                indents.cancel(indent_id, cur.version, user.email, owner=user.can_delete_indent)
        except SheetError as e:
            st.error(f"Not deleted. {e}")
            return
        if state.get()["mode"] == "edit" and state.get()["indent_id"] == indent_id:
            state.start_new()
        _close()
        common.flash("success", f"{indent_id} deleted.")
        st.rerun()
    if b[1].button("Cancel", width="stretch"):
        _close()
        st.rerun()


def show_dialog(user: User) -> None:
    """Call once per page run, after the page content."""
    action = st.session_state.get(KEY)
    if not action:
        return
    kind, indent_id = action
    {"po": _po_dialog, "end": _end_dialog, "lock": _lock_dialog}.get(kind, _delete_dialog)(indent_id, user)
