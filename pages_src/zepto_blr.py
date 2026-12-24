"""11 Dec (user, Bangalore · Zepto only): the team's Zepto template (one qty column per Zepto store:
CHOLAPPANAHALLI, YALACHANAYAKANAPURA) makes one indent per store in one go. The facility comes from the
file's top row ('ZEPTO INDENT ( FUSION )') when it is readable, else the one chosen on the page. The spec
is read from the SPEC column; where the file has none it is typed here. Reader: core/zepto_blr.py."""
from __future__ import annotations

import hashlib
from datetime import datetime

import pandas as pd
import streamlit as st

from core import config, indents, new_skus, store_settings, zepto_blr
from core.masters import Masters
from core.models import IndentHeader, IndentLine, clean_remark
from core.sheets import SheetError
from pages_src import common, state
from pages_src.zepto_multi import _txt, learn_picks, match_notes, save_new, spec_notes, tinted, variety_list

KEY = "zb_file"            # session: {"hash", "name", "file": BlrFile}
SPEC, NOTE = "Spec ✎", "Remark ✎"


def applies(hdr: IndentHeader) -> bool:
    city = " ".join(str(hdr.city or "").split()).casefold()
    words = config.get("zepto_template_cities", ["Bangalore"])
    words = [words] if isinstance(words, str) else list(words or [])
    return bool(city) and any(str(w).casefold() in city for w in words) \
        and str(hdr.customer or "").strip().casefold().startswith("zepto")


def active() -> bool:
    return bool(st.session_state.get(KEY))


def _nice(day: str) -> str:
    try:
        return datetime.strptime(day, "%Y-%m-%d").strftime("%a %d %b")
    except ValueError:
        return day


def _drop() -> None:
    st.session_state.pop(KEY, None)
    st.session_state["zb_rev"] = st.session_state.get("zb_rev", 0) + 1


def render(m: Masters, user) -> None:
    """The box on Create indent (Bangalore · Zepto, new indents only)."""
    hdr = state.header()
    if not applies(hdr) or state.get()["mode"] != "new":
        st.session_state.pop(KEY, None)
        return
    with st.container(border=True, key="zb_box"):
        st.markdown("**Zepto indent file (Cholappanahalli / Yalachanayakanapura)** · one indent per store in one go")
        up = st.file_uploader("Zepto indent file (Excel)", type=["xlsx", "xls"],
                              key=f"zb_up_{st.session_state.get('zb_rev', 0)}", label_visibility="collapsed")
        if up is None:
            st.session_state.pop(KEY, None)
            return
        data = up.getvalue()
        h = hashlib.md5(data).hexdigest()
        got = st.session_state.get(KEY)
        if not got or got["hash"] != h:
            f = zepto_blr.read(data)
            if f is None or not f.names:
                st.warning("This is not the Zepto template (item name, one qty column per store, UOM, packsize), "
                           "or it has no quantity. Pick one store above and use Attach the order instead.")
                st.session_state.pop(KEY, None)
                return
            st.session_state[KEY] = got = {"hash": h, "name": up.name, "file": f}
        _table(m, user, hdr, got["file"])


