"""New trial pages (25 Dec, user): Pre-Production Actual + Production Detail Process from the v3 test page.

Separate from the pages in use (pages_src/prod_actual.py, pages_src/processed2.py), which are not changed: these
save to their own tabs (core/prod_v3.py)."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
from html import escape

import streamlit as st

from core import config, mapping_sheet, masters
from core import prod_actual as pa
from core import processed2 as _p2core
from core import prod_v3 as v3
from core.auth import User
from core.sheets import SheetError, get_backend
from pages_src import common
from pages_src import prod_actual as old

TABLES = [str(i) for i in range(1, 11)]
TYPE_HINT = {
    v3.RETURNS: "Customer packs that came back. Add each customer on its own line. Regrading is entered later in "
                "Production Detail.",
    v3.LEFTOVER: "MT Ready packs made earlier and not sent: e.g. 100 made, 70 went, the 30 left over come back here. "
                 "Same pack, no conversion.",
    v3.VENDOR: "Fresh boxes from the cold room."}

CSS = """<style>
.v3-new {display:inline-block; background:#FFF3C4; color:#7A5B00; border-radius:6px; padding:1px 7px;
  font-size:.72rem; font-weight:800; margin-left:6px; vertical-align:middle;}
.v3-hint {background:#F4F8FE; color:#0C447C; border-radius:10px; padding:8px 12px; font-size:.9rem; margin:6px 0 10px;}
.v3-ban {background:#FFF8E1; border:1px solid #F2D27A; color:#6B4E00; border-radius:10px; padding:8px 12px;
  font-size:.88rem; margin-bottom:10px;}
.v3-sum {border-radius:12px; padding:10px 14px; margin:8px 0;}
.v3-sum .r {display:flex; justify-content:space-between; flex-wrap:wrap; gap:6px; font-weight:700;}
.v3-bar {height:6px; border-radius:3px; background:rgba(0,0,0,.08); margin:6px 0; overflow:hidden;}
.v3-bar div {height:6px; border-radius:3px;}
.v3-note {border-radius:10px; padding:7px 12px; font-size:.9rem; margin:6px 0;}
.v3-chip {display:inline-block; color:#fff; border-radius:999px; padding:3px 12px; font-size:.8rem; font-weight:800;
  margin:10px 0 6px;}
.v3-tag {display:inline-block; border-radius:6px; padding:1px 8px; font-size:.76rem; font-weight:800; margin-right:6px;}
.v3-tn {font-weight:800; color:#0F172A;} .v3-tx {font-size:.85rem; color:#475569;}
.v3-ro {height:40px; border-radius:10px; background:#E6F1FB; color:#0C447C; display:flex; align-items:center;
  padding:0 12px; font-weight:800;}
.v3-l {font-size:.86rem; font-weight:700; color:#475569; margin-bottom:6px;}
.st-key-v3_top [data-testid="stSelectbox"] [role="group"] {background:#1f2329 !important; border-color:#1f2329 !important;
 border-radius:999px !important;}
.st-key-v3_top [data-testid="stSelectbox"] input {color:#fff !important; -webkit-text-fill-color:#fff !important;
 font-weight:700 !important;}
.st-key-v3_top [data-testid="stSelectbox"] svg {fill:#fff !important;}
[class*="st-key-v3c_"] {border:1px solid #E3E8F0; border-radius:14px; padding:10px 12px; background:#fff;}
[class*="st-key-v3c_on_"] {border:2px solid #2563EB;}
.st-key-v3_add button, .st-key-v3_save button, [class*="st-key-v3sub_"] button {background:#1F6B4A !important; border-color:#1F6B4A !important;
 color:#fff !important; font-weight:800;}
.st-key-v3_type button[data-variant="segmented_control"][aria-checked="true"] {background:#1F6B4A !important;
 border-radius:10px !important;
 box-shadow:0 0 0 3px #BFE3CF !important;}
.st-key-v3_type [aria-checked="true"] p {color:#fff !important; font-weight:800 !important;}
.st-key-v3_type [aria-checked="false"] p {color:#CBD5E1 !important;}
/* 26 Dec (user): one line for every label and one height for every box / button, so rows sit level */
.st-key-pa_card .pa-lbl, .st-key-pa_card .v3-l, .st-key-pa_card .pa-l, .st-key-pa_card [data-testid="stWidgetLabel"] {
 height:21px !important; min-height:21px !important; line-height:21px !important; margin:0 0 4px 0 !important;
 font-size:.86rem !important; font-weight:700 !important; color:#475569 !important; padding:0 !important;}
.st-key-pa_card [data-testid="stWidgetLabel"] p {line-height:21px !important;}
.st-key-pa_card [data-testid="stSelectbox"] [role="group"], .st-key-pa_card [data-testid="stNumberInputContainer"],
.st-key-pa_card [data-testid="stTextInputRootElement"], .st-key-pa_card .v3-ro, .st-key-pa_card .pa-ro {
 height:40px !important; min-height:40px !important; border-radius:10px !important; box-sizing:border-box;}
.st-key-pa_card [data-testid="stNumberInputContainer"] input, .st-key-pa_card [data-testid="stTextInputRootElement"] input {
 height:100% !important;}
.st-key-pa_card [class*="st-key-pa_nwrow_"] button:not([data-testid="stSelectbox"] button), .st-key-v3_add button {
 height:40px !important; min-height:40px !important; border-radius:10px !important;}
@media (max-width: 640px) {
 /* 28 Dec (user): the three types side by side on a phone too, as on a laptop */
 .st-key-v3_type [role="radiogroup"], .st-key-v3_type [data-testid="stButtonGroup"] > div {flex-wrap:nowrap !important; width:100% !important;}
 .st-key-v3_type, .st-key-v3_type [data-testid="stButtonGroup"] {width:100% !important;}
 .st-key-v3_type button[data-variant="segmented_control"] {flex:1 1 auto !important; min-width:0 !important; padding:4px 5px !important;
  height:auto !important; min-height:44px !important;}
 .st-key-v3_type button[data-variant="segmented_control"] p {font-size:12.5px !important; line-height:1.2 !important; white-space:normal !important;
  text-align:center;}
 .st-key-pa_card .pa-sec {margin-top:14px !important;}
 .st-key-pa_card .pa-todo {display:block; border-radius:12px;}
 .st-key-v3_top [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important;}
 .st-key-v3_top [data-testid="stHorizontalBlock"] > div {min-width:calc(50% - .5rem) !important; flex:1 1 calc(50% - .5rem) !important;}
}
</style>"""

TAG_COL = {v3.RETURNS: ("#FDE7E9", "#9F1239"), v3.LEFTOVER: ("#EDE9FE", "#5B21B6"), v3.VENDOR: ("#E6F1FB", "#0C447C")}
SUM_COL = {"empty": ("#F3F4F6", "#6B7280"), "low": ("#FAEEDA", "#854F0B"), "ok": ("#E3F4E8", "#1C6B49"),
           "over": ("#FCEBEB", "#A32D2D")}


def _tag(stock: str) -> str:
    bg, fg = TAG_COL.get(stock, ("#eee", "#333"))
    return f"<span class='v3-tag' style='background:{bg};color:{fg}'>{v3.SHORT.get(stock, stock)}</span>"


def _many(bw: str) -> str:
    return "boxes" if bw == "box" else f"{bw}s"


def _top(prefix: str, user: User, m, all_fac: bool):
    """Date · Dispatch City · Facility, dark, side by side."""
    with st.container(key="v3_top"):
        c = st.columns(3)
    today = config.now_ist().date()
    opts = [today + timedelta(days=d) for d in range(1, -15, -1)]
    cur = st.session_state.get(f"{prefix}_day") or today
    if cur not in opts:
        st.session_state.pop(f"{prefix}_day", None)
        cur = today
    day = c[0].selectbox("Date", opts, key=f"{prefix}_day", index=opts.index(cur),
                         format_func=lambda d: d.strftime("%a %d %b %Y"))
    cities = [x for x in m.cities() if user.sees_all_cities or user.in_my_cities(x)]
    if not cities:
        return day, "", ""
    if st.session_state.get(f"{prefix}_city") not in cities:
        st.session_state[f"{prefix}_city"] = next((x for x in cities if "bangalore" in x.casefold()), cities[0])
    city = c[1].selectbox("Dispatch City", cities, key=f"{prefix}_city")
    facs = old._facilities(city)
    fac = ""
    if facs and all_fac:
        opts_f = ["All"] + facs
        k = f"{prefix}_fac_{pa.pkey(city)}"
        if st.session_state.get(k) not in opts_f:
            st.session_state.pop(k, None)
        fac = c[2].selectbox("Facility", opts_f, key=k, index=0, placeholder="Choose…") or ""
        if fac == "All":
            fac = ""
    return day, city, fac


# ============================================ Pre-Production Actual (new) ====================================
def render_entry(user: User) -> None:
    common.show_flash()
    st.markdown("\n".join((old.CSS, CSS)), unsafe_allow_html=True)
    st.markdown("### Inventory Taken (Pre Prod)")
    try:
        m = masters.load_masters()
        lines = v3.read_lines()
        saved_old = pa.read()
        brand_tab = pa.read_brands()
        exec_tab = pa.read_executives()
        _, parent_tab = mapping_sheet.load()
    except SheetError as e:
        common.sheet_error(e, "Could not load the masters.")
        return
    _entry_body(user, m, lines, saved_old, brand_tab, exec_tab, parent_tab)


@st.fragment
def _entry_body(user: User, m, lines, saved_old, brand_tab, exec_tab, parent_tab) -> None:
    day, city, fac = _top("v3e", user, m, all_fac=False)
    if not city:
        st.info("No city on your access.")
        return
    facs = old._facilities(city)
    if facs:    # 25 Dec (user): clickable facility pills above "1 · Type", like Create indent
        k = f"v3e_fac_{pa.pkey(city)}"
        if st.session_state.get(k) not in facs:
            st.session_state.pop(k, None)
        fac = st.pills("Dispatch Facility", facs, key=k) or ""
    mine = v3.day_lines(lines, day.isoformat(), city) + _just_added(day.isoformat(), city, lines)
    here = [r for r in mine if not fac or v3._t(r.get("facility")) == fac]

    def label(t):
        n = sum(1 for r in here if v3._t(r.get("stock_type")) == t)
        return f"{t} · ✓ {n}" if n else t
    st.markdown(old._sec(1, "Type"), unsafe_allow_html=True)
    if st.session_state.get("v3e_type") not in v3.TYPES:
        st.session_state["v3e_type"] = v3.TYPES[0]
    with st.container(key="v3_type"):         # 25 Dec (user): the chosen type stands out
        stock = st.segmented_control("Type", v3.TYPES, key="v3e_type", format_func=label,
                                     label_visibility="collapsed") or v3.TYPES[0]
    st.markdown(f"<div class='v3-hint'>{TYPE_HINT[stock]}</div>", unsafe_allow_html=True)
    just = st.session_state.pop("v3e_just", None)
    if just:
        with st.container(key="pa_next"):
            st.markdown(f"<div class='pa-next'>✓ Added: {just}<br><b>Pick the next fruit.</b></div>",
                        unsafe_allow_html=True)

    sku = m.sku[m.sku["City"] == city]
    hide = {str(x).casefold() for x in (config.get("preprod_hidden_fruits", ["Garlic"]) or [])}   # 25 Dec (user)
    parents = sorted({str(p).strip() for p in sku["Parent SKU"] if str(p).strip()
                      and str(p).strip().casefold() not in hide}, key=str.casefold)
    st.markdown(old._sec(2, "Fruit"), unsafe_allow_html=True)
    fk = f"v3e_fruit_{st.session_state.get('v3e_n', 0)}"
    with st.container(key="pa_fruits"):
        parent = st.pills("Fruit", parents, key=fk, label_visibility="collapsed")
    if parent:
        if stock == v3.VENDOR:
            _vendor_card(parent, city, fac, facs, day, parent_tab, saved_old, brand_tab, exec_tab, user)
        else:
            _pack_card(parent, stock, city, fac, facs, day, m, exec_tab, user)
    else:
        st.caption("Pick a fruit.")
    _saved(here, day, city, fac, user)
    _earlier_taken(saved_old, day, city)


def _just_added(day: str, city: str, lines: pd.DataFrame) -> list[dict]:
    """Lines added in this session that the cached read does not have yet."""
    have = set(lines["entry_id"].astype(str)) if lines is not None and "entry_id" in lines.columns else set()
    return [r for r in st.session_state.get("v3e_added", [])
            if r["entry_id"] not in have and r["production_date"] == day and r["city"] == city]


def _people(city: str, exec_tab, key: str, k: str) -> str:
    return old._exec_box(city, pa.executives(exec_tab, city), key, k)


def _head(parent: str, what: str, city: str, fac: str, day, colour: str = "") -> None:
    st.markdown(f"<div class='pa-hd' style='{colour}'>{parent} · {what}<span>{city}{' · ' + fac if fac else ''} · "
                f"{day.strftime('%d/%m/%Y')}</span></div>", unsafe_allow_html=True)


def _customer_box(city: str, fac: str, m) -> str:
    """28 Dec (user): whose return it is: a dropdown of the city's customers that can be typed in to search. No new name
    here: the list is the one of Create indent, so a customer added to the city shows by itself. The choice stays for
    the next fruit, as one customer often sends back several."""
    key = f"v3e_cust_{pa.pkey(city)}"
    opts = config.facility_customers(fac) or m.customers(city)
    s, last = st.session_state, f"{key}_last"      # the box is gone while no fruit is open, and its value with it
    if key not in s and s.get(last):
        s[key] = s[last]
    if s.get(key) not in opts:
        s.pop(key, None)
    c = st.columns([2, 1, 1])
    s[last] = c[0].selectbox("Customer", sorted(opts, key=str.casefold), index=None, key=key,
                             placeholder="Choose or type to search") or ""
    return s[last]


def _pack_card(parent, stock, city, fac, facs, day, m, exec_tab, user) -> None:
    k = f"v3p_{pa.pkey(parent)}_{'r' if stock == v3.RETURNS else 'm'}"
    packs = v3.customer_packs(m.sku, city, parent)
    if packs and not v3.punnet_fruit(parent):          # 25 Dec (user): a box / tray can be the customer's pack too
        packs = packs + [v3.box_pack(parent)]
    with st.container(key="pa_card"):
        _head(parent, stock, city, fac, day, "background:#FDF2F4;color:#9F1239" if stock == v3.RETURNS
              else "background:#F5F3FF;color:#5B21B6")
        ret, cust = stock == v3.RETURNS, ""
        if ret:                                # 28 Dec (user): whose return it is, first
            st.markdown(old._sec(3, "Customer name"), unsafe_allow_html=True)
            cust = _customer_box(city, fac, m)
        st.markdown(old._sec(3 + ret, "Customer pack"), unsafe_allow_html=True)
        if not packs:
            st.info(f"No customer SKUs for {parent} in {city}, so there are no packs to choose.")
            return
        pack = st.pills("Customer pack", packs, key=f"{k}_pack", label_visibility="collapsed")
        u, q = v3.pack_info(pack) if pack else ("", 0)
        st.markdown(old._sec(4 + ret, "How many came back" if stock == v3.RETURNS else "How many are left over"),
                    unsafe_allow_html=True)
        by = "packs"
        n = lots = lot_kg = per_lot = None
        if not pack:
            st.caption("Pick the customer pack first.")
        elif u == "box":                    # 25 Dec (user): the customer's pack is a whole box / tray
            bw = "tray" if pack == "1Tray" else "box"
            c = st.columns(3)
            n = c[0].number_input(f"No. of {_many(bw)}", min_value=0, step=1, value=None, key=f"{k}_n",
                                  placeholder=_many(bw))
            if v3.box_unit(parent) == "pcs":
                per_lot = c[1].number_input(f"Pcs per {bw}", min_value=0, step=1, value=None, key=f"{k}_perlot",
                                            placeholder="pcs")
                word = "pcs"
            else:
                lot_kg = c[1].number_input(f"Kg per {bw}", min_value=0.0, step=0.5, value=None, format="%g",
                                           key=f"{k}_lotkg", placeholder="kg")
                word = "kg"
            tot = (n or 0) * ((per_lot if word == "pcs" else lot_kg) or 0)
            c[2].markdown(f"<div class='v3-l'>= {word}</div><div class='v3-ro'>"
                          f"{f'{tot:,.4g} {word}' if tot else '–'}</div>", unsafe_allow_html=True)
        else:                               # 25 Dec (user): customer packs only; boxes come in as 1Box / 1Tray
            c = st.columns(3)
            n = c[0].number_input("No. of customer packs", min_value=0, step=1, value=None, key=f"{k}_n",
                                  placeholder="Packs")
            per = f"{q:g} kg" if u == "kg" else f"{q:g} punnet{'s' if q != 1 else ''}" if u == "punnet" else f"{q:g} pcs"
            c[1].markdown(f"<div class='v3-l'>{'Kg / pack' if u == 'kg' else 'Per pack'}</div>"
                          f"<div class='v3-ro'>{per}</div>", unsafe_allow_html=True)
            tot = (n or 0) * (q or 1)
            c[2].markdown(f"<div class='v3-l'>= {v3.UNIT_WORD[u]}</div><div class='v3-ro'>"
                          f"{f'{tot:,.4g} {v3.UNIT_WORD[u]}' if tot else '–'}</div>", unsafe_allow_html=True)
        st.markdown(old._sec(5 + ret, "Assign to grading executive"), unsafe_allow_html=True)
        c = st.columns([2, 1, 1])
        with c[0]:
            person = _people(city, exec_tab, f"pa_ex_{pa.pkey(city)}", k)
        table = c[1].selectbox("Table number", TABLES, index=None, placeholder="Choose…", key=f"{k}_t")
        entry = {"production_date": day.isoformat(), "city": city, "facility": fac, "stock_type": stock,
                 "parent_sku": parent, "customer": cust, "cux_pack": pack or "", "count_by": by,
                 "cux_packs": n or "", "boxes_moved": lots or "", "box_kg": lot_kg or "",
                 "pcs_per_box": (per_lot or "") if (by == "vendor_lots" and u != "kg") or u == "box" else "",
                 "executive": person, "table_no": table or ""}
        _add_foot(entry, facs, k, user, [f"{k}_n", f"{k}_lots", f"{k}_t", f"{k}_pack"])


def _vendor_card(parent, city, fac, facs, day, parent_tab, saved_old, brand_tab, exec_tab, user) -> None:
    opts = pa.option_rows(parent, parent_tab, saved_old, brand_tab)
    k = f"v3v_{pa.pkey(parent)}"
    with st.container(key="pa_card"):
        _head(parent, "new lot on table", city, fac, day)
        bw = "tray" if v3.box_pack(parent) == "1Tray" else "box"     # 25 Dec: trays only Avocado / Blueberry
        Bw = bw.title()
        st.markdown(old._sec(3, f"Number of {_many(bw)}"), unsafe_allow_html=True)
        c = st.columns(4)
        boxes = c[0].number_input(f"Number of {_many(bw)}", min_value=0.0, step=1.0, value=None, format="%g", key=f"{k}_n",
                                  placeholder=_many(bw).title())
        st.markdown(old._sec(4, "Origin, variety, spec, brand"), unsafe_allow_html=True)
        r = st.columns(4)
        with r[0]:
            origin = old._pick("Origin", pa.choices(opts, "origin"), f"{k}_o")
        with r[1]:
            variety = old._pick("Variety", pa.choices(opts, "variety", origin=origin), f"{k}_v")
        with r[2]:
            sw = pa.size_weights(opts, origin=origin, variety=variety)
            size = old._pick("Spec size", list(sw), f"{k}_s", blank=False)
        with r[3]:
            brand = old._brand_box(pa.brands(opts, origin, variety, size), f"{k}_b",
                                   " · ".join(x for x in (parent, origin) if x))
        _, pcs0 = pa.defaults(opts, origin=origin, variety=variety, size=size) if size else (None, None)
        weights = pa.box_weights(opts, origin=origin, variety=variety, size=size) if size else []
        st.markdown(old._sec(5, f"Weight of the {bw}"), unsafe_allow_html=True)
        r2 = st.columns(2)
        wk = f"{k}_w_{origin}_{variety}_{size}"
        if len(weights) > 1:
            w = r2[0].selectbox(f"{Bw} kg", weights, index=None, placeholder=f"Choose the {bw} weight", key=wk,
                                format_func=lambda x: f"{float(x):g} kg", accept_new_options=True)
        else:
            w = r2[0].number_input(f"{Bw} kg", min_value=0.0, step=0.5, format="%g", key=wk,
                                   value=float(weights[0]) if weights else None, placeholder=f"{Bw} weight in kg")
        box_kg = v3.num(w)
        pcs = int(pcs0 or 0)
        if pcs or not size:
            old._locked(r2[1], f"Pcs/{bw}", pcs, "pcs", size)
        elif pa.pkey(parent) in old.pr_piece_only():
            d = old.pr_default_pcs(parent)
            pcs = int(r2[1].number_input(f"Pcs/{bw}", min_value=0, step=1, value=int(d) if d else None,
                                         key=f"{k}_pcs_{origin}_{variety}_{size}", placeholder=f"Pieces in a {bw}") or 0)
        elif v3.sold_in_pieces(parent):     # 26 Dec: Mandarin 55mm ...: 1PC / 2PC packs need the count
            pcs = int(r2[1].number_input(f"Pcs/{bw} (needed for PC packs)", min_value=0, step=1,
                                         value=v3.origin_pcs(parent, origin),      # 26 Dec: China Mandarin 100
                                         key=f"{k}_pcs_{origin}_{variety}_{size}",
                                         placeholder=f"Pieces in a {bw}") or 0)
        else:
            r2[1].markdown(f"<div class='pa-l'>Pcs/{bw}</div><div class='pa-ro'>Kg only</div>", unsafe_allow_html=True)
        st.markdown(old._sec(6, f"Assign {bw} to grading executive"), unsafe_allow_html=True)
        c = st.columns([2, 1, 1])
        with c[0]:
            person = _people(city, exec_tab, f"pa_ex_{pa.pkey(city)}", k)
        table = c[1].selectbox("Table number", TABLES, index=None, placeholder="Choose…", key=f"{k}_t")
        if boxes and box_kg:
            st.markdown(f"<div class='pa-sub'>= {boxes * box_kg:g} kg on table {table or '?'}"
                        f"{f' · {pcs * boxes:g} pcs' if pcs else ''}</div>", unsafe_allow_html=True)
        entry = {"production_date": day.isoformat(), "city": city, "facility": fac, "stock_type": v3.VENDOR,
                 "parent_sku": parent, "origin": origin, "variety": variety, "brand": brand, "size": size,
                 "box_kg": box_kg or "", "pcs_per_box": pcs or "", "boxes_moved": boxes or "",
                 "executive": person, "table_no": table or ""}
        _add_foot(entry, facs, k, user, [f"{k}_n", f"{k}_t"])


def _add_foot(entry: dict, facs, k: str, user: User, clear: list[str]) -> None:
    missing = v3.errors(entry, facs)
    foot = st.container(key="pa_foot")
    f1, f2 = foot.columns([2, 1], vertical_alignment="center")
    if missing:
        f1.markdown(f"<span class='pa-todo'>Still to fill: {', '.join(missing)}</span>", unsafe_allow_html=True)
    with f2.container(key="v3_add"):
        go = st.button("＋ Add", key=f"{k}_add", width="stretch")
    if go:
        if missing:
            st.toast("Still to fill: " + ", ".join(missing), icon="⚠️")
            return
        try:
            row = v3.add_line(get_backend(), entry, user.email)
        except SheetError as e:
            st.error(f"Not saved: {e}")
            return
        st.session_state.setdefault("v3e_added", []).append(row)
        for x in clear:
            st.session_state.pop(x, None)
        st.session_state["v3e_n"] = st.session_state.get("v3e_n", 0) + 1
        st.session_state["v3e_just"] = v3.describe(row)
        st.rerun(scope="fragment")


SAVED_CSS = """<style>
.st-key-v3s {border:1px solid #cfd8c4; border-radius:12px; overflow:hidden; gap:0 !important; background:#fff;
 box-shadow:0 1px 3px rgba(31,107,74,.10);}
.st-key-v3s [data-testid="stHorizontalBlock"] {gap:0 !important; align-items:stretch !important;}
.st-key-v3s [data-testid="stVerticalBlock"] {gap:0 !important;}
.st-key-v3s [data-testid="stColumn"] {padding:0 7px; min-width:0 !important; border-left:1px solid #e9ece4; display:flex;
 flex-direction:column; justify-content:center; min-height:50px;}
.st-key-v3s [data-testid="stColumn"]:first-child {border-left:0;}
.st-key-v3s [data-testid="stMarkdownContainer"] {margin:0 !important;} .st-key-v3s [data-testid="stMarkdownContainer"] p {margin:0;}
.st-key-v3s_head {background:#EAF3DE;} .st-key-v3s_head [data-testid="stColumn"] {border-left-color:#cfd8c4; min-height:46px; padding-top:7px; padding-bottom:7px;}
.v3s-h {color:#27500A; font-weight:600; font-size:.88rem; line-height:1.2;} .v3s-h.e {color:#7A5B00;}
[class*="st-key-v3s_row_"] {border-top:1px solid #e9ece4;} [class*="st-key-v3s_row_"]:hover {background:#FAFCF7;}
[class*="st-key-v3s_row_ask"] {background:#FFF5F5 !important;}
.v3s-c {font-size:.88rem; color:#1f1f1f; line-height:1.25; overflow-wrap:anywhere;} .v3s-c.b {font-weight:700;} .v3s-c.m {color:#a9ada5;}
.v3s-c.s {font-size:.8rem; color:#5f6b64; margin-top:1px;} .v3s-c.n {color:#1F6B4A; font-weight:800;}
.v3s-c.r {color:#A32D2D; font-weight:700;} .v3s-c .v3-tag {margin:0; white-space:nowrap;} .v3s-l {display:none;}
.st-key-v3s [data-testid="stNumberInputContainer"] {background:#FFF8DC !important; border:1px solid #E8C95A !important;
 border-radius:8px !important; height:36px !important; min-height:36px !important;}
.st-key-v3s [data-testid="stNumberInputContainer"] input {background:#FFF8DC !important; font-weight:700; text-align:center;}
.st-key-v3s [data-testid="stNumberInputContainer"] button, .st-key-v3s [data-testid="InputInstructions"] {display:none !important;}
.st-key-v3s [data-testid="stNumberInputContainer"]:focus-within {box-shadow:0 0 0 3px #FBEFC0; border-color:#C99A17 !important;}
[class*="st-key-v3s_del_"] button {background:#FDECEC !important; border:1px solid #E8A0A0 !important; color:#A32D2D !important;
 border-radius:8px !important; min-height:36px !important; height:36px !important; padding:0 6px !important; white-space:nowrap;}
[class*="st-key-v3s_yes_"] button {background:#A32D2D !important; border-color:#A32D2D !important; color:#fff !important;}
[class*="st-key-v3s_yes_"] button, [class*="st-key-v3s_no_"] button {border-radius:8px !important; min-height:30px !important;
 height:30px !important; padding:0 6px !important; margin:2px 0; white-space:nowrap;}
.st-key-v3_save button, .st-key-v3e_undo button {height:40px !important; min-height:40px !important; border-radius:10px !important;}
.v3s-key {display:inline-block; width:14px; height:14px; border-radius:4px; background:#FFF8DC; border:1px solid #E8C95A;
 vertical-align:-2px; margin-right:5px;}
@media (max-width:640px) {
 .st-key-v3s {border:0; box-shadow:none; border-radius:0; overflow:visible; gap:.7rem !important;} .st-key-v3s_head {display:none !important;}
 [class*="st-key-v3s_row_"] {border:1px solid #cfd8c4; border-radius:14px; padding:.7rem .8rem .8rem;}
 .st-key-v3s [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important; gap:.5rem 0 !important;}
 .st-key-v3s [data-testid="stColumn"] {border:0; padding:0; min-height:0; flex:0 0 33.33% !important; width:33.33% !important;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(1) {display:none;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(2) {flex-basis:32% !important; width:32% !important;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(3) {flex-basis:68% !important; width:68% !important;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(4) {flex-basis:100% !important; width:100% !important;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(10) {flex-basis:33.33% !important; width:33.33% !important; justify-content:flex-start;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(11) {flex-basis:66% !important; width:66% !important; justify-content:flex-start;}
 .st-key-v3s [data-testid="stColumn"]:nth-child(12) {flex-basis:100% !important; width:100% !important;}
 .st-key-v3s [data-testid="stColumn"]:has(.v3s-c.nc) {display:none;}
 .v3s-l {display:block; font-size:.74rem; color:#6b756f; margin-bottom:2px;}
 .st-key-v3s [data-testid="stNumberInputContainer"] {margin-right:.6rem;}
}
</style>"""


def _saved(rows: list[dict], day, city: str, fac: str, user: User) -> None:
    """28 Dec (user): the day's list drawn like the Production sheet (green head); the only box to type in is yellow, as
    on Create indent; Delete = a red button per line, asked once because the line is already saved."""
    st.markdown(SAVED_CSS, unsafe_allow_html=True)
    st.markdown(f"#### {day.strftime('%d/%b/%y')} - Total Production Items Taken · {len(rows)}"
                f"{' · ' + fac if fac else ''}")
    if not rows:
        st.caption("Nothing added yet for this day.")
        return
    order = {t: i for i, t in enumerate(v3.TYPES)}
    rows = sorted(rows, key=lambda r: (order.get(v3._t(r.get("stock_type")), 9), str(r.get("saved_at") or "")))
    st.markdown("<div class='pa-sub'><span class='v3s-key'></span>Yellow = type here: full boxes that went back "
                "untouched. Net boxes and kg follow.</div>", unsafe_allow_html=True)
    s = st.session_state
    nonce, ask = s.get("v3e_saved_n", 0), s.get("v3e_ask", "")
    w = [.35, 1.05, .95, 1.7, 1.6, .65, .95, .6, 1.2, 1.05, 1.45, 1.2]
    heads = ["#", "Type", "Customer", "Item", "Facility", "Boxes taken", "Returned full boxes ✏️", "Net boxes", "Qty",
             "Executive · table", "Entered by", "Delete"]
    changes: dict[str, dict] = {}
    bad: list[int] = []

    def cell(col, text, css="", label="", sub=""):
        col.markdown(f"<div class='v3s-l'>{label}</div><div class='v3s-c {css}'>{text}</div>"
                     + (f"<div class='v3s-c s'>{sub}</div>" if sub else ""), unsafe_allow_html=True)

    with st.container(key="v3s"):
        with st.container(key="v3s_head"):
            for col, h in zip(st.columns(w, vertical_alignment="center"), heads):
                col.markdown(f"<div class='v3s-h{' e' if '✏️' in h else ''}'>{h}</div>", unsafe_allow_html=True)
        for i, r in enumerate(rows, start=1):
            eid, stock = v3._t(r.get("entry_id")), v3._t(r.get("stock_type"))
            vendor = stock == v3.VENDOR
            c = st.container(key=f"v3s_row_{'ask_' if eid == ask else ''}{i}").columns(w, vertical_alignment="center")
            cell(c[0], i, "m")
            cell(c[1], _tag(stock))
            cust = v3._t(r.get("customer")) if stock == v3.RETURNS else ""      # 28 Dec (user): only a return has one
            cell(c[2], escape(cust) or "–", "b" if cust else "m nc", "Customer")
            what = " · ".join(x for x in (v3._t(r.get("origin")), v3._t(r.get("variety")), v3._t(r.get("size")),
                                          v3._t(r.get("brand"))) if x) if vendor else f"{v3._t(r.get('cux_pack'))} packs"
            cell(c[3], escape(v3._t(r.get("parent_sku"))), "b", "", escape(what))
            cell(c[4], escape(v3._t(r.get("facility"))), "", "Facility")
            if vendor:
                taken, had = v3.num(r.get("boxes_moved")), v3.num(r.get("returned_boxes"))
                cell(c[5], f"{taken:g}", "b", "Boxes taken")
                c[6].markdown("<div class='v3s-l'>Returned full ✏️</div>", unsafe_allow_html=True)
                k = f"v3s_rb_{nonce}_{eid}_{had:g}"      # a value saved by someone else = a fresh box, never an old one
                if k not in s:
                    s[k] = int(had) or None              # set here (not value=) so that emptying the box means 0
                back = c[6].number_input("Returned full boxes", min_value=0, step=1,
                                         placeholder="0", value=None, key=k, label_visibility="collapsed") or 0
                if back > taken:
                    bad.append(i)
                    c[6].markdown(f"<div class='v3s-c s r'>Only {taken:g} taken</div>", unsafe_allow_html=True)
                    back = had
                net = taken - back
                if back != had:
                    changes[eid] = {"returned_boxes": back}
                cell(c[7], f"{net:g}", "n" if back else "b", "Net boxes")
                cell(c[8], f"{net * v3.num(r.get('box_kg')):,.4g} kg", "n" if back else "", "Qty")
            else:
                cell(c[5], "–", "m", "Boxes taken")
                cell(c[6], "–", "m", "Returned full")
                cell(c[7], "–", "m", "Net boxes")
                cell(c[8], escape(v3.describe(r).split(" · ", 2)[-1]), "", "Qty")
            cell(c[9], escape(v3._t(r.get("executive"))), "", "Executive · table", f"Table {escape(v3._t(r.get('table_no')))}")
            by, at = v3.stamp_text(r.get("saved_at"), r.get("saved_by"))       # 28 Dec (user): who entered / edited it here
            by2, at2 = v3.stamp_text(r.get("changed_at"), r.get("changed_by"))
            cell(c[10], escape(by) or "–", "", "Entered by", escape(at) + (f"<br>Edited: {escape(by2)}<br>{escape(at2)}" if at2 else ""))
            if eid != ask:
                if c[11].button("🗑 Delete", key=f"v3s_del_{nonce}_{eid}", width="stretch"):
                    s["v3e_ask"] = eid
                    st.rerun(scope="fragment")
            else:
                if c[11].button("Yes, delete", key=f"v3s_yes_{nonce}_{eid}", width="stretch"):
                    try:
                        v3.change_lines(get_backend(), {eid: {"deleted": "yes"}}, user.email)
                    except SheetError as e:
                        st.error(f"Not deleted: {e}")
                        return
                    s["v3e_added"] = [x for x in s.get("v3e_added", []) if x["entry_id"] != eid]
                    s["v3e_ask"] = ""
                    st.rerun()
                if c[11].button("Keep", key=f"v3s_no_{nonce}_{eid}", width="stretch"):
                    s["v3e_ask"] = ""
                    st.rerun(scope="fragment")
    if bad:
        st.warning(f"No {', '.join(map(str, bad))}: returned boxes can't be more than the boxes taken.")
    if changes or bad:
        c = st.columns([1.2, 1, 3])
        with c[0].container(key="v3_save"):      # not "v3_add": that key is the open fruit's Add button
            save = st.button(f"Save changes · {len(changes)}", key="v3e_save", width="stretch", disabled=bool(bad))
        if save:
            try:
                v3.change_lines(get_backend(), changes, user.email)
            except SheetError as e:
                st.error(f"Not saved: {e}")
                return
            s["v3e_saved_n"] = nonce + 1
            st.rerun()
        if c[1].button("Undo", key="v3e_undo", width="stretch"):
            s["v3e_saved_n"] = nonce + 1
            st.rerun()


# ======================================== Production Detail Process (new) ====================================
def render_process(user: User) -> None:
    common.show_flash()
    from pages_src import processed2 as _p2     # 25 Dec (user): the same look as Production Detail Process
    st.markdown("\n".join((old.CSS, _p2.CSS, CSS)), unsafe_allow_html=True)
    st.markdown("### Production Detail")
    try:
        m = masters.load_masters()
        lines = v3.read_lines()
        saved = v3.latest(v3.read_process())
        old_lots, old_saved = pa.read(), _p2core.read()     # 26 Dec (user): the earlier pages' entries too
    except SheetError as e:
        common.sheet_error(e, "Could not load.")
        return
    _process_body(user, m, lines, saved, old_lots, old_saved)


@st.fragment
def _process_body(user: User, m, lines, saved: dict, old_lots=None, old_saved=None) -> None:
    day, city, fac = _top("v3p", user, m, all_fac=True)
    if not city:
        return
    rows = v3.day_lines(lines, day.isoformat(), city, fac)
    earlier = earlier_process(old_lots, old_saved, day.isoformat(), city)
    if not rows:
        if earlier.empty:
            st.info("No lines for this day yet. Add them on **Inventory Taken (Pre Prod)** first.")
        _earlier_process(earlier, day)
        return
    _process_cards(user, m, rows, saved)
    _process_table(rows, day, fac)
    _earlier_process(earlier, day)


def _process_cards(user: User, m, rows: list[dict], saved: dict) -> None:
    box = st.session_state.setdefault("v3p_data", {})
    for r in rows:
        eid = v3._t(r.get("entry_id"))
        if eid not in box:
            s = saved.get(eid) or {}
            box[eid] = {"detail": dict(s.get("detail") or {}), "comment": s.get("comment", ""),
                        "status": s.get("status", "new")}

    def rank(r):         # by what is SAVED, so an open card does not jump while typing
        st_ = box[v3._t(r.get("entry_id"))]["status"]
        return 2 if st_ == "submitted" else 1 if st_ == "draft" else 0

    def cnt(t):
        return sum(1 for r in rows if v3._t(r.get("stock_type")) == t)
    kinds = ["All"] + [t for t in v3.TYPES if cnt(t)]
    if st.session_state.get("v3p_kind") not in kinds:
        st.session_state["v3p_kind"] = "All"
    kind = st.pills("Type", kinds, key="v3p_kind",
                    format_func=lambda t: f"All · {len(rows)}" if t == "All" else f"{v3.SHORT[t]} · {cnt(t)}") or "All"
    pick = [r for r in rows if kind == "All" or v3._t(r.get("stock_type")) == kind]
    names = ["All"] + list(dict.fromkeys(v3._t(r.get("executive")) or "—" for r in pick))
    if st.session_state.get("v3p_ex") not in names:
        st.session_state["v3p_ex"] = "All"
    ex = st.pills("Executive", names, key="v3p_ex") or "All"
    pick = [r for r in pick if ex == "All" or (v3._t(r.get("executive")) or "—") == ex]
    st.caption("Open lots first; submitted last. Open a lot to enter what came out of it.")
    order = {t: i for i, t in enumerate(v3.TYPES)}
    pick.sort(key=lambda r: (rank(r), order.get(v3._t(r.get("stock_type")), 9),
                             v3._t(r.get("table_no")).zfill(3)))
    cur = st.session_state.get("v3p_open")
    for r in pick:
        eid = v3._t(r.get("entry_id"))
        e = box[eid]
        stock = v3._t(r.get("stock_type"))
        on = cur == eid
        stt, col = (("Not started", "background:#F1F5F9;color:#475569"),
                    ("In process", "background:#FAEEDA;color:#633806"),
                    ("Submitted", "background:#EAF3DE;color:#27500A"))[rank(r)]
        with st.container(key=f"v3c_{'on' if on else 'off'}_{eid}"):
            c = st.columns([5, 1.3, 1], vertical_alignment="center")
            c[0].markdown(f"<div class='v3-tn'>{_tag(stock)}{_title(r)}</div><div class='v3-tx'>{_meta(r)}</div>",
                          unsafe_allow_html=True)
            c[1].markdown(f"<span class='v3-tag' style='{col}'>{stt}</span>", unsafe_allow_html=True)
            if c[2].button("▲ Close" if on else ("✎ Edit" if e["status"] == "submitted" else "▼ Open"),
                           key=f"v3p_tog_{eid}", width="stretch"):
                st.session_state["v3p_open"] = None if on else eid
                st.rerun(scope="fragment")
            if on:
                if stock == v3.VENDOR:
                    _vendor_body(r, e, eid, m, user)
                else:
                    _pack_body(r, e, eid, m)
                _sum_and_buttons(r, e, eid, user)


TABLE_CSS = """<style>
.v3t-w {border:1px solid #cfd8c4; border-radius:12px; overflow-x:auto; background:#fff; box-shadow:0 1px 3px rgba(31,107,74,.10);}
.v3t {border-collapse:collapse; width:100%; font-size:.88rem; color:#1f1f1f; margin:0 !important;}
.v3t th, .v3t td {border:0 !important; border-left:1px solid #e9ece4 !important; padding:7px 8px !important; text-align:center;
 vertical-align:middle; line-height:1.25;}
.v3t th:first-child, .v3t td:first-child {border-left:0 !important;} .v3t tr > .g {border-left:2px solid #cfd8c4 !important;}
.v3t thead th {background:#EAF3DE; color:#27500A !important; font-weight:600;} .v3t thead tr:nth-child(2) th {font-size:.8rem;
 border-top:1px solid #cfd8c4 !important;}
.v3t tbody tr {border-top:1px solid #e9ece4;} .v3t tbody tr:hover {background:#FAFCF7;}
.v3t .nw {white-space:nowrap;} .v3t tbody td:nth-child(3) {min-width:132px;} .v3t td, .v3t th {padding-left:6px !important; padding-right:6px !important;} .v3t .l {text-align:left;} .v3t .z {color:#a9ada5;} .v3t b {font-weight:700;} .v3t small {color:#5f6b64; font-size:.8rem; display:block;}
.v3t .v3-tag {margin:0; white-space:nowrap;}
.v3t-p {display:none;}
@media (max-width:640px) {
 [class*="st-key-p2add_"] {margin-top:12px;}
 .v3t-w {display:none;} .v3t-p {display:block;}
 .v3t-c {border:1px solid #cfd8c4; border-radius:14px; background:#fff; margin-bottom:.7rem; overflow:hidden; color:#1f1f1f;}
 .v3t-c .hd {background:#EAF3DE; padding:.55rem .8rem; display:flex; justify-content:space-between; gap:8px; align-items:center;}
 .v3t-c .hd small {display:block; color:#4d6340; font-size:.8rem;}
 .v3t-c .ln {display:flex; justify-content:space-between; gap:12px; padding:.4rem .8rem; border-top:1px solid #e9ece4; font-size:.9rem;}
 .v3t-c .ln span:first-child {color:#6b756f; white-space:nowrap;} .v3t-c .ln span:last-child {text-align:right; font-weight:600;}
 .v3t-c .v3-tag {margin:0; white-space:nowrap;}
}
</style>"""
STATUS_COL = {"Not started": "background:#F1F5F9;color:#475569", "In process": "background:#FAEEDA;color:#633806",
              "Submitted": "background:#EAF3DE;color:#27500A"}


def table_row(r: dict, e: dict) -> dict:
    """One line of the day's Production Detail table, from what is SAVED on it ('' = nothing there)."""
    d, stock = e.get("detail") or {}, v3._t(r.get("stock_type"))
    vendor, c = stock == v3.VENDOR, v3.calc(r, d)
    unit = {"pcs": "pcs", "kg": "kg"}.get(c["unit"], v3.UNIT_WORD.get(c["unit"], c["unit"]))

    def n(v):
        return f"{v3.num(v):,.4g}" if v3.num(v) else ""
    out = {f: n(d.get(f)) for f in ("left_box", "left_kg", "left_pcs", "gt_box", "gt_kg", "gt_pcs", "dump_kg", "dump_pcs")}
    if vendor:
        mt = [f"{v3._t(x.get('pack'))} × {n(x.get('n'))}" for x in d.get("rows") or [] if v3._t(x.get("pack")) and n(x.get("n"))]
        taken, small = f"{c['net']:g} box{'es' if c['net'] != 1 else ''}", f"{c['used']:,.4g} kg"
        if v3.box_pack(r.get("parent_sku")) == "1Tray":
            taken = f"{c['net']:g} tray{'s' if c['net'] != 1 else ''}"
        item = " · ".join(x for x in (v3._t(r.get("origin")), v3._t(r.get("variety")), v3._t(r.get("size")),
                                      v3._t(r.get("brand"))) if x)
        mt_sum = f"{c['mt']:,.1f} kg" if mt else ""
    else:
        pack = v3._t(r.get("cux_pack"))
        mt = [f"{pack} × {n(d.get('same'))}"] if n(d.get("same")) else []
        mt += [f"→ {v3._t(x.get('pack'))} × {n(x.get('n'))}" for x in d.get("conv") or []
               if v3._t(x.get("pack")) and n(x.get("n"))]
        taken, small = f"{n(r.get('cux_packs')) or 0} × {pack}", f"{c['base']:,.4g} {unit}"
        item = " · ".join(x for x in (f"{pack} packs", v3._t(r.get("customer"))) if x)
        mt_sum = f"{c['same'] + c['conv']:,.4g} {unit}" if mt else ""
        f = "_kg" if c["unit"] == "kg" else "_pcs"       # packs, punnets and pieces go under Pcs, with their own word
        word = "" if c["unit"] in ("kg", "pcs") else f" {unit}"
        out["gt" + f] = n(d.get("gt")) and n(d.get("gt")) + word
        out["dump" + f] = n(d.get("dump")) and n(d.get("dump")) + word
    st_ = {"submitted": "Submitted", "draft": "In process"}.get(e.get("status"), "Not started")
    out.update(stock=stock, fruit=v3._t(r.get("parent_sku")), item=item, table=v3._t(r.get("table_no")),
               who=v3._t(r.get("executive")), taken=taken, taken_sub=small, mt=mt, mt_sum=mt_sum, status=st_,
               eff=v3.pct(c["eff"]) if c["eff"] is not None else "", sum=v3.pct(c["sum"]) if c["sum"] is not None else "",
               state=v3.state(c), all_back=c.get("back") == "all", comment=v3._t(e.get("comment")))
    return out


def _process_table(rows: list[dict], day, fac: str) -> None:
    """28 Dec (user): what was entered, one row per line, in the Production sheet look (a phone gets one card per line)."""
    from pages_src import processed2 as _p2
    try:
        proc = v3.read_process()
        saved, stamps = v3.latest(proc), v3.process_who(proc)
    except SheetError as e:
        st.caption(f"The table could not be loaded: {e}")
        return
    order = {t: i for i, t in enumerate(v3.TYPES)}
    rows = sorted(rows, key=lambda r: (order.get(v3._t(r.get("stock_type")), 9), v3._t(r.get("table_no")).zfill(3)))
    data = [table_row(r, saved.get(v3._t(r.get("entry_id"))) or {}) for r in rows]
    for r, x in zip(rows, data):                     # 28 Dec (user): who entered the Production Detail, and the last edit
        s = stamps.get(v3._t(r.get("entry_id"))) or []
        x["by"], x["at"] = v3.stamp_text(*s[0]) if s else ("", "")
        x["edit"] = v3.stamp_text(*s[-1]) if len(s) > 1 else ""
    done = sum(1 for x in data if x["status"] == "Submitted")

    def td(v, css=""):
        return f"<td class='{css}{'' if v else ' z'}'>{v if str(v).startswith('<') else escape(str(v)) or '–'}</td>"
    body, cards, notes = [], [], any(x["comment"] for x in data)      # no Comment column on a day without one
    for i, x in enumerate(data, start=1):
        tag, stt = _tag(x["stock"]), f"<span class='v3-tag' style='{STATUS_COL[x['status']]}'>{x['status']}</span>"
        chk = (f"<span class='v3-tag' style='background:{SUM_COL[x['state']][0]};color:{SUM_COL[x['state']][1]}'>{x['sum']}</span>"
               if x["sum"] else "")
        mt = "<br>".join(escape(m) for m in x["mt"])
        eff = "All left over" if x["all_back"] else x["eff"]
        if eff and not x["all_back"]:                # 28 Dec (user): the same % colours as Production Summary
            bg = _p2._pct_band(eff)
            eff = f"<span class='v3-tag' style='background:{bg};color:{_p2.PILL_FG.get(bg.upper(), '#1f1f1f')}'>{eff}</span>"
        body.append(f"<tr><td class='z'>{i}</td><td>{tag}</td><td class='l'><b>{escape(x['fruit'])}</b><small>"
                    f"{escape(x['item'])}</small></td><td>{escape(x['table'])}<small>{escape(x['who'])}</small></td>"
                    f"<td class='g nw'><b>{escape(x['taken'])}</b><small>{escape(x['taken_sub'])}</small></td>"
                    + (f"<td class='g nw'>{mt}<small>{escape(x['mt_sum'])}</small></td>" if mt else "<td class='g z'>–</td>")
                    + "".join(td(x[f], "g" if f in ("left_box", "gt_box", "dump_kg") else "") for f in
                              ("left_box", "left_kg", "left_pcs", "gt_box", "gt_kg", "gt_pcs", "dump_kg", "dump_pcs"))
                    + td(eff, "g") + td(chk) + f"<td>{stt}</td>"
                    + (f"<td class='l nw'>{escape(x['by'])}<small>{escape(x['at'])}</small>"
                       + (f"<small>Edited: {escape(x['edit'][0])}<br>{escape(x['edit'][1])}</small>" if x["edit"] else "") + "</td>" if x["at"] else "<td class='l z'>–</td>")
                    + (td(x["comment"], "l") if notes else "") + "</tr>")

        def trio(a):
            bits = []
            for f, w in ((f"{a}_box", "box"), (f"{a}_kg", "kg"), (f"{a}_pcs", "pcs")):
                v = x.get(f)
                if v:
                    bits.append(f"{v} {w}" if v.replace(",", "").replace(".", "").isdigit() else v)
            return " + ".join(bits)
        lines = [("Taken", f"{escape(x['taken'])} · {escape(x['taken_sub'])}"),
                 ("MT Ready", f"{mt} <br>= {escape(x['mt_sum'])}" if mt else ""), ("MT Left over", escape(trio("left"))),
                 ("GT Stock", escape(trio("gt"))), ("Dump", escape(trio("dump"))), ("Efficiency", eff),
                 ("Sum check", chk),
                 ("Entered by", (f"{escape(x['by'])}, {escape(x['at'])}" if x["at"] else "")
                  + (f"<br>Edited: {escape(', '.join(x['edit']))}" if x["edit"] else "")), ("Comment", escape(x["comment"]))]
        cards.append(f"<div class='v3t-c'><div class='hd'><div><b>{i}. {escape(x['fruit'])}</b> {tag}<small>"
                     f"{escape(x['item'])}</small><small>Table {escape(x['table'])} · {escape(x['who'])}</small></div>{stt}</div>"
                     + "".join(f"<div class='ln'><span>{a}</span><span>{b}</span></div>" for a, b in lines if b) + "</div>")
    head = ("<thead><tr>" + "".join(f"<th rowspan='2'{c}>{h}</th>" for h, c in (
        ("#", ""), ("Type", ""), ("Item", " class='l'"), ("Table", ""), ("Taken", " class='g'"), ("MT Ready", " class='g'")))
        + "<th colspan='3' class='g'>MT Left over</th><th colspan='3' class='g'>GT Stock</th>"
          "<th colspan='2' class='g'>Dump</th><th rowspan='2' class='g'>Efficiency</th><th rowspan='2'>Sum check</th>"
          "<th rowspan='2'>Status</th><th rowspan='2' class='l'>Entered by</th>" + ("<th rowspan='2'>Comment</th>" if notes else "") + "</tr><tr>"
        + "".join(f"<th{c}>{h}</th>" for h, c in (("Box", " class='g'"), ("Kg", ""), ("Pcs", ""), ("Box", " class='g'"),
                                                 ("Kg", ""), ("Pcs", ""), ("Kg", " class='g'"), ("Pcs", ""))) + "</tr></thead>")
    st.markdown("\n".join((TABLE_CSS,)), unsafe_allow_html=True)
    st.markdown(f"#### {day.strftime('%d/%b/%y')} - Production Detail · {done} of {len(data)} submitted"
                f"{' · ' + fac if fac else ''}")
    st.caption("What is saved on each lot. It changes after Save or Submit.")
    st.markdown(f"<div class='v3t-w'><table class='v3t'>{head}<tbody>{''.join(body)}</tbody></table></div>"
                f"<div class='v3t-p'>{''.join(cards)}</div>", unsafe_allow_html=True)


def _title(r: dict) -> str:
    t = f"Table {v3._t(r.get('table_no'))}"
    if v3._t(r.get("stock_type")) == v3.VENDOR:
        return " · ".join(x for x in (v3._t(r.get("parent_sku")), v3._t(r.get("variety")), v3._t(r.get("size")), t)
                          if x)
    return " · ".join(x for x in (v3._t(r.get("parent_sku")), v3._t(r.get("customer")),
                                  f"{v3._t(r.get('cux_pack'))} packs", t) if x)


def _meta(r: dict) -> str:
    who = " · ".join(x for x in (v3._t(r.get("executive")), v3._t(r.get("facility"))) if x)
    if v3._t(r.get("stock_type")) == v3.VENDOR:
        rb = v3.num(r.get("returned_boxes"))
        net = f"{v3.net_boxes(r):g} box{'' if v3.net_boxes(r) == 1 else 'es'}" + (f" ({v3.num(r.get('boxes_moved')):g} taken − {rb:g} returned full)"
                                              if rb else "")
        pcs = v3.num(r.get("pcs_per_box"))
        return " · ".join(x for x in (who, v3._t(r.get("origin")), v3._t(r.get("brand")),
                                      f"{v3.num(r.get('box_kg')):g} kg box", f"{pcs:g} pcs" if pcs else "kg only",
                                      net) if x)
    word = "came back" if v3._t(r.get("stock_type")) == v3.RETURNS else "left over"
    return f"{who} · {word}: {v3.describe(r).split(' · ', 2)[-1]}"


def _num_in(label: str, key: str, value, whole: bool = False):
    if key not in st.session_state:
        st.session_state[key] = None if value in (None, "") else (int(value) if whole else float(value))
    # 25 Dec (user): the label is drawn like the read-only boxes' labels, so every box in a row lines up
    st.markdown(f"<div class='p2-l'>{label}</div>", unsafe_allow_html=True)
    if whole:
        return st.number_input(label, min_value=0, step=1, key=key, placeholder="0", label_visibility="collapsed")
    return st.number_input(label, min_value=0.0, step=1.0, key=key, format="%g", placeholder="0",
                           label_visibility="collapsed")


def _lock(col, label: str, text: str) -> None:
    col.markdown(f"<div class='p2-l'>{label}</div><div class='p2-lock'>🔒 {text}</div>", unsafe_allow_html=True)


def _ro(col, label: str, text: str, red: bool = False) -> None:
    col.markdown(f"<div class='p2-l'>{label}</div><div class='p2-k'{' style=\"color:#B91C1C\"' if red else ''}>"
                 f"{text}</div>", unsafe_allow_html=True)


def _chip(text: str, colour: str) -> None:
    st.markdown(f"<span class='p2-chip' style='background:{colour}'>{text}</span>", unsafe_allow_html=True)


def _pack_body(r: dict, e: dict, eid: str, m) -> None:
    """25 Dec (user): laid out like Production Detail Process: boxed sections, centred labels, aligned boxes."""
    d = e["detail"]
    pack = v3._t(r.get("cux_pack"))
    u, q = v3.pack_info(pack)
    base, unit = v3.line_base(r)
    uw = v3.UNIT_WORD[unit]
    ret = v3._t(r.get("stock_type")) == v3.RETURNS
    d.setdefault("conv", [])
    with st.container(key=f"p2i_{eid}"):
        with st.container(key=f"p2mt_{eid}"):
            _chip(f"1 · Back to MT · same pack ({pack})", "#2563EB")
            c = st.columns([0.4, 1.1, 1.4, 1.4, 1.1, 0.5])
            c[0].markdown("<div class='p2-no'>1</div>", unsafe_allow_html=True)
            _ro(c[1], "Customer lot", pack)
            with c[2]:                  # 25 Dec (user): always typed, never filled by itself
                d["same"] = _num_in(f"MT Ready ({'boxes' if u == 'box' else 'packs'})", f"v3p_{eid}_same",
                                    d.get("same"), whole=True)
            same_box = c[4].empty()
            _lock(c[3], f"MT Ready ({uw})", "Packs only")
        if ret:
            with st.container(key=f"p2mt_{eid}_cv"):
                _chip("2 · Converted to another pack", "#0F766E")
                city_packs = v3.customer_packs(m.sku, v3._t(r.get("city")), v3._t(r.get("parent_sku")))
                bw = "tray" if v3.box_pack(r.get("parent_sku")) == "1Tray" else "box"
                opts = [p for p in v3.sort_packs(city_packs + ([] if v3.punnet_fruit(r.get("parent_sku"))
                                                                 else [v3.box_pack(r.get("parent_sku"))]))
                        if p != pack and v3.pack_info(p)[0] in (u, "box")]
                for i, cv in enumerate(d["conv"]):
                    cc = st.columns([0.4, 1.1, 1.4, 1.4, 1.1, 0.5])
                    cc[0].markdown(f"<div class='p2-no'>{i + 1}</div>", unsafe_allow_html=True)
                    k = f"v3p_{eid}_cv{i}"
                    if st.session_state.get(f"{k}_p") not in opts:
                        st.session_state[f"{k}_p"] = cv.get("pack") if cv.get("pack") in opts else None
                    cc[1].markdown("<div class='p2-l'>Made into</div>", unsafe_allow_html=True)
                    cv["pack"] = cc[1].selectbox("Made into", opts, key=f"{k}_p", index=None,
                                                 placeholder="Choose…", label_visibility="collapsed") or ""
                    cu = v3.pack_info(cv["pack"])[0] if cv["pack"] else ""
                    if cv["pack"]:
                        with cc[2]:
                            cv["n"] = _num_in(f"No. of {_many(bw)}" if cu == "box" else "No. of packs", f"{k}_n",
                                              cv.get("n"), whole=True)
                        if cu == "box":
                            with cc[3]:
                                cv["per"] = _num_in(f"Kg / {bw}" if u == "kg" else f"Pcs / {bw}", f"{k}_per",
                                                    cv.get("per"))
                        else:
                            _lock(cc[3], f"Per {bw}", f"{bw.title()}es only" if bw == "box" else "Trays only")
                    else:
                        _lock(cc[2], "No. of packs", "Choose the pack")
                        _lock(cc[3], f"Per {bw}", "Choose the pack")
                    _ro(cc[4], f"= {uw}", f"{v3.conv_amount(cv):,.4g}")
                    cc[5].markdown("<div class='p2-l'>&nbsp;</div>", unsafe_allow_html=True)
                    if cc[5].button("✕", key=f"{k}_rm", help="Remove this row"):
                        d["conv"].pop(i)
                        for sfx in ("_p", "_n", "_per"):
                            st.session_state.pop(f"{k}{sfx}", None)
                        st.rerun(scope="fragment")
                with st.container(key=f"p2add_{eid}_cv"):
                    if st.button(f"＋ Convert some into another pack (e.g. 5Pc → 2Pc / 3Pc / {bw.title()})",
                                 key=f"v3p_{eid}_cvadd", width="stretch"):
                        d["conv"].append({"pack": "", "n": None, "per": None})
                        st.rerun(scope="fragment")
        with st.container(key=f"p2tb_{eid}"):
            _chip(f"{3 if ret else 2} · Not for MT", "#475569")
            cols = st.columns(3)
            with cols[0]:
                st.markdown("<div class='p2-sub' style='color:#9F1239'>GT Stock</div>", unsafe_allow_html=True)
                d["gt"] = _num_in(f"GT ({uw})", f"v3p_{eid}_gt", d.get("gt"))
            with cols[1]:
                st.markdown("<div class='p2-sub' style='color:#5B21B6'>Dump</div>", unsafe_allow_html=True)
                d["dump"] = _num_in(f"Dump ({uw}){'' if ret else ' · rare'}", f"v3p_{eid}_dump", d.get("dump"))
        cn = v3.calc_pack(r, d)
        _ro(same_box, f"= {uw}", f"{cn['same']:,.4g}")
        if not base:
            st.caption("Nothing came back on this line.")


def _pcs_fix(r: dict, eid: str, bw: str, user: User) -> None:
    """26 Dec: a lot saved without Pcs/box (Mandarin in mm) that is packed in pieces: type the count here, it is
    saved on the lot (as the earlier page did for Kiwi)."""
    with st.container(key=f"v3pcs_{eid}", border=True):
        st.markdown(f"<div style='color:#92400E;font-weight:600'>How many pieces are in one {bw} "
                    f"({v3.num(r.get('box_kg')):g} kg)? Needed to turn PC packs into kg.</div>", unsafe_allow_html=True)
        c = st.columns([1.2, 1, 2], vertical_alignment="bottom")
        n = c[0].number_input(f"Pcs/{bw}", min_value=0, step=1, value=None, placeholder=f"Pieces in a {bw}",
                              key=f"v3p_{eid}_pcsfix")
        if c[1].button(f"Save Pcs/{bw}", key=f"v3p_{eid}_pcsgo", type="primary", width="stretch"):
            if not n:
                st.toast(f"Type the pieces in one {bw} first.", icon="⚠️")
                return
            try:
                done = v3.change_lines(get_backend(), {eid: {"pcs_per_box": int(n)}}, user.email)
            except SheetError as err:
                st.error(f"Not saved: {err}")
                return
            if done:
                st.session_state["v3p_open"] = eid
                common.flash("success", f"Saved {int(n)} pcs per {bw} on table {v3._t(r.get('table_no'))}.")
                st.rerun()
            st.error("Could not find this lot in the sheet. Press Refresh and try again.")


def _vendor_body(r: dict, e: dict, eid: str, m, user: User) -> None:
    """25 Dec (user): the same look as Production Detail Process."""
    d = e["detail"]
    d.setdefault("rows", [{"pack": "", "n": None}])
    bw = "tray" if v3.box_pack(r.get("parent_sku")) == "1Tray" else "box"      # 25 Dec: trays only for Avocado / Blueberry
    packs = v3.sort_packs(v3.customer_packs(m.sku, v3._t(r.get("city")), v3._t(r.get("parent_sku")))
                          + ([] if v3.punnet_fruit(r.get("parent_sku")) else [v3.box_pack(r.get("parent_sku"))]))
    a, pcs = v3.num(r.get("box_kg")), v3.num(r.get("pcs_per_box"))
    with st.container(key=f"p2i_{eid}"):
        with st.container(key=f"p2mt_{eid}"):
            _chip("1 · MT Ready by customer lot", "#2563EB")
            used = {x.get("pack") for x in d["rows"] if x.get("pack")}
            for i, row in enumerate(d["rows"]):
                k = f"v3p_{eid}_r{i}"
                opts = [p for p in packs if p == row.get("pack") or p not in used]
                if st.session_state.get(f"{k}_p") not in opts:
                    st.session_state[f"{k}_p"] = row.get("pack") if row.get("pack") in opts else None
                cc = st.columns([0.4, 1.1, 1.4, 1.4, 1.1, 0.5])
                cc[0].markdown(f"<div class='p2-no'>{i + 1}</div>", unsafe_allow_html=True)
                cc[1].markdown("<div class='p2-l'>Customer lot</div>", unsafe_allow_html=True)
                row["pack"] = cc[1].selectbox("Customer lot", opts, key=f"{k}_p", index=None,
                                              placeholder="Choose…", label_visibility="collapsed",
                                              format_func=lambda p: f"{p} · {a:g} kg" if
                                              v3.pack_info(p)[0] == "box" and a else p) or ""
                pu = v3.pack_info(row["pack"])[0] if row["pack"] else ""
                if row["pack"]:
                    with cc[2]:
                        row["n"] = _num_in(f"MT Ready ({_many(bw)})" if pu == "box" else "MT Ready (packs)", f"{k}_n",
                                           row.get("n"), whole=True)
                    _lock(cc[3], "MT Ready (kg)", "Packs only")
                    kg = v3.mt_kg(r, row["pack"], row.get("n"))
                    _ro(cc[4], "MT kg", "Needs Pcs/box" if kg is None else f"{kg:,.1f} kg", red=kg is None)
                else:
                    _lock(cc[2], "MT Ready (packs)", "Choose the lot")
                    _lock(cc[3], "MT Ready (kg)", "Choose the lot")
                    _ro(cc[4], "MT kg", "0.0 kg")
                if len(d["rows"]) > 1:
                    cc[5].markdown("<div class='p2-l'>&nbsp;</div>", unsafe_allow_html=True)
                    if cc[5].button("✕", key=f"{k}_rm", help="Remove this customer lot"):
                        d["rows"].pop(i)
                        for sfx in ("_p", "_n"):
                            st.session_state.pop(f"{k}{sfx}", None)
                        st.rerun(scope="fragment")
            if a and not pcs and any(v3.pack_info(x["pack"])[0] == "pcs" for x in d["rows"] if x.get("pack")):
                _pcs_fix(r, eid, bw, user)
            ready = all(x.get("pack") for x in d["rows"])
            with st.container(key=f"p2add_{eid}"):
                if st.button("＋ Add customer lot", key=f"v3p_{eid}_radd", width="stretch", disabled=not ready,
                             help=None if ready else "Pick the customer lot above first"):
                    d["rows"].append({"pack": "", "n": None})
                    st.rerun(scope="fragment")
        with st.container(key=f"p2tb_{eid}"):
            _chip("2 · For the whole table (once)", "#475569")
            st.markdown("<div class='p2-sub' style='color:#1E3A8A'>MT Left over · graded and boxed again</div>",
                        unsafe_allow_html=True)
            # 28 Dec (user): box + kg + pcs for back to vendor lot and GT; the same three places on every row
            many = f"{_many(bw).title()} ({a:g} kg)"
            for title, colr, bk, kgk, pck in ((None, "", "left_box", "left_kg", "left_pcs"),
                                              ("GT Stock", "#9F1239", "gt_box", "gt_kg", "gt_pcs"),
                                              ("Dump", "#5B21B6", "", "dump_kg", "dump_pcs")):
                if title:
                    st.markdown(f"<div class='p2-sub' style='color:{colr}'>{title}</div>", unsafe_allow_html=True)
                c = st.columns(3)
                if bk:
                    with c[0]:
                        d[bk] = _num_in(many, f"v3p_{eid}_{bk}", d.get(bk), whole=True)
                else:
                    _lock(c[0], _many(bw).title(), "Kg / pcs")
                with c[1]:
                    d[kgk] = _num_in("Loose kg" if bk else "Kg", f"v3p_{eid}_{kgk}", d.get(kgk))
                if pcs:
                    with c[2]:
                        d[pck] = _num_in("Loose pcs" if bk else "Pcs", f"v3p_{eid}_{pck}", d.get(pck), whole=True)
                else:
                    _lock(c[2], "Loose pcs" if bk else "Pcs", "Kg only")


def _sum_and_buttons(r: dict, e: dict, eid: str, user: User) -> None:
    d = e["detail"]
    vendor = v3._t(r.get("stock_type")) == v3.VENDOR
    e["comment"] = st.text_input("Comments (optional)", value=e.get("comment", ""), key=f"v3p_{eid}_cmt",
                                 placeholder="Type a note")
    c = v3.calc(r, d)
    s = v3.state(c)
    if vendor and c["used"] <= 0:
        st.markdown(f"<div class='p2-note' style='background:#EEF5FB;color:#0C447C'>All "
                    f"{v3.num(r.get('boxes_moved')):g} boxes were returned full · nothing to process on this lot."
                    "</div>", unsafe_allow_html=True)
    elif vendor and c["back"] == "all":
        ok = not c["out"]
        st.markdown(f"<div class='p2-note' style='background:{'#EAF3DE;color:#27500A' if ok else '#FCEBEB;color:#791F1F'}'>"
                    f"Everything is MT Left over ({c['left']:,.1f} of {c['used']:,.1f} kg) · nothing used"
                    f"{', so there is no efficiency.' if ok else '. MT, GT and Dump must be 0.'}</div>",
                    unsafe_allow_html=True)
    elif vendor and c["back"] == "over":
        st.markdown(f"<div class='p2-note' style='background:#FCEBEB;color:#791F1F'>MT Left over "
                    f"({c['left']:,.1f} kg) is more than the {c['used']:,.1f} kg taken to the table. Check the boxes."
                    "</div>", unsafe_allow_html=True)
    else:
        bg, fg = SUM_COL[s]
        if vendor:
            head, unit = "(MT + GT + Dump) ÷ used", "kg"
            parts = (f"MT {c['mt']:,.1f} · GT {c['gt']:,.1f} · Dump {c['dump']:,.1f} · MT Left over "
                     f"{c['left']:,.1f} kg")
        else:
            ret = v3._t(r.get("stock_type")) == v3.RETURNS
            unit = v3.UNIT_WORD[c["unit"]]
            head = (f"(same pack + {'converted + ' if ret else ''}GT + Dump) ÷ "
                    f"{'came back' if ret else 'left over'}")
            conv = f" · converted {c['conv']:,.4g}" if ret else ""
            parts = f"same pack {c['same']:,.4g}{conv} · GT {c['gt']:,.4g} · Dump {c['dump']:,.4g} {unit}"
        w = 0 if c["sum"] is None else min(c["sum"], 1) * 100
        st.markdown(f"<div class='p2-sum' style='background:{bg};color:{fg}'><div><span>Sum check · {head}"
                    f"</span><span>{c['out']:,.4g} of {c['base']:,.4g} {unit} · "
                    f"{'–' if s == 'empty' else v3.pct(c['sum'])}</span></div><div class='p2-bar'><div style='width:"
                    f"{w:.0f}%;background:{fg}'></div></div><div style='font-weight:600'><span>Efficiency "
                    f"{'–' if s == 'empty' else v3.pct(c['eff'])}</span><span>{parts}</span></div></div>",
                    unsafe_allow_html=True)
        if s == "over":
            st.markdown(f"<div class='p2-note' style='background:#FCEBEB;color:#791F1F'>Can't save or submit · "
                        f"{v3.pct(c['sum'])}. It can't be more than 102%.</div>", unsafe_allow_html=True)
        elif s == "low":
            st.markdown(f"<div class='p2-note' style='background:#FAEEDA;color:#633806'>{c['base'] - c['out']:,.4g} "
                        f"{unit} not accounted yet (target 97–102%).</div>", unsafe_allow_html=True)
    b = st.columns([1, 2])
    save = b[0].button("Save", key=f"v3p_{eid}_save", width="stretch")
    with b[1].container(key=f"v3sub_{eid}"):
        sub = st.button("✓ Submit", key=f"v3p_{eid}_sub", width="stretch")
    if not (save or sub):
        return
    if s == "over":
        st.toast("Not saved: over 102%.", icon="⚠️")
        return
    if vendor and c["used"] > 0 and c["back"] and v3.submit_block(c, e["comment"], r):
        st.toast(v3.submit_block(c, e["comment"], r), icon="⚠️")
        return
    if sub:
        why = v3.submit_block(c, e["comment"], r)
        if why:
            st.toast(why, icon="⚠️")
            return
    elif s == "empty" and not (vendor and (c["used"] <= 0 or c["back"] == "all")):
        st.toast("Nothing entered yet.", icon="⚠️")
        return
    status = "submitted" if sub else "draft"
    try:
        v3.save_process(get_backend(), r, d, e["comment"], status, user.email)
    except SheetError as err:
        st.error(f"Not saved: {err}")
        return
    e["status"] = status
    st.session_state["v3p_open"] = None if sub else eid
    st.toast("Submitted" if sub else "Saved", icon="✅")
    st.rerun(scope="fragment")


# ---- 26 Dec (user): entries made on the earlier pages (Pre-Production Actual / Production Detail Process, in use
# until 25 Dec) are shown on these pages too, read only, under the day's own lines -----------------------------
EARLIER_NOTE = ("Entered on the earlier pages (in use until 25 Dec). Shown here to look at; they cannot be changed "
                "on this page.")
EARLIER_COLS = {"Table #": "Table", "Executive": "Executive", "Parent SKU Name": "Fruit", "Origin": "Origin",
                "Variety": "Variety", "Brand": "Brand", "Size Spec": "Spec",
                "# Qty Moved to Grading table (Vendor Lots / Boxes) (B)": "Boxes",
                "Production prod Classification": "Stock", "Cux Lot": "Cux Lot", "MT Ready in Kgs (K)": "MT kg",
                "Left over MT Ready in Kgs (I)": "Left over kg", "GT Stock in Kgs (L)": "GT kg",
                "Dump in Kgs (M)": "Dump kg", "Actual NW used for Production Kgs (J = H - I)": "Used kg",
                "Category Efficiency% (K / J)": "Efficiency", "Sum check (K+L+M) / J": "Sum check",
                "Status": "Status", "Operations team Comments": "Comment"}


def earlier_taken(saved_old, day: str, city: str) -> pd.DataFrame:
    """The lots saved on the old Pre-Production Actual page for this day + city (short column names)."""
    try:
        return pa.view(saved_old, day, city)
    except Exception:  # noqa: BLE001
        return pd.DataFrame()


def earlier_process(old_lots, old_saved, day: str, city: str) -> pd.DataFrame:
    """One row per item the old pages have on a table for this day + city, with what was entered on the old
    Production Detail Process (MT, left over, GT, dump, efficiency, status)."""
    try:
        if old_lots is None or old_lots.empty or "production_date" not in old_lots.columns:
            return pd.DataFrame(columns=list(EARLIER_COLS.values()))
        d = old_lots[(old_lots["production_date"].astype(str).str[:10] == day)
                     & (old_lots["city"].astype(str) == city)]
        if d.empty:
            return pd.DataFrame(columns=list(EARLIER_COLS.values()))
        df = pd.DataFrame(_p2core.track_rows(d, old_saved), columns=_p2core.TRACK_HEAD)
        return df[list(EARLIER_COLS)].rename(columns=EARLIER_COLS).reset_index(drop=True)
    except Exception:  # noqa: BLE001
        return pd.DataFrame(columns=list(EARLIER_COLS.values()))


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    return df.map(lambda v: f"{v:g}" if isinstance(v, float) else v)


def _earlier_taken(saved_old, day, city: str) -> None:
    df = earlier_taken(saved_old, day.isoformat(), city)
    if df.empty:
        return
    st.markdown(f"#### {day.strftime('%d/%b/%y')} - Earlier entries · {len(df)}")
    st.caption(EARLIER_NOTE)
    st.dataframe(common.numbered(_plain(df)), hide_index=True, width="stretch", key="v3e_earlier")


def _earlier_process(df: pd.DataFrame, day) -> None:
    if df is None or df.empty:
        return
    st.markdown(f"#### {day.strftime('%d/%b/%y')} - Earlier entries · {len(df)}")
    st.caption(EARLIER_NOTE)

    def _st(v):
        return "background-color:" + {"Submitted": "#EAF3DE", "In process": "#FAEEDA"}.get(v, "#F1F5F9")
    shown = common.numbered(_plain(df))
    st.dataframe(shown.style.map(_st, subset=["Status"]), hide_index=True, width="stretch", key="v3p_earlier")
