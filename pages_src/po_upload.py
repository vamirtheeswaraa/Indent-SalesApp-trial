"""Upload PO: every indent the user can see, waiting for a PO first.

Uploading the customer's PO (PDF) freezes the indent and e-mails the PDF
(see indent_actions._po_dialog). A PO can be added after the edit cutoff.
"""
from __future__ import annotations

from datetime import date, datetime
from html import escape
from types import SimpleNamespace

import pandas as pd
import streamlit as st

from core import config, indents, mailer
from core import who as who_
from core.auth import User
from core.schema import PO_END, STATUS_FROZEN, STATUS_LOCKED, STATUS_SUBMITTED, WAITING_FOR_PO
from core.sheets import SheetError
from pages_src import common, indent_actions

SHOW = ["Waiting for PO", "PO done", "All"]


def _fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    diff = (d - config.now_ist().date()).days
    return f"{d:%a %d %b}" if abs(diff) < 300 else f"{d:%a %d %b %Y}"     # 6 Dec: the date, no Today / Tomorrow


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


def _when(at) -> str:
    """'2026-12-02T10:41:00+05:30' -> '02 Dec, 10:41 AM'."""
    try:
        return datetime.fromisoformat(str(at).strip()).strftime("%d %b, %I:%M %p")
    except ValueError:
        return str(at or "")[:16].replace("T", " ")


def _kind(name: str) -> str:
    """What was uploaded, from the file name: PDF / Excel / CSV / Screenshot; no file = a Freeze."""
    name = str(name or "").strip()
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return {"pdf": "PDF", "xlsx": "Excel", "xls": "Excel", "csv": "CSV", "png": "Screenshot",
            "jpg": "Screenshot", "jpeg": "Screenshot", "webp": "Screenshot"}.get(ext, "File" if name else "Freeze, no file")


