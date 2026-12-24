"""Step 3: items (parent SKU, customer SKU name, variety, lot, qty, price)."""
from __future__ import annotations

from html import escape

from datetime import date

import pandas as pd
import streamlit as st

from core import changelog, config, indents
from core.auth import User
from core.masters import Masters
from core.lots import lot_size
from core.models import IndentLine, fmt_num, to_number, clean_remark
from core.sheets import SheetError
from pages_src import common, state


# ------------------------------------------------------------ add-line form

def _arev() -> int:
    return st.session_state.get("a_rev", 0)


def _ak(name: str) -> str:
    return f"a_{name}_{_arev()}"


def _on_parent() -> None:
    """New parent: everything after it on this line starts empty again."""
    s = st.session_state
    for n in ("sku", "variety", "qty", "price"):
        s.pop(_ak(n), None)
    s.pop("add_errors", None)


def _on_sku(m: Masters) -> None:
    """New customer SKU name: clear variety, qty and price for this line."""
    s = st.session_state
    for n in ("qty", "price"):
        s.pop(_ak(n), None)
    s.pop(_ak("variety"), None)
    s.pop("add_errors", None)
    hdr = state.header()
    sku = s.get(_ak("sku"))
    parent = s.get(_ak("parent")) or ""
    varieties = m.varieties_for(parent)
    if varieties:
        dv = m.default_variety(hdr.city, hdr.customer, sku or "")
        if dv in varieties:
            s[_ak("variety")] = dv


def _add_line(m: Masters) -> None:
    s = st.session_state
    hdr = state.header()
    parent = s.get(_ak("parent"))
    sku = s.get(_ak("sku"))
    variety = s.get(_ak("variety")) or ""
    lot = m.lot_for(hdr.city, hdr.customer, sku) if sku else ""
    qty = to_number(s.get(_ak("qty")))
    price = to_number(s.get(_ak("price")))
    errors = []
    if not parent:
        errors.append("Choose a parent SKU.")
    if not sku:
        errors.append("Choose a customer SKU name.")
    if parent and m.needs_variety(parent) and not variety and not m.variety_from_name(parent, sku or ""):
        errors.append("Choose a variety.")
    if not lot:
        errors.append("No lot is mapped for this SKU name. Ask the indent owner to add a "
                      "'Lot' column value for it in the sheet.")
    if qty <= 0:
        errors.append("Qty must be greater than 0.")
    elif not float(qty).is_integer():
        errors.append("Qty must be a whole number.")
    if price <= 0:
        errors.append("Price must be greater than 0.")
    current = state.lines()
    rv = (m.variety_from_name(parent, sku) or variety) if (parent and m.needs_variety(parent)) else ""
    if sku and any(x.customer_sku_name.casefold() == sku.casefold()
                   and (x.variety or "").casefold() == (rv or "").casefold() for x in current):
        errors.append(f"'{sku}'" + (f" ({rv})" if rv else "") + " is already in this indent.")
    if errors:
        s["add_errors"] = errors
        return
    if remark_required() and not clean_remark(s.get(_ak("remarks"))):      # 6 Dec (user): required on every item
        s["add_errors"] = [f"Type the {REMARK_LABEL} for this item."]
        return
    current.append(IndentLine(parent_sku=parent, customer_sku_name=sku,
                              variety=(m.variety_from_name(parent, sku) or variety)
                              if m.needs_variety(parent) else "",
                              lot=lot, qty=qty, price=price,
                              remarks=clean_remark(s.get(_ak("remarks")))))
    state.set_lines(current, structural=True)
    s["a_rev"] = _arev() + 1  # fresh, empty add-line widgets
    s.pop("add_errors", None)
    s["_item_added"] = True


def _add_form(m: Masters) -> None:
    """Part of the item-area fragment (24 Nov): choosing parent / SKU / qty / price and adding an
    item rerun only the item area, never the whole page."""
    hdr = state.header()
    used = {x.customer_sku_name.casefold() for x in state.lines()}
    parents = m.parents(hdr.city, hdr.customer)
    s = st.session_state

    with st.container(border=True):
        st.markdown("**Add item**")
        c = st.columns([1.1, 2.3, 1.0, 0.7, 0.9, 0.7, 0.8, 1.7])
        parent = c[0].selectbox("Parent SKU", parents, index=None, key=_ak("parent"),
                                placeholder="Choose", on_change=_on_parent)
        names = ([n for n in m.sku_names(hdr.city, hdr.customer, parent) if m.needs_variety(parent) or n.casefold() not in used]
                 if parent else [])
        placeholder = "Choose" if names else ("All added" if parent else "Choose parent first")
        sku = c[1].selectbox("Customer SKU name", names, index=None, key=_ak("sku"),
                             placeholder=placeholder, disabled=not names,
                             on_change=_on_sku, args=(m,))
        varieties = m.varieties_for(parent) if parent else []
        fixed = m.variety_from_name(parent, sku) if (parent and sku) else ""
        if fixed:
            c[2].selectbox("Variety", [fixed], index=0, disabled=True, key=_ak(f"variety_fixed_{fixed}"),
                           help="Taken from the customer SKU name; cannot be changed")
        elif varieties:
            c[2].selectbox("Variety", varieties, index=None, key=_ak("variety"), placeholder="Choose",
                           help="The SKU name does not say which variety; please choose")
        else:
            c[2].selectbox("Variety", ["Not needed"], index=0, disabled=True, key=_ak("variety_na"))
        lot_now = m.lot_for(hdr.city, hdr.customer, sku) if sku else ""
        c[3].text_input("Lot", value=lot_now or ("not mapped" if sku else ""), disabled=True,
                        help="Set automatically from the SKU mapping; it cannot be changed here.")
        c[4].text_input("Lot size", value=lot_size(sku) if sku else "", disabled=True,
                        help="Pack size written in the customer SKU name")
        c[5].number_input("Qty", min_value=0, value=None, step=1, format="%d", key=_ak("qty"),
                          placeholder="0", help="Whole numbers only")
        c[6].number_input("Price", min_value=0.0, value=1.0, step=1.0, key=_ak("price"))
        c[7].text_input(REMARK_LABEL + (" *" if remark_required() else ""), key=_ak("remarks"), max_chars=200,
                        placeholder="Required" if remark_required() else "Optional",
                        help="What is required for this item")     # 30 Nov: right after Price
        read_back(c[7], s.get(_ak("remarks")), parent)

        if sku:
            if config.show_spec():
                origin, size = m.spec(hdr.city, hdr.customer, sku)
                spec = " · ".join(x for x in (origin, size) if x) or "origin / size not in Mapping Whole"
                st.caption(f"Spec: {spec}")
            if not lot_now:
                st.warning("No lot is mapped for this SKU name, so it can't be added yet.")

        qty, price = to_number(s.get(_ak("qty"))), to_number(s.get(_ak("price")))
        b2, b1 = st.columns([4, 1])       # 6 Dec (user): on its own line, right corner, light yellow
        st.markdown("<style>.st-key-it_add_btn button{background:#FFF3C4!important;border-color:#E8C95A!important;"
                    "color:#5B4500!important}"
                    "div[data-baseweb='popover']:has(ul[role='listbox'])>div,"
                    "div[data-baseweb='popover'] ul[role='listbox']{min-width:min(600px,92vw)}</style>",
                    unsafe_allow_html=True)     # 6 Dec: the open list is wide enough for the full SKU name
        with b1.container(key="it_add_btn"):
            st.button("＋ Add to list", on_click=_add_line, args=(m,), type="secondary",
                      width="stretch", disabled=bool(sku) and not lot_now)
        if qty > 0 and price > 0 and config.show_amounts():
            b2.caption(f"Amount: {qty * price:,.2f}")
        for e in s.pop("add_errors", []):
            st.error(e)
    if s.pop("_item_added", False):
        st.rerun(scope="fragment")