@st.fragment
def _table(m: Masters, user, hdr: IndentHeader, f: zepto_blr.BlrFile) -> None:
    facs = config.facilities(hdr.city)
    read_fac = zepto_blr.facility_of(f.title, facs)
    fac = read_fac or hdr.facility
    stores = [s for s in m.stores_for(hdr.city, hdr.customer)
              if " ".join(s.split()).casefold() not in {" ".join(x.split()).casefold() for x in facs}]
    where = {c: zepto_blr.store_of(c, stores) for c in f.qty}
    used = [c for c in f.qty if sum(f.qty[c]) > 0]
    from pages_src.indent_actions import _item_map
    items = new_skus.read_items(m, hdr.city, hdr.customer, f.lines, [""] * len(f.lines), _item_map(hdr.customer))

    if read_fac:
        st.success(f"Facility: **{fac}** (read from the file's top row: {f.title})", icon=":material/warehouse:")
        if hdr.facility and read_fac != hdr.facility:
            st.warning(f"{hdr.facility} is chosen above, but the file says {read_fac}. "
                       f"These indents are placed from **{read_fac}**.")
    else:
        st.info(f"Facility: **{fac}** (chosen above; the file's top row names no facility)",
                icon=":material/warehouse:")
    st.info(" · ".join(f"{c.title()} → {where[c] or 'no store found'} "
                       f"({sum(1 for q in f.qty[c] if q > 0)} items, {sum(f.qty[c]):g})" for c in used)
            + ". One indent is made for each.", icon=":material/library_add:")
    missing_store = [c for c in used if not where[c]]
    if missing_store:
        st.error(f"No Zepto delivery point in {hdr.city} for {', '.join(missing_store)}. "
                 "Add it with ＋ Add store location above first.")
    day_differs = bool(f.day and hdr.delivery_date and f.day != hdr.delivery_date)

    var_all = variety_list(m, hdr, items)
    match_notes(items, sum(1 for x in f.spec if x))
    spec_notes(items, f.spec)
    base = pd.DataFrame({
        "#": [str(i + 1) for i in range(len(f.names))],
        "In the file": f.lines,
        "Our SKU name ✎": [i.shown or None for i in items],
        "Match": [i.label for i in items],
        **{c: [int(q) if float(q).is_integer() else q for q in f.qty[c]] for c in used},
        "Variety ✎": [i.variety or None for i in items],
        SPEC: f.spec,
        NOTE: f.note,
    })
    rev = st.session_state.get("zb_rev", 0)
    with st.form(f"zb_form_{rev}", border=False):      # a form: typing does not rerun the page
        out = st.data_editor(
            tinted(base, items), hide_index=True, width="stretch", num_rows="fixed", key=f"zb_ed_{rev}",
            height=35 * (len(base) + 1) + 3,
            disabled=["#", "In the file", "Match"] + used,
            column_config={"Our SKU name ✎": st.column_config.SelectboxColumn(
                               options=new_skus.options(m, hdr.city, hdr.customer, items), required=True),
                           "Variety ✎": st.column_config.SelectboxColumn(options=var_all),
                           SPEC: st.column_config.TextColumn(max_chars=60, help="e.g. 100 count, 36C, 16 mm"),
                           NOTE: st.column_config.TextColumn(max_chars=130)})
        no_spec = sum(1 for x in f.spec if not x)
        st.caption((f"Type the missing spec for {no_spec} item(s) in **Spec** (e.g. 100 count, 36C). "
                    if no_spec else "")
                   + "It is saved as 'spec / remark' and goes to every store's indent. "
                     "Nothing is checked or saved until you press Submit.")
        ok_day = True
        if day_differs:
            ok_day = st.checkbox(f"The file is dated {_nice(f.day)}, but the delivery date chosen above is "
                                 f"{_nice(hdr.delivery_date)}. Make the indents for {_nice(hdr.delivery_date)}.",
                                 key=f"zb_day_{rev}")
        n_st = len([c for c in used if where[c]])
        b = st.columns([1.4, 1, 3])
        go = b[0].form_submit_button(f"Submit {n_st} indent{'s' if n_st != 1 else ''}", type="primary",
                                     icon=":material/send:", width="stretch",
                                     disabled=bool(missing_store or not n_st))
        clear = b[1].form_submit_button("Clear file", width="stretch")
    if clear:
        _drop()
        st.rerun()
    if not go:
        return

    errs, per_store = [], {where[c]: [] for c in used if where[c]}
    added: list[dict] = []
    if not ok_day:
        errs.append(f"tick the date line, or change the delivery date above to {_nice(f.day)}")
    for i in range(len(out)):
        sku = new_skus.picked(_txt(out["Our SKU name ✎"].iloc[i]))
        spec = clean_remark(out[SPEC].iloc[i])
        rem = clean_remark(zepto_blr.remark(spec, clean_remark(out[NOTE].iloc[i])))
        var = _txt(out["Variety ✎"].iloc[i])
        if not sku:
            errs.append(f"#{i + 1} {items[i].text}: " + ("choose ＋ New, or the SKU of ours it is"
                                                         if items[i].own else "pick our SKU"))
            continue
        row = new_skus.new_row(m, hdr.city, hdr.customer, sku, items[i], rem)
        if row:
            added.append(row)
        parent = row["Parent SKU"] if row else m.parent_of(hdr.city, hdr.customer, sku)
        if not spec:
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
    heads = {}
    for store, lines in per_store.items():       # the same SKU twice in one store: add it up
        merged: dict[tuple, IndentLine] = {}
        for x in lines:
            k = (x.customer_sku_name.casefold(), x.variety.casefold())
            if k in merged:
                merged[k] = IndentLine(**{**merged[k].to_dict(), "qty": float(merged[k].qty) + float(x.qty)})
            else:
                merged[k] = x
        per_store[store] = list(merged.values())
        when = store_settings.time_for(None, hdr.city, hdr.customer, store) or hdr.expected_time
        if not when:
            errs.append(f"{store}: choose the expected delivery time above")
        heads[store] = IndentHeader(**{**hdr.to_dict(), "store": store, "facility": fac, "expected_time": when})
    if not errs:                                 # check every store first: all or nothing
        try:
            df = indents.read_lines(fresh=True)
        except SheetError as e:
            errs.append(str(e))
            df = None
        m2 = new_skus.with_new(m, hdr.city, hdr.customer, added)
        for store, lines in per_store.items():
            errs += [f"{store}: {x}" for x in indents.validate(heads[store], lines, m2, check_date=True)]
            dup = indents.find_duplicate(df, heads[store]) if df is not None else None
            if dup:
                errs.append(f"{store}: {dup} is already placed from {fac} for {_nice(hdr.delivery_date)} "
                            "(edit that one, or wait until its PO is frozen)")
    if errs:
        st.error("Not submitted. Fix these and press Submit again: " + " · ".join(errs[:12])
                 + (f" … (+{len(errs) - 12} more)" if len(errs) > 12 else ""))
        return
    m = save_new(m, hdr, added, user)
    if m is None:
        return
    learn_picks(hdr.customer, items, [new_skus.picked(_txt(x)) for x in out["Our SKU name ✎"]])
    made, failed = [], []
    with st.spinner("Saving the indents…"):
        for store, lines in per_store.items():
            try:
                made.append(f"**{indents.submit_new(heads[store], lines, user.email)}** {store} "
                            f"({len(lines)} items)")
            except SheetError as e:   # duplicate, cutoff or sheet error: shown
                failed.append(f"{store}: {e}")
    if made:
        common.flash("success", f"Submitted from {fac}: " + " · ".join(made))
    if failed:
        common.flash("error", "Not submitted: " + " · ".join(failed))
    if made and not failed:
        _drop()
        state.clear_after_submit()
    st.rerun()