def _num(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")


def _po_view(r, lines: pd.DataFrame, user=None, edit: bool = False) -> None:
    """2 Dec: the indent's POs as in the PO window: each PO's number, time, who and file, then one row per
    item with the indent qty, the qty on each PO, what is still pending and a coloured status."""
    try:
        pof = indents.read_po_freeze()
    except SheetError:
        st.caption("POs could not be loaded.")
        return
    recs = pof[pof["indent_id"].astype(str) == str(r.indent_id)].to_dict("records") \
        if not pof.empty and "indent_id" in pof.columns else []
    pos = [p for p in recs if str(p.get("kind", "") or "").strip().lower() != PO_END]
    if not pos:
        st.caption("No PO saved for this indent yet.")
        return
    multi = indents.is_multi_po(str(r.customer), str(r.indent_id))
    used = pos if multi else pos[-1:]                 # one-PO customers: only the latest PO counts (Replace PO)
    changing = user is not None and _po_edit(r, pos, lines, user, on=edit)
    for i, p in enumerate([] if changing else pos, 1):
        num = str(p.get("po_number", "") or "").strip()
        name = str(p.get("po_file_name", "") or "").strip()
        link = str(p.get("po_file_link", "") or "").strip()
        by_ = who_.name_of(p.get("confirmed_by", "")) or "—"
        file_ = f" · [open file]({link})" if link.startswith("http") else (f" · {name}" if name else "")
        st.caption(f"**PO {num or i}** {_when(p.get('confirmed_at'))} by {by_} · {_kind(name)}{file_}"
                   + ("" if p in used else " · replaced by a later PO"))
    for p in recs:
        if str(p.get("kind", "") or "").strip().lower() == PO_END:
            st.caption(f"🔒 End of POs {_when(p.get('confirmed_at'))} by "
                       f"{who_.name_of(p.get('confirmed_by', '')) or '—'}")
    earlier = [{"number": str(p.get("po_number", "") or "").strip(), "qty": indents._qty_json(p.get("po_qty_json"))}
               for p in used]
    mine = lines[lines["indent_id"] == r.indent_id] if not lines.empty else lines
    items = [SimpleNamespace(customer_sku_name=str(x.customer_sku_name), qty=q) for x in mine.itertuples()
             for q in [float(pd.to_numeric(x.qty, errors="coerce") or 0)] if q > 0]
    rows = indents.po_progress(items, earlier, None)
    heads, seen = [], set()
    for i, p in enumerate(earlier, 1):
        h = f"PO {p['number'] or i}"
        h = h if h not in seen else f"{h} ({i})"
        seen.add(h)
        heads.append(h)
    tab = []
    for x in rows:
        pend = x["pending"]
        state = ("Not on indent" if x["indent"] is None else "Done" if abs(pend) < 1e-9
                 else f"Pending {_num(pend)}" if pend > 0 else f"Extra {_num(-pend)}")
        tab.append({"Customer SKU name": x["name"], "Indent": "" if x["indent"] is None else _num(x["indent"]),
                    **{h: "" if q is None else _num(q) for h, q in zip(heads, x["pos"])},
                    "Pending": "" if x["indent"] is None else _num(max(pend, 0)), "Status": state})
    colour = {"Done": "#d8f0d8", "Not on indent": "#FFD3A1"}

    def paint(row):
        c = colour.get(row["Status"]) or ("#F8C9C9" if row["Status"].startswith("Pending") else "#FFE89A")
        return [f"background-color: {c}; color: #1a1a1a"] * len(row)
    if tab:
        st.dataframe(common.numbered(pd.DataFrame(tab)).style.apply(paint, axis=1), hide_index=True, width="stretch")
        ind = sum(x.qty for x in items)
        got = sum(sum(p["qty"].values()) for p in earlier)
        st.caption(f"Indent total **{_num(ind)}** · POs **{_num(got)}** · "
                   + ("same as the indent" if abs(got - ind) < 1e-9 else
                      f"{'+' if got > ind else '−'}{_num(abs(got - ind))} vs indent"))


PE_CSS = """<style>
[class*="st-key-poe_card_"]{border-radius:10px;padding:10px 14px !important;gap:.45rem !important}
[class*="st-key-poe_card_on_"]{border:2px solid #1F6B4A !important;background:#F6FBF3}
[class*="st-key-poe_card_rm_"]{border:2px solid #C0392B !important;background:#FFF6F5}
.poe-h{font-size:1.02rem;line-height:1.35}.poe-h b{font-size:1.1rem}.poe-m{color:#5F6B65;font-size:.85rem;line-height:1.45;padding-bottom:1.1rem}
.poe-t{background:#EAF3DE;border-radius:99px;padding:1px 9px;font-size:.78rem;margin-left:6px;white-space:nowrap}
[class*="st-key-poe_yes_"] button:not(:disabled){background:#C0392B !important;border-color:#C0392B !important;color:#fff !important}
@media(max-width:640px){[class*="st-key-poe_btn_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:8px !important}
[class*="st-key-poe_btn_"] [data-testid="stColumn"]{min-width:0 !important;flex:1 1 0 !important;width:auto !important}
[class*="st-key-poe_btn_"] button{padding:0 4px !important}[class*="st-key-poe_btn_"] button :is([data-testid="stIconMaterial"],span:has(>[data-testid="stIconMaterial"])){display:none}}
.poe-up{background:#E8EEF7}.poe-ty{background:#FFF1C9}.poe-q{padding:.35rem 0 .9rem;line-height:1.3}.poe-q small{color:#5F6B65}
[class*="st-key-poe_q_"] [data-baseweb="input"],[class*="st-key-poe_q_"] input{background:#FFF9E0 !important}[class*="st-key-poe_q_"] button{display:none}
@media(max-width:640px){[class*="st-key-poe_row_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:10px !important}
[class*="st-key-poe_row_"] [data-testid="stColumn"]{min-width:0 !important}[class*="st-key-poe_row_"] [data-testid="stColumn"]:last-child{flex:0 0 96px !important;width:96px !important}}
</style>"""


def _typed(p: dict) -> bool:
    """A PO typed (or frozen) in the app, without a file."""
    return str(p.get("po_file_name", "") or "").strip().lower().startswith("no po file") or not str(p.get("po_file_name", "") or "").strip()


def _po_key(s) -> str:
    return "".join(ch for ch in str(s or "").casefold() if ch.isalnum())


def _po_edit(r, pos: list, lines: pd.DataFrame, user, on: bool = False) -> bool:
    """30 Dec (user): one box per PO and a box to find a PO by its number. An uploaded PO has only Remove (a changed PO comes with a
    new number); a PO typed by hand has Edit and Remove. Before, the
    window always worked on the latest PO (a dropdown), and the "PO number" box only renamed it: on IN-963 the wrong PO was removed.
    Returns True while the boxes are shown."""
    if not st.toggle("Change or remove a PO", value=on, key=f"poe_on_{r.indent_id}"):
        return False
    st.markdown(PE_CSS, unsafe_allow_html=True)
    fix = indents.po_window(r.indent_id) and getattr(user, "can_fix_po", False)      # may remove
    nums = [str(p.get("po_number", "") or "").strip() or str(i) for i, p in enumerate(pos, 1)]
    shown, state = list(range(len(pos))), f"poe_do_{r.indent_id}"
    if len(pos) > 1:
        find = st.text_input("Find the PO number", key=f"poe_find_{r.indent_id}", icon=":material/search:",
                             placeholder=f"Type or paste it, or only its last digits, e.g. {nums[0][-4:]}")
        q = _po_key(find)
        if q:
            shown = [i for i in shown if q in _po_key(nums[i])]
            if not shown:
                st.warning(f"No PO **{escape(find.strip())}** on this indent. It has: {', '.join(nums)}.")
                shown = list(range(len(pos)))

    def go(what: str, i: int) -> None:
        st.session_state[state] = (what, str(pos[i].get("confirmed_at", ""))) if what else None
    doing = st.session_state.get(state) or ("", "")
    multi = indents.is_multi_po(str(r.customer), str(r.indent_id))
    for i in shown:
        p, at = pos[i], str(pos[i].get("confirmed_at", ""))
        what = doing[0] if doing[1] == at else ""
        qty = indents._qty_json(p.get("po_qty_json"))
        with st.container(border=True, key=f"poe_card_{ {'edit': 'on_', 'remove': 'rm_'}.get(what, '')}{r.indent_id}_{i}"):
            typed = _typed(p)
            tag = f"{len(qty)} item{'' if len(qty) == 1 else 's'} · qty {_num(sum(qty.values()))}"
            few = ", ".join(f"{n} ({_num(v)})" for n, v in list(qty.items())[:3]) + (f" + {len(qty) - 3} more" if len(qty) > 3 else "")
            st.markdown(f"<div class='poe-h'>PO <b>{escape(str(p.get('po_number', '') or '').strip()) or 'without a number'}</b><span class='poe-t'>{tag}</span>"
                        f"<span class='poe-t {'poe-ty' if typed else 'poe-up'}'>{'Typed by hand' if typed else 'Uploaded file'}</span></div>"
                        f"<div class='poe-m'>{escape(_when(at))} by {escape(who_.name_of(p.get('confirmed_by', '')) or '—')}"
                        + ("" if multi or i == len(pos) - 1 else " · replaced by a later PO") + f"<br>{escape(few)}</div>", unsafe_allow_html=True)
            if not what:
                acts = ([("e", "Edit", "edit", "edit")] if typed else []) + ([("r", "Remove", "delete", "remove")] if fix else [])
                if acts:
                    b = st.container(key=f"poe_btn_{r.indent_id}_{i}").columns(2)
                    for c, (k, name, icon, do) in zip(b, acts):
                        c.button(name, icon=f":material/{icon}:", key=f"poe_{k}_{r.indent_id}_{i}", width="stretch", on_click=go, args=(do, i))
                else:
                    st.caption("This PO can't be changed any more." if getattr(user, "can_fix_po", False) else "Only Sales and Owners can remove a PO.")
            elif what == "remove":
                _po_remove(r, pos, nums, i, qty, user, go)
            else:
                _po_change(r, pos, nums, i, qty, lines, user, go)
    return True


def _po_remove(r, pos: list, nums: list[str], i: int, qty: dict, user, go) -> None:
    rest = [n for k, n in enumerate(nums) if k != i]
    st.markdown(f"**Remove {'PO ' + escape(nums[i]) if str(pos[i].get('po_number', '') or '').strip() else 'this PO'}?** It no longer counts. "
                + (f"{'This stays' if len(rest) == 1 else 'These stay'}: **{', '.join(rest)}**." if rest else
                   "It is the only PO, so the indent waits for its PO again."))
    if len(qty) > 3:
        st.caption("All its items: " + ", ".join(f"{n} ({_num(v)})" for n, v in qty.items()))
    why = st.text_input("Reason", placeholder="e.g. wrong PO", key=f"poe_rwhy_{r.indent_id}_{i}")
    b = st.columns(2)
    b[0].button("Cancel", key=f"poe_rno_{r.indent_id}_{i}", width="stretch", on_click=go, args=("", i))
    if b[1].button(f"Yes, remove {nums[i] if str(pos[i].get('po_number', '') or '').strip() else 'this PO'}", icon=":material/delete:", type="primary", key=f"poe_yes_{r.indent_id}_{i}", width="stretch"):
        if not why.strip():
            st.error("Type the reason first.")
            return
        try:
            reopened = indents.remove_po(r.indent_id, str(pos[i].get("confirmed_at", "")), user.email, why)
        except SheetError as e:
            st.error(str(e))
            return
        go("", i)
        common.flash("success", f"{r.indent_id}: PO {nums[i]} removed."
                     + (" No PO is left: the indent is waiting for its PO again." if reopened else f" Still there: {', '.join(rest)}."))
        st.rerun()


def _po_change(r, pos: list, nums: list[str], i: int, old: dict, lines: pd.DataFrame, user, go) -> None:
    """Edit a PO typed by hand: its qty per item (the indent's items too) and its number."""
    mine, at = lines[lines["indent_id"] == r.indent_id] if not lines.empty else lines, str(pos[i].get("confirmed_at", ""))
    ind = {str(x.customer_sku_name): float(pd.to_numeric(x.qty, errors="coerce") or 0) for x in mine.itertuples()
           if float(pd.to_numeric(x.qty, errors="coerce") or 0) > 0}
    st.caption("Type the right PO qty. Leave it empty if the item is not on this PO.")
    new = {}
    for k, n in enumerate(list(old) + [n for n in ind if n not in old]):              # this PO's own items first
        was = f"was {_num(old[n])}" if n in old else "not on this PO"
        with st.container(key=f"poe_row_{r.indent_id}_{i}_{k}"):
            c = st.columns([3, 1], vertical_alignment="center")
            c[0].markdown(f"<div class='poe-q'>{escape(n)}<br><small>Indent {_num(ind[n]) if n in ind else '—'} · {was}</small></div>", unsafe_allow_html=True)
            key = f"poe_q_{r.indent_id}_{i}_{k}"
            if key not in st.session_state:       # not as value=: then an emptied box would jump back to the old qty
                st.session_state[key] = float(old[n]) if n in old else None
            q = c[1].number_input(n, min_value=0.0, step=1.0, format="%g", value=None, placeholder="–", key=key, label_visibility="collapsed")
        if q is not None:
            new[n] = q
    was_no = str(pos[i].get("po_number", "") or "").strip()
    c = st.columns(2)
    num = c[0].text_input("PO number", value=was_no, key=f"poe_no_{r.indent_id}_{i}").strip()
    why = c[1].text_input("Reason", placeholder="e.g. qty typed wrong", key=f"poe_why_{r.indent_id}_{i}")
    b = st.columns(2)
    b[0].button("Cancel", key=f"poe_eno_{r.indent_id}_{i}", width="stretch", on_click=go, args=("", i))
    if not b[1].button("Save changes", icon=":material/save:", type="primary", key=f"poe_save_{r.indent_id}_{i}", width="stretch"):
        return
    if not new:
        st.error("Every quantity is empty. To take this PO out, use Remove.")
        return
    try:
        dup = num and _po_key(num) != _po_key(was_no) and indents.po_duplicate(indents.read_po_freeze(), r.indent_id, num, "", skip_at=at)
        if dup:
            st.error(dup)
            return
        n_ch = indents.edit_po(r.indent_id, at, new, num, user.email, why)
    except SheetError as e:
        st.error(str(e))
        return
    if not n_ch:
        st.info("Nothing changed.")
        return
    go("", i)
    common.flash("success", f"{r.indent_id}: {'PO ' + num if num else 'the PO'} changed · {n_ch} change(s) saved.")
    st.rerun()


@st.dialog("POs on this indent", width="large")
def _po_dialog_view(r, lines: pd.DataFrame, user=None, edit: bool = False) -> None:
    st.markdown(f"**{r.customer} · {r.store}** · {r.indent_id} · delivery {_fmt_day(r.delivery_date)}")
    _po_view(r, lines, user, edit)


def _to_city(r) -> str:
    """6 Dec (user): ' → PTP Ahmedabad' when the indent goes to a customer in another city."""
    cc = " ".join(str(getattr(r, "customer_city", "") or "").split())
    if not cc or cc.lower() == "nan" or cc.casefold() == " ".join(str(r.city).split()).casefold():
        return ""
    return f" <b>→ {escape(cc)}</b>"


def _card(r, lines: pd.DataFrame, po: dict, today: str, user=None) -> None:
    waiting = r.status in WAITING_FOR_PO
    late = waiting and str(r.delivery_date) < today
    with st.container(border=True, key=f"mtcard_po_{r.indent_id}"):
        st.markdown(
            f"<div class='mt-card-head'><b>{escape(r.customer)}</b> · {escape(r.store)} "
            f"{common.badge(r.status)}</div>"
            f"<div class='mt-muted'>{'🔴 ' if late else ''}Delivery <b>{escape(_fmt_day(r.delivery_date))}</b>"
            f" · {escape(str(r.city))}{_to_city(r)}</div>"
            f"<div class='mt-muted'><span class='mt-id'>{escape(r.indent_id)}</span> · "
            f"<b>₹ {r.total_amount:,.0f}</b></div>" + who_.CSS + who_.html(who_.current_all().get(r.indent_id)),
            unsafe_allow_html=True)
        if not waiting:
            p = po.get(r.indent_id, {})
            name = str(p.get("po_file_name", "") or "PO")
            link = str(p.get("po_file_link", "") or "")
            by = escape(who_.name_of(p.get("confirmed_by", "")))
            shown = escape(name)
            label = f"<a href='{escape(link)}' target='_blank'>{shown}</a>" if link.startswith("http") else shown
            n_po = int(p.get("_pos", 1) or 1)
            what = f"PO {label}" if n_po == 1 else f"{n_po} POs · last"
            st.markdown(f"<div class='mt-muted'>✅ {what} · {escape(_when(p.get('confirmed_at', '')))}"
                        f"{' · ' + by if by else ''}</div>", unsafe_allow_html=True)
        if waiting and r.indent_id in po:
            n = po[r.indent_id]["_pos"]
            st.markdown(f"<div class='mt-muted'>📄 {n} PO{'s' if n != 1 else ''} received so far · "
                        + ("use Add and freeze on the last one" if indents.po_window(r.indent_id) else
                           "press End of POs when the last one is in") + "</div>", unsafe_allow_html=True)
        n_po = int(po.get(r.indent_id, {}).get("_pos", 0) or 0)
        more = (r.status == "Frozen" and indents.is_multi_po(r.customer, r.indent_id) and r.indent_id in po
                and not po[r.indent_id].get("_ended"))          # 30 Nov: one more PO on a frozen multi-PO indent
        view = n_po > 0                                          # 2 Dec: View PO on every card that has a PO
        c = st.columns(2 + int(view) + int(view and (waiting or more)))   # 2 Dec: Edit PO on the card too
        with c[0].popover(f"{r.lines} item{'s' if r.lines != 1 else ''}", icon=":material/list:", width="stretch"):
            st.markdown(f"**{r.indent_id}** · {r.customer} · {r.store} · delivery {r.delivery_date}")
            _items_table(lines, r.indent_id)
        if view and c[1].button("View PO" if n_po == 1 else f"View POs · {n_po}", icon=":material/description:",
                                key=f"po_view_{r.indent_id}", width="stretch"):
            _po_dialog_view(r, lines, user)              # 2 Dec: same view as the PO window's Earlier POs
        if view and c[2].button("Edit PO", icon=":material/edit:", key=f"po_edit_{r.indent_id}", width="stretch"):
            _po_dialog_view(r, lines, user, True)        # opens the same window with 'Change or remove a PO' switched on
        last = c[-1]
        if waiting:
            if last.button("Upload PO", icon=":material/upload_file:", key=f"po_up_{r.indent_id}",
                           type="primary", width="stretch"):
                indent_actions.ask("po", r.indent_id)
        elif more:
            if last.button("Add another PO", icon=":material/library_add:", key=f"po_more_{r.indent_id}",
                           width="stretch"):
                indent_actions.ask("po", r.indent_id)
        elif not view:
            last.button("PO done", icon=":material/lock:", key=f"po_dn_{r.indent_id}",
                        disabled=True, width="stretch")


def render(user: User, new: bool = False) -> None:
    """`new` = the **Upload PO new** page (14 Dec): the same page; its PO window matches the PO's names to the
    indent's items (`indent_actions.new_window`)."""
    _page(user, new)


@st.fragment
def _page(user: User, new: bool = False) -> None:
    """Upload PO page body as a fragment: its toggles and filters rerun only this
    part, not the whole app (faster, smoother). st.rerun() inside still
    reruns the whole app when a full refresh is needed."""
    common.show_flash()
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Indents could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    summ = summ[summ["status"].isin([STATUS_SUBMITTED, STATUS_LOCKED, STATUS_FROZEN])] if not summ.empty else summ
    lines = indents.current_rows(df) if not df.empty else pd.DataFrame(columns=["indent_id"])
    po = _po_info()

    head = st.columns([3, 1.2], vertical_alignment="bottom")
    head[0].markdown("### Upload PO new" if new else "### Upload PO")
    head[0].caption("Check each indent and upload the customer's PO (PDF). Uploading freezes the indent"
                    + (" and e-mails the PDF" if mailer.po_mail_on() else "")
                    + ". A PO can be added even after the edit cutoff. "
                    f"Showing {indents.scope_text(user)}.")
    if head[1].button("Create indent", icon=":material/add_circle:", width="stretch"):
        st.switch_page(common.PAGES["indent"])

    if summ.empty:
        st.info("No indents yet. Indents appear here as soon as they are submitted.")
        indent_actions.show_dialog(user)
        return

    waiting = summ[summ["status"].isin(WAITING_FOR_PO)]
    done = summ[summ["status"] == STATUS_FROZEN]
    today = config.now_ist().date().isoformat()
    # 6 Dec (user): no tiles on this page; Show + the filters below are enough

    # ---- filters
    # 2 Dec: opens on All = waiting cards on top, the frozen (PO done) ones below
    show = st.segmented_control("Show", SHOW, default=SHOW[2], key="po_show", required=True) or SHOW[2]
    base = {"Waiting for PO": waiting, "PO done": done, "All": summ}[show]

    # 6 Dec (user): dates as dark pills (the date itself, no Today / Tomorrow), then the city
    t0 = config.now_ist().date()
    near = [date.fromordinal(t0.toordinal() + k).isoformat() for k in (-1, 0, 1, 2)]
    day = common.day_pills("po_day", near, default=today, fmt=_fmt_day)      # 22 Dec: + a calendar box
    cities = sorted(set(base["city"].astype(str)))
    city = (st.pills("Dispatch City", ["All cities"] + cities, default="All cities", key="po_city_p") or "All cities") \
        if len(cities) > 1 else None
    find = st.text_input("Search store or indent", key="po_find", placeholder="e.g. Nelamangala or IN-012")

    rows = base
    if day != "All dates":
        rows = rows[rows["delivery_date"].astype(str) == day]
    if city and city != "All cities":
        rows = rows[rows["city"] == city]
    custs = sorted(set(rows["customer"].astype(str)))
    if len(custs) > 1:
        cust = st.pills("Customer", ["All customers"] + custs, default="All customers", key="po_cust")
        if cust and cust != "All customers":
            rows = rows[rows["customer"] == cust]
    if find.strip():
        q = find.strip().casefold()
        rows = rows[rows["store"].str.casefold().str.contains(q, regex=False)
                    | rows["indent_id"].str.casefold().str.contains(q, regex=False)]

    if rows.empty:
        st.caption("Nothing matches these filters." if show != "Waiting for PO"
                   else "No indents are waiting for a PO here. 🎉")
        indent_actions.show_dialog(user)
        return

    # waiting first, oldest delivery first; done newest first
    rows = rows.assign(_w=(~rows["status"].isin(WAITING_FOR_PO)).astype(int),
                       _d=rows["delivery_date"].astype(str))
    rows = pd.concat([rows[rows["_w"] == 0].sort_values(["_d", "customer", "store"]),
                      rows[rows["_w"] == 1].sort_values(["_d", "customer", "store"],
                                                        ascending=[False, True, True])])

    recs = list(rows.itertuples())
    groups = [("Waiting for PO", [r for r in recs if r.status in WAITING_FOR_PO]),
              ("PO done", [r for r in recs if r.status not in WAITING_FOR_PO])]
    for title, grp in groups:
        if not grp:
            continue
        if show == "All":
            st.markdown(f"**{title} · {len(grp)}**")
        for i in range(0, len(grp), 2):
            pair = st.columns(2)
            for col, r in zip(pair, grp[i:i + 2]):
                with col:
                    _card(r, lines, po, today, user)

    indent_actions.show_dialog(user)