# ------------------------------------------------------------ lines table

_ROW_W = [1.0, 2.5, 0.9, 0.6, 0.8, 0.6, 0.8, 0.9, 1.0, 0.8]
SAVED_HELP = "This item is already saved on the indent: Delete sets its qty to 0 (history kept)."


def _lines_table(m: Masters) -> None:
    lines = state.lines()
    if not lines:
        st.info("No items yet. Add them above, or attach the order.")
        return
    total = sum(x.amount for x in lines)
    value = (f" · order value <span style='color:#1c6b49'><b>₹{total:,.2f}</b></span>"
             if config.show_amounts() else "")
    filled = sum(to_number(x.qty) > 0 for x in lines)
    zeros = (f" · {filled} of {len(lines)} filled · lines left at 0 are not saved"
             if state.get()["mode"] == "new" and filled < len(lines) else "")
    st.markdown(f"**Items in this indent**{value} <span class='mt-muted'>· {len(lines)} items · qty "
                f"{fmt_num(sum(to_number(x.qty) for x in lines))}{zeros}</span>", unsafe_allow_html=True)
    _fill_fixed_varieties(m)
    lines = state.lines()
    _variety_banner(m)
    has_variety = any(m.needs_variety(x.parent_sku) or x.variety for x in lines)
    with st.container(key="mtdesk_items"):
        _lines_desktop(m, lines, has_variety)
    with st.container(key="mtmob_items"):
        _lines_phone(m, lines)


def _lines_phone(m: Masters, lines) -> None:
    for i, x in enumerate(lines):
        with st.container(border=True, key=f"mtcard_it_{i}"):
            needs = m.needs_variety(x.parent_sku)
            var = x.variety or ("<span style='color:#b42318'>choose variety</span>" if needs else "")
            size = lot_size(x.customer_sku_name)
            st.markdown(
                f"<div class='mt-card-head'><span class='mt-num'>{i + 1}</span><b>{escape(x.customer_sku_name)}</b></div>"
                f"<div class='mt-muted'>{escape(x.parent_sku)}{' · ' + var if var else ''}"
                f"{' · ' + escape(size) if size else ''}</div>"
                f"<div>Qty <b>{fmt_num(x.qty)}</b> {escape(x.lot)} · Price {x.price:g}</div>"
                + (f"<div class='mt-muted'>Remarks: {escape(x.remarks)}</div>" if x.remarks else ""),
                unsafe_allow_html=True)
            c = st.columns(2)
            if c[0].button("Edit", icon=":material/edit:", key=f"it_me_{i}_{x.customer_sku_name}",
                           width="stretch"):
                st.session_state["pending_edit"] = x.customer_sku_name
            if c[1].button("Delete", icon=":material/delete:", key=f"it_md_{i}_{x.customer_sku_name}",
                             width="stretch"):
                st.session_state["pending_remove"] = [x.customer_sku_name]


def _lines_desktop(m: Masters, lines, has_variety: bool) -> None:
    """The item list as one table: qty, price and (Apple) variety are typed in the
    row; the bin removes a line (saved items cannot be removed: set qty 0).
    Lines read from an attached file are flagged: 🟡 check, 🆕 new item."""
    from pages_src import attach
    fl = attach.flags()
    s = st.session_state
    rev = s.get("it_rev", 0)
    base = pd.DataFrame([{
        "#": i + 1,
        "!": attach.FLAG_LABEL.get(fl.get(x.customer_sku_name, {}).get("flag", ""), ""),
        "Parent SKU": x.parent_sku, "Customer SKU name": x.customer_sku_name,
        "Variety": x.variety or ("Choose" if m.needs_variety(x.parent_sku) else "—"), "Lot": x.lot, "Lot size": lot_size(x.customer_sku_name) or "",
        "Qty": float(x.qty), "Price": float(x.price), "Line total": round(float(x.amount), 2),
        "Remarks": x.remarks or "", "Remove": False} for i, x in enumerate(lines)])
    cols = list(base.columns) if (has_variety or fl) else [c for c in base.columns if c != "Variety"]
    if not config.show_amounts():
        cols = [c for c in cols if c != "Line total"]    # prices are 1 for now (18 Nov); add back later
    if not fl:
        cols = [c for c in cols if c != "!"]
    hdr = state.header()
    sku_opts = []
    for p in m.parents(hdr.city, hdr.customer):
        sku_opts += m.sku_names(hdr.city, hdr.customer, p)
    sku_opts = list(dict.fromkeys(sku_opts + [x.customer_sku_name for x in lines]))
    # 6 Dec (user): one row of boxes per item, so it is plain what can be changed (Qty, Price, the customer's
    # expected quality / variety / spec, in light yellow) and Delete is a red button, not a tick box
    st.markdown("<style>.st-key-it_rows [data-testid='stNumberInput'] input,"
                ".st-key-it_rows [data-testid='stTextInput'] input{background:#FFF8DC!important}"
                ".st-key-it_rows [class*='st-key-it_del_'] button{background:#FDECEC!important;"
                "border-color:#E8A0A0!important;color:#A32D2D!important}</style>", unsafe_allow_html=True)
    show_var = "Variety" in cols
    w = [0.4, 1.2, 3.2] + ([1.3] if show_var else []) + [0.8, 1.0, 1.0, 2.4, 1.0]
    heads = ["#", "Parent SKU", "Customer SKU name"] + (["Variety"] if show_var else []) + \
        ["Lot size", "Qty ✏️", "Price ✏️", REMARK_LABEL + (" (required)" if remark_required() else ""), "Delete"]
    recs = []
    with st.container(key="it_rows"):
        for col, h in zip(st.columns(w), heads):
            col.caption(f"**{h}**")
        for i, x in enumerate(lines):
            c = st.columns(w, vertical_alignment="center")
            flag = attach.FLAG_LABEL.get(fl.get(x.customer_sku_name, {}).get("flag", ""), "")
            saved = state.is_saved_line(x.customer_sku_name)
            c[0].markdown(f"<div>{i + 1}</div>", unsafe_allow_html=True)
            c[1].markdown(f"<div>{escape(str(x.parent_sku))}</div>", unsafe_allow_html=True)
            c[2].markdown(f"<div>{escape((flag + ' ' if flag else '') + str(x.customer_sku_name))}</div>",
                          unsafe_allow_html=True)
            j, rec = 3, {"Customer SKU name": x.customer_sku_name}
            if show_var:
                if m.needs_variety(x.parent_sku):
                    vo = ["Choose"] + list(m.varieties_for(x.parent_sku))
                    rec["Variety"] = c[j].selectbox("Variety", vo, index=vo.index(x.variety) if x.variety in vo else 0,
                                                    key=f"it_v_{rev}_{i}", label_visibility="collapsed")
                else:
                    c[j].markdown("<div>—</div>", unsafe_allow_html=True)
                    rec["Variety"] = "—"
                j += 1
            c[j].markdown(f"<div>{escape(str(lot_size(x.customer_sku_name) or x.lot or ''))}</div>",
                          unsafe_allow_html=True)
            rec["Qty"] = c[j + 1].number_input("Qty", min_value=0, value=int(float(x.qty)), step=1, format="%d",
                                               key=f"it_q_{rev}_{i}", label_visibility="collapsed")
            rec["Price"] = c[j + 2].number_input("Price", min_value=0.0, value=float(x.price), step=1.0,
                                                 format="%.2f", key=f"it_p_{rev}_{i}", label_visibility="collapsed")
            rec["Remarks"] = c[j + 3].text_input("Remarks", value=x.remarks or "", max_chars=200,
                                                 placeholder="Required" if remark_required() else "Optional",
                                                 key=f"it_r_{rev}_{i}",
                                                 label_visibility="collapsed")
            read_back(c[j + 3], rec["Remarks"], x.parent_sku)
            rec["Remove"] = c[j + 4].button("🗑 Delete", key=f"it_del_{rev}_{i}", width="stretch",
                                            help=SAVED_HELP if saved else None)
            recs.append(rec)
    new_lines, errors, changed, renamed = [], [], False, []
    for x, r in zip(lines, recs):
        if r.get("Remove"):
            if state.is_saved_line(x.customer_sku_name):     # 8 Dec (user): delete a saved item = qty 0, history kept
                new_lines.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=x.customer_sku_name,
                                            variety=x.variety, lot=x.lot, qty=0.0, price=x.price,
                                            remarks=x.remarks))
            changed = True
            continue
        qty = r.get("Qty")
        qty = float(x.qty) if qty is None or qty != qty else float(qty)
        price = r.get("Price")
        price = float(x.price) if price is None or price != price or price <= 0 else float(price)
        variety = x.variety
        if "Variety" in r and m.needs_variety(x.parent_sku):
            fixed = m.new_tab_variety(hdr.city, hdr.customer, x.customer_sku_name) or \
                m.variety_from_name(x.parent_sku, x.customer_sku_name)
            picked = r.get("Variety") or ""
            variety = fixed or ("" if picked in ("Choose", "—") else picked)
        remarks = clean_remark(r.get("Remarks"))
        if qty != float(x.qty) or price != float(x.price) or variety != x.variety or remarks != x.remarks:
            changed = True
        to = r.get("Customer SKU name") or x.customer_sku_name
        if to.strip().casefold() != x.customer_sku_name.strip().casefold():
            # 20 Nov: rename a line -> the qty moves to the new name; a saved name stays at 0 (history)
            changed = True
            parent = m.parent_of(hdr.city, hdr.customer, to) or x.parent_sku
            moved = IndentLine(parent_sku=parent, customer_sku_name=to,
                               variety=(m.default_variety(hdr.city, hdr.customer, to) if m.needs_variety(parent)
                                        else ""),
                               lot=m.lot_for(hdr.city, hdr.customer, to) or x.lot, qty=qty, price=price,
                               remarks=remarks)
            renamed.append(moved)
            if state.is_saved_line(x.customer_sku_name):
                new_lines.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=x.customer_sku_name,
                                            variety=x.variety, lot=x.lot, qty=0.0, price=x.price,
                                            remarks=x.remarks))
            continue
        new_lines.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=x.customer_sku_name,
                                    variety=variety, lot=x.lot, qty=qty, price=price, remarks=remarks))
    for mv in renamed:                       # onto a name already on the list: that line takes the qty
        hit = next((y for y in new_lines if y.customer_sku_name.strip().casefold() ==
                    mv.customer_sku_name.strip().casefold()), None)
        if hit is not None:
            hit.qty = mv.qty
        else:
            new_lines.append(mv)
    for e in errors:
        st.warning(e)
    missing = [x.customer_sku_name for x in lines if m.needs_variety(x.parent_sku) and not x.variety
               and not m.variety_from_name(x.parent_sku, x.customer_sku_name)]
    if missing:
        st.error("Pick the variety for each of these items:")
        for name in missing:
            x = next((x for x in new_lines if x.customer_sku_name == name), None)
            if x is None:
                continue
            c = st.columns([2.5, 1.5, 2])
            c[0].markdown(f"**{name}**")
            v = c[1].selectbox("Variety", m.varieties_for(x.parent_sku), index=None, placeholder="Choose",
                               key=f"it_var_{rev}_{name}", label_visibility="collapsed")
            if v:
                x.variety = v
                changed = True
    if changed or errors:
        state.set_lines(new_lines, structural=True)
        if errors or [y.customer_sku_name for y in new_lines] != [y.customer_sku_name for y in lines]:
            s["it_rev"] = rev + 1      # rows changed: new boxes; a typed value keeps its box (and the cursor)
        st.rerun()


@st.dialog("Edit item", dismissible=False)
def _edit_item(m: Masters) -> None:
    name = st.session_state.get("pending_edit")
    lines = state.lines()
    line = next((x for x in lines if x.customer_sku_name == name), None)
    if line is None:
        st.session_state.pop("pending_edit", None)
        st.rerun()
    size = lot_size(name)
    st.markdown(f"**{name}**  \n<span class='mt-muted'>{line.parent_sku} · lot {line.lot}"
                f"{' · ' + size if size else ''}</span>", unsafe_allow_html=True)
    varieties = m.varieties_for(line.parent_sku)
    fixed = m.variety_from_name(line.parent_sku, name)
    saved = state.is_saved_line(name)
    variety = ""
    if fixed:
        variety = st.selectbox("Variety", [fixed], index=0, disabled=True,
                               help="Taken from the customer SKU name; cannot be changed")
    elif saved and line.variety:
        variety = st.selectbox("Variety", [line.variety], index=0, disabled=True,
                               help="On a saved indent only qty and price can be changed")
    elif varieties:
        variety = st.selectbox("Variety", varieties,
                               index=varieties.index(line.variety) if line.variety in varieties else None,
                               placeholder="Choose")
    c = st.columns(2)
    low = 0 if saved else 1
    qty = c[0].number_input("Qty", min_value=low, step=1, format="%d",
                            value=max(low, int(line.qty)) if float(line.qty).is_integer() else low,
                            help="Set 0 when there is no indent for this item (saved items stay on the indent)"
                            if saved else "Whole numbers only")
    price = c[1].number_input("Price", min_value=0.01, step=1.0,
                              value=float(line.price) if line.price > 0 else 1.0)
    remarks = st.text_input(REMARK_LABEL + (" *" if remark_required() else ""), value=line.remarks, max_chars=200,
                            placeholder="Required" if remark_required() else "Optional")
    read_back(st, remarks, line.parent_sku)
    new = IndentLine(parent_sku=line.parent_sku, customer_sku_name=name, variety=variety or "",
                     lot=line.lot, qty=float(qty), price=float(price), remarks=clean_remark(remarks))
    b = st.columns(2)
    if b[0].button("Save", icon=":material/check:", type="primary", width="stretch",
                   disabled=bool(varieties) and not variety):
        state.set_lines([new if x.customer_sku_name == name else x for x in lines], structural=True)
        st.session_state.pop("pending_edit", None)
        st.rerun()
    if b[1].button("Cancel", width="stretch"):
        st.session_state.pop("pending_edit", None)
        st.rerun()


def _po_fix_banner() -> None:
    fix = state.po_fix() or {}
    cmp = indents.po_compare(state.lines(), fix.get("po_qty", {}))
    bad = [r for r in cmp if not r["ok"]]
    with st.container(border=True, key="mt_po_fix"):
        if not bad:
            st.success("All items now match the PO. Press **Update indent** to save, then upload the PO.")
            return
        st.error(f"**Match the indent to the customer's PO** {fix.get('po_number') or ''}: "
                 f"{len(bad)} item(s) differ.")
        st.dataframe(pd.DataFrame([{
            "Customer SKU Name": r["customer_sku_name"], "Lot": r["lot"],
            "Indent qty": fmt_num(r["indent_qty"]),
            "PO qty": "not entered" if r["po_qty"] is None else fmt_num(r["po_qty"]),
        } for r in bad]), hide_index=True, width="stretch")
        if st.button("Set these quantities to the PO", icon=":material/sync:", key="po_fix_apply",
                     disabled=all(r["po_qty"] is None for r in bad)):
            by = {r["customer_sku_name"]: r["po_qty"] for r in cmp if r["po_qty"] is not None}
            new = [IndentLine(**{**x.to_dict(), "qty": float(by.get(x.customer_sku_name, x.qty))})
                   for x in state.lines()]
            state.set_lines(new, structural=True)
            st.rerun()
        st.caption("Or use **Edit** on each item. If the PO has an item that is not on the indent, "
                   "add it with **Add item**.")


# ------------------------------------------------------------ dialogs

def _fmt_date(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%a, %d %b %Y")
    except ValueError:
        return iso


def _lines_frame(lines: list[IndentLine]) -> pd.DataFrame:
    df = pd.DataFrame([{"#": i + 1, "Parent SKU": x.parent_sku, "Customer SKU Name": x.customer_sku_name,
                        "Variety": x.variety, "Lot": x.lot, "Lot Size": lot_size(x.customer_sku_name),
                        "Qty": int(x.qty) if float(x.qty).is_integer() else x.qty,
                        "Price": x.price, "Remarks": x.remarks} for i, x in enumerate(lines)])
    if not df.empty and not df["Variety"].astype(bool).any():
        df = df.drop(columns=["Variety"])
    if not df.empty and not df["Remarks"].astype(bool).any():
        df = df.drop(columns=["Remarks"])
    return df


@st.dialog("Remove item?", dismissible=False)
def _confirm_remove() -> None:
    names = st.session_state.get("pending_remove", [])
    st.write("This will remove from the indent:")
    for n in names:
        st.markdown(f"- **{n}**")
    c = st.columns(2)
    if c[0].button("Yes, remove", icon=":material/delete:", type="primary", width="stretch"):
        gone, keep = set(names), []
        for x in state.lines():          # 8 Dec (user): a saved item is not dropped, its qty goes to 0
            if x.customer_sku_name not in gone:
                keep.append(x)
            elif state.is_saved_line(x.customer_sku_name):
                keep.append(IndentLine(parent_sku=x.parent_sku, customer_sku_name=x.customer_sku_name,
                                       variety=x.variety, lot=x.lot, qty=0.0, price=x.price,
                                       remarks=x.remarks))
        state.set_lines(keep, structural=True)
        st.session_state.pop("pending_remove", None)
        st.rerun()
    if c[1].button("Cancel", width="stretch"):
        st.session_state.pop("pending_remove", None)
        st.rerun()


@st.dialog("Are you sure?", dismissible=False)
def _confirm_action() -> None:
    action = st.session_state.get("pending_action")
    ind = state.get()
    if action == "discard":
        st.write(f"Discard all unsaved changes to **{ind['indent_id']}**? "
                 "The saved version in the sheet is not affected.")
        label = "Yes, discard"
    else:
        st.write("Clear the whole form? All delivery details and items entered so far will be removed.")
        label = "Yes, clear"
    c = st.columns(2)
    if c[0].button(label, type="primary", width="stretch"):
        st.session_state.pop("pending_action", None)
        state.start_new()
        if action == "discard":
            common.flash("info", f"Changes to {ind['indent_id']} discarded.")
        st.rerun()
    if c[1].button("Cancel", width="stretch"):
        st.session_state.pop("pending_action", None)
        st.rerun()


@st.dialog("Review and confirm", width="large", dismissible=False)
def _review(m: Masters, user: User) -> None:
    ind = state.get()
    hdr, lines = state.header(), to_save(state.lines())
    edit = ind["mode"] == "edit"
    from pages_src.delivery import fmt_slot
    st.markdown(f"**{'Update ' + ind['indent_id'] if edit else 'New indent'}** — please check before "
                f"{'saving' if edit else 'submitting'}.")
    st.markdown(
        "<div class='mt-strip'>"
        f"<span><b>Delivery</b>{_fmt_date(hdr.delivery_date)}</span>"
        f"<span><b>Time</b>{fmt_slot(hdr.expected_time)}</span>"
        f"<span><b>City</b>{hdr.city}</span><span><b>Customer</b>{hdr.customer}</span>"
        f"<span><b>Store</b>{hdr.store}</span></div>", unsafe_allow_html=True)
    st.dataframe(_lines_frame(lines), hide_index=True, width="stretch",
                 column_config={"Qty": st.column_config.NumberColumn(format="%d"),
                                "Price": st.column_config.NumberColumn(format="%g")})
    st.markdown(f"**{len(lines)} item(s) · qty {fmt_num(sum(to_number(x.qty) for x in lines))}**"
                + (" · lines at 0 are not saved" if state.get()["mode"] == "new" else ""))
    if edit:
        base = state.base_snapshot()
        if base:
            changes = changelog.diff(base[0], base[1], hdr, lines)
            with st.expander(f"Changes compared with version {ind['base_version']} ({len(changes)})",
                             expanded=True):
                for ch in changes:
                    what = ch["customer_sku_name"] or "Delivery details"
                    kind = ch["change_type"].replace("_", " ")
                    detail = (f"{ch['field']}: {ch['old_value']} → {ch['new_value']}" if ch["field"]
                              else (ch["new_value"] or ch["old_value"]))
                    st.markdown(f"- **{what}** — {kind}: {detail}")
    c = st.columns(2)
    go = c[0].button("✓ Confirm update" if edit else "✓ Confirm & submit", type="primary",
                     width="stretch")
    if c[1].button("← Go back and edit", width="stretch"):
        st.session_state.pop("review_open", None)
        st.rerun()
    if go:
        (_update if edit else _submit)(m, user)


# ------------------------------------------------------------ actions

def _fill_fixed_varieties(m: Masters) -> None:
    """Apple SKUs whose name says the variety: set it (older lines may be blank). 24 Nov: a blank
    variety is also filled from the mapping (New Mapping Combination, New tab, All Cux City)."""
    lines = state.lines()
    hdr = state.header()
    changed = False
    for x in lines:
        if not m.needs_variety(x.parent_sku):
            continue
        fixed = m.variety_from_name(x.parent_sku, x.customer_sku_name)
        if not fixed and not x.variety:
            fixed = m.default_variety(hdr.city, hdr.customer, x.customer_sku_name)
        if fixed and x.variety != fixed:
            x.variety = fixed
            changed = True
    if changed:
        state.set_lines(lines, structural=False)


def variety_missing(m: Masters) -> list[str]:
    """24 Nov: items with a qty whose variety is still not chosen (Snacky / Daily Apple …).
    Submit / Update stay off until every one has a variety."""
    names = []
    for x in to_save(state.lines()):
        vs = m.varieties_for(x.parent_sku)
        if vs and x.variety not in vs and not m.variety_from_name(x.parent_sku, x.customer_sku_name):
            names.append(x.customer_sku_name)
    return names


REMARK_LABEL = "Cux expected quality / variety / spec"


def read_back(col, text, parent) -> None:
    """24 Dec (user): one small line under the box with what the app understood. Never blocks Submit, never changes
    what was typed."""
    if not str(text or "").strip():
        return
    from core import spec_read
    r = spec_read.read(text, spec_read.mapped_counts(parent or ""), parent or "")
    parts = ([f"Count <b>{escape(', '.join(r.labels))}</b>"] if r.labels else []) + \
        ([f"Weight <b>{escape(', '.join(r.weights))}</b>"] if r.weights else []) + \
        ([f"Note: {escape(r.note)}"] if r.note else [])
    out = f'<div class="sr-ok">✓ {" · ".join(parts)}</div>' if parts else ""
    bad, _ = spec_read.to_check(text, parent or "")
    if bad:
        out += f'<div class="sr-warn">⚠ {escape(bad)}</div>'
    col.markdown("<style>.sr-ok,.sr-warn{font-size:.82rem;line-height:1.25;margin:-.55rem 0 0;padding-bottom:.3rem}"
                 ".sr-ok{color:#1b6b45}.sr-warn{color:#b3261e;font-weight:600}.sr-ok+.sr-warn,.sr-warn+.sr-warn{margin-top:-.3rem}</style>" + out, unsafe_allow_html=True)


def spec_check_box(user) -> None:
    """24 Dec (user): every item whose spec is only grams, words or a count we do not have, in one red box above Submit,
    with our own specs for that fruit. It highlights and never blocks. An Owner / Creator can add a count that was
    missed, for everyone."""
    from core import spec_read
    bad = [(n, x, *spec_read.to_check(x.remarks, x.parent_sku)) for n, x in enumerate(state.lines(), 1)]
    bad = [b for b in bad if b[2] and to_number(b[1].qty) > 0]
    if not bad:
        return
    rev = st.session_state.get("it_rev", 0)
    red = "".join(f".st-key-it_rows .st-key-it_r_{rev}_{n - 1} [data-testid='stTextInput'] input"
                  "{background:#fdecea!important;box-shadow:inset 0 0 0 2px #d93025;border-radius:.4rem}" for n, *_ in bad)
    st.markdown(f"<style>{red}.st-key-spec_check{{background:#fdecea;border:1px solid #f3b8b3;border-radius:.6rem;"
                "padding:.8rem 1rem}</style>", unsafe_allow_html=True)
    with st.container(key="spec_check"):
        st.markdown(f"**⚠ Check the spec of {len(bad)} item(s)**")
        for n, x, why, new in bad:
            c = st.columns([5, 2], vertical_alignment="center")
            ours = sorted(spec_read.mapped_counts(x.parent_sku), key=float)
            c[0].markdown(f"**#{n} {x.customer_sku_name}** · typed “{escape(x.remarks)}” · **{why}**  \n"
                          f"<span style='font-size:.85rem'>Our {x.parent_sku} specs: {', '.join(ours)}</span>",
                          unsafe_allow_html=True)
            if new and user is not None and user.is_owner:
                if c[1].button(f"＋ Add {', '.join(new)} to our specs", key=f"sr_add_{n}", width="stretch"):
                    for k in [k for k in st.session_state if str(k).startswith("sa_")]:
                        del st.session_state[k]
                    _add_spec(x, ', '.join(new), user)


@st.dialog("Add a spec", width="large")
def _add_spec(line: IndentLine, label: str, user: User) -> None:
    """24 Dec (user): a missed count goes in for a country: every field of the mapping's Parent tab is filled."""
    from core import mapping_sheet, spec_read
    from core.mapping_sheet import _box_kg, _col
    s, parent = st.session_state, line.parent_sku
    if "sa_raw" not in s:
        s["sa_raw"], s["sa_n"] = mapping_sheet.raw_parent(), 1
    raw = s["sa_raw"]
    if raw.empty:
        st.error("The mapping sheet can't be read right now. Try again in a minute.")
        return
    df = pd.DataFrame({"parent": _col(raw, "Parent SKU"), "variety": _col(raw, "Variety"), "origin": _col(raw, "Origin"),
                       "spec": _col(raw, "Spec"), "kg": _col(raw, "Origin Lot").map(_box_kg)})
    mine = df[df["parent"].str.casefold() == parent.casefold()]
    uniq = lambda x: [v for v in dict.fromkeys(x) if v]      # noqa: E731
    origins = uniq(mine["origin"]) + [o for o in sorted(uniq(df["origin"])) if o not in set(mine["origin"])]
    c = st.columns([1, 1, 2])
    c[0].text_input("Parent SKU", parent, disabled=True)
    c[1].text_input("Spec", label, disabled=True)
    w, rows, show = [2.2, 2.2, 1.6], [], []
    for i in range(s["sa_n"]):
        c = st.columns(w)
        o = c[0].selectbox("Country (origin) *", origins, index=None, placeholder="Choose", key=f"sa_o{i}")
        at = mine[mine["origin"] == o] if o else mine.iloc[0:0]
        vs = uniq(at["variety"]) + [v for v in uniq(mine["variety"]) if v not in set(at["variety"])]
        v = c[1].selectbox("Variety *", vs, index=None, placeholder="Choose", key=f"sa_v{i}", disabled=not o)
        kgs = uniq(at[at["variety"] == v]["kg"].dropna()) if v else []
        kg = c[2].number_input("Box weight (kg) *", min_value=0.0, value=float(kgs[0]) if len(kgs) == 1 else None, step=0.5,
                               format="%g", placeholder="kg", key=f"sa_k{i}_{o}_{v}", disabled=not v)
        if o and v and kg:
            rows.append({"origin": o, "variety": v, "kg": float(kg)})
            j = mapping_sheet.spec_row(raw, parent, v, o, float(kg))
            now = df["spec"][j] if j is not None else ""
            show.append({"Parent SKU": parent, "Variety": v, "Origin": o, "Spec now": now or "new row",
                         "Spec after": mapping_sheet.with_spec(now, label), "Origin Lot": f"{kg:g} kg"})
    if st.button("＋ Another country / variety", key="sa_more"):
        s["sa_n"] += 1
        st.rerun(scope="fragment")
    if show:
        st.markdown("**This is what goes into the mapping sheet (Parent tab)**"
                    + (" · trial: kept in the trial only" if config.trial_copy() else ""))
        st.dataframe(pd.DataFrame(show), hide_index=True, width="stretch")
    c = st.columns(2)
    ready = len(rows) == s["sa_n"] and len({(r["origin"], r["variety"], r["kg"]) for r in rows}) == len(rows)
    if c[0].button("Cancel", key="sa_cancel", width="stretch"):
        st.rerun()
    if c[1].button(f"Save {label}", key="sa_save", type="primary", width="stretch", disabled=not ready):
        try:
            spec_read.add(parent, label, rows, user.email)
        except Exception as e:  # noqa: BLE001 - not Editor on the mapping sheet, or Google busy: say so, nothing hidden
            st.error(f"Not saved: the mapping sheet did not accept it ({type(e).__name__}).")
            return
        st.rerun()


def remarks_missing() -> list[str]:
    """6 Dec (user): every item of a new indent needs the customer's expected quality / variety / spec
    (it is that day's Spec on the Batching sheet). Submit stays off until each one is typed."""
    if not remark_required():
        return []
    return [x.customer_sku_name for x in to_save(state.lines()) if not str(x.remarks or "").strip()]


def remark_required() -> bool:
    """6 Dec (user): required on every item, in every city (24 Dec, user: Bangalore too; `preprod.remark_must`)."""
    from core import preprod
    h = state.header()
    return preprod.remark_must(h.city, h.delivery_date)


def _variety_banner(m: Masters) -> list[str]:
    miss = variety_missing(m)
    if miss:
        st.error(f"**Choose the variety for {len(miss)} item(s)** before you submit: "
                 + ", ".join(miss), icon=":material/nutrition:")
    return miss


def _add_new_party() -> bool:
    """A customer / store typed on Create indent: add it to the Customer List (and its
    delivery time to Delivery_Times) before the indent is saved."""
    from core import bulk_import, masters, store_settings
    from core.sheets import get_backend
    from pages_src import delivery
    new = delivery.new_party()
    hdr = state.header()
    if not new or not (delivery._same(new["customer"], hdr.customer) and delivery._same(new["store"], hdr.store)):
        return False
    try:
        m = masters.load_masters()
        if not any(delivery._same(x, hdr.store) for x in m.stores_for(hdr.city, hdr.customer)):
            bulk_import.add_to_master(get_backend(), [], [{"City": hdr.city, "Customer": hdr.customer,
                                                          "Store Name": hdr.store}])
        if hdr.expected_time:
            store_settings.save_times(get_backend(), [{"City": hdr.city, "Customer": hdr.customer,
                                                      "Store": hdr.store, "Time": hdr.expected_time}],
                                      (st.session_state.get("user") or {}).get("email", ""))
    except SheetError as e:
        st.error(f"The new store could not be added: {e}")
        st.stop()
    st.session_state.pop(delivery.NEW_PARTY, None)
    masters.clear_cache()
    return True


def _before_check(m: Masters) -> Masters:
    """Lines read from a file: red ones must be handled first; new items (existing
    Parent SKU) are added to All Cux City + the New tab so the indent can be saved."""
    from core import master_add, masters
    from core.sheets import get_backend
    from pages_src import attach
    if attach.pending():
        st.error(f"{len(attach.pending())} red line(s) from the attached order still need a SKU, "
                 "or remove them.")
        st.stop()
    if _add_new_party():
        m = masters.load_masters()
    new = attach.new_items_to_add()
    if new:
        hdr = state.header()
        try:
            with st.spinner("Adding the new items to the master…"):
                notes = master_add.add_items(get_backend(), hdr.city, hdr.customer, new,
                                             (st.session_state.get("user") or {}).get("email", ""))
        except SheetError as e:
            st.error(f"The new items could not be added to the master: {e}")
            st.stop()
        from pages_src.indent_actions import _learn
        _learn(attach.links_to_save(hdr.customer, new))
        st.session_state[attach.NEW] = {}
        masters.clear_cache()
        m = masters.load_masters()
        common.flash("info", "New items: " + "; ".join(notes) + ". Fill their spec in the New tab (yellow).")
    return m


def _prefill(m: Masters) -> None:
    """21 Nov: a new indent starts from this store's last order: the same item names,
    qty 0, price 1. Lines left at 0 are not saved. Only when the list is empty (or
    holds nothing but zeros from another store's prefill)."""
    ind, hdr = state.get(), state.header()
    if ind["mode"] != "new" or ind.get("po_fix") or not (hdr.city and hdr.customer and hdr.store):
        return
    key = "|".join([hdr.city, hdr.customer, hdr.store, hdr.delivery_date])
    if ind.get("prefill") == key:
        return
    if any(to_number(x.qty) > 0 for x in state.lines()):
        ind["prefill"] = key
        return
    try:
        rows = indents.last_order(indents.read_lines(), hdr.city, hdr.customer, hdr.store, hdr.delivery_date)
    except SheetError:
        return
    ind["prefill"] = key
    lines = []
    for r in rows:
        parent, name = r["parent_sku"], r["customer_sku_name"]
        variety = (m.default_variety(hdr.city, hdr.customer, name) or r["variety"]) if m.needs_variety(parent) else ""
        lines.append(IndentLine(parent_sku=parent, customer_sku_name=name, variety=variety,
                                lot=m.lot_for(hdr.city, hdr.customer, name) or r["lot"], qty=0.0, price=1.0,
                                remarks=clean_remark(r.get("remarks", "") if hasattr(r, "get") else "")))
    state.set_lines(lines, structural=True)


def to_save(lines: list[IndentLine]) -> list[IndentLine]:
    """New indent: lines left at qty 0 are not saved (21 Nov)."""
    if state.get()["mode"] != "new":
        return lines
    return [x for x in lines if to_number(x.qty) > 0]


def _check(m: Masters) -> list[str]:
    _fill_fixed_varieties(m)
    lines = to_save(state.lines())
    if state.get()["mode"] == "new" and state.lines() and not lines:
        return ["Enter a quantity for at least one item."]
    errors = indents.validate(state.header(), lines, m, check_date=not state.po_fix(),
                              keep_date=state.keep_date(), zero_ok=state.saved_names())
    u = st.session_state.get("user") or {}
    city = state.header().city
    if u.get("role") != "owner_full" and u.get("cities") and \
            city.casefold() not in {c.casefold() for c in u["cities"]}:
        errors.append(f"You can place indents only in {', '.join(u['cities'])}, not {city}.")
    return errors


def _submit(m: Masters, user: User) -> None:
    hdr, lines = state.header(), to_save(state.lines())
    errors = _check(m)
    if errors:
        for e in errors:
            st.error(e)
        return
    with st.spinner("Saving to the Google Sheet…"):
        try:
            indent_id = indents.submit_new(hdr, lines, user.email)
        except SheetError as e:
            state.autosave(force=True)
            st.error(f"Not submitted. {e} Your draft is kept.")
            return
    st.session_state.pop("review_open", None)
    state.clear_after_submit()
    common.flash("success", f"Indent **{indent_id}** submitted (version 1, {len(lines)} items).")
    st.rerun()


def _update(m: Masters, user: User) -> None:
    ind = state.get()
    hdr, lines = state.header(), state.lines()
    errors = _check(m)
    if errors:
        for e in errors:
            st.error(e)
        return
    with st.spinner("Saving the new version…"):
        try:
            new_v, log_ok = indents.submit_update(ind["indent_id"], ind["base_version"], hdr, lines,
                                                  user.email, po_fix=bool(ind.get("po_fix")))
        except SheetError as e:
            state.autosave(force=True)
            st.error(f"Not updated. {e}")
            return
    st.session_state.pop("review_open", None)
    fix = ind.get("po_fix")
    state.clear_after_submit()
    msg = f"Indent **{ind['indent_id']}** updated to version {new_v}."
    if not log_ok:
        msg += " (The change log could not be written; the new version is saved.)"
    if fix:
        # back to the PO upload with what was typed before
        from pages_src import indent_actions
        st.session_state.setdefault("po_prefill", {})[ind["indent_id"]] = fix
        common.flash("success", msg + " Now check the PO again and upload it.")
        st.session_state.pop(indent_actions.SEEN, None)
        st.session_state[indent_actions.KEY] = ("po", ind["indent_id"])
        st.switch_page(common.PAGES["po"])
    common.flash("success", msg)
    st.rerun()


def render(m: Masters, user: User) -> None:
    """24 Nov: the whole item area is a fragment, so typing a qty, picking a variety or editing a line
    reruns only this part, not the page (day / customer / store above stay as they are)."""
    _items_area(m, user)


@st.fragment
def _items_area(m: Masters, user: User) -> None:
    from pages_src.delivery import fmt_slot

    hdr = state.header()
    ind = state.get()
    s = st.session_state
    tc = st.columns([4, 1], vertical_alignment="bottom")
    from core.transfers import point
    tc[0].markdown(f"#### Items for {point(hdr.city, hdr.store, hdr.customer_city)}")   # 5 Dec: '… → PTP Ahmedabad'
    if tc[1].button("↻ Refresh SKUs", key="it_refresh", width="stretch",
                    help="Read the SKU names again from the sheet (new names show at once)"):
        from core import masters
        masters.clear_cache()
        st.rerun()
    st.caption(f"{_fmt_date(hdr.delivery_date)} · {hdr.customer} · {hdr.city}"
               + (f" · {fmt_slot(hdr.expected_time)}" if hdr.expected_time else " · choose the delivery time above"))

    _prefill(m)
    from pages_src import attach
    if not m.has_sku_mapping(hdr.city, hdr.customer):
        st.info(f"No SKU names yet for {hdr.customer} in {hdr.city}. Attach their order (Excel or PDF): "
                "its items are added to All Cux City and the New tab when you submit.")
        attach.render(m, user)
    else:
        attach.render(m, user)
        _add_form(m)

    if state.po_fix():
        _po_fix_banner()
    _lines_table(m)

    st.divider()
    if ind["mode"] == "edit":
        saved_date = state.keep_date() or ""
        fix = state.po_fix()
        cust = state.header().customer
        open_ = indents.can_edit(saved_date, customer=cust) or bool(fix)
        deadline = indents.deadline_text(saved_date, cust)
        changed = state.changed_vs_base()
        c = st.columns([1, 1, 2])
        if c[0].button("Discard changes", width="stretch"):
            s["pending_action"] = "discard"
        miss = variety_missing(m)
        if c[1].button("Update indent", type="primary", disabled=not (changed and open_) or bool(miss),
                       width="stretch"):
            m = _before_check(m)
            errors = _check(m)
            if errors:
                for e in errors:
                    st.error(e)
            else:
                s["review_open"] = True
        if miss:
            c[2].caption(f"🔴 Choose the variety for {len(miss)} item(s) first.")
        elif not open_:
            st.error(f"Editing of {ind['indent_id']} closed at {deadline} (the delivery-day cutoff). "
                     "It can no longer be changed.")
        elif fix:
            c[2].caption("Correcting the indent to match the customer's PO. After **Update indent** "
                         "you go back to the PO upload.")
        elif not changed:
            c[2].caption(f"Nothing changed yet. Editable until {deadline}. Delete on a saved "
                         "item sets its qty to 0.")
        else:
            c[2].caption(f"Editable until {deadline}.")
    else:
        spec_check_box(user)
        c = st.columns([1, 1, 2])
        if c[0].button("Clear form", width="stretch", disabled=not state.has_work()):
            s["pending_action"] = "clear"
        miss = variety_missing(m)
        if miss:
            c[2].caption(f"🔴 Choose the variety for {len(miss)} item(s) first.")
        rmiss = remarks_missing()
        if rmiss and not miss:
            c[2].caption(f"🔴 Type the {REMARK_LABEL} for {len(rmiss)} item(s) first: " + ", ".join(rmiss[:4]))
        if c[1].button("Submit indent", type="primary", width="stretch",
                       disabled=not state.lines() or bool(miss) or bool(rmiss)):
            m = _before_check(m)
            errors = _check(m)
            if errors:
                for e in errors:
                    st.error(e)
            else:
                s["review_open"] = True

    dialogs_only(m, user)
    state.autosave()


def dialogs_only(m: Masters, user: User) -> None:
    """Open whichever item dialog is pending (only one dialog at a time)."""
    s = st.session_state
    if s.get("pending_edit"):
        _edit_item(m)
    elif s.get("pending_remove"):
        _confirm_remove()
    elif s.get("pending_action"):
        _confirm_action()
    elif s.get("review_open"):
        _review(m, user)
