"""Pre-Production Actual page (25 Nov, trial): put lots on grading tables.

Fruit (parent SKU) is the only header; everything else is picked from short dropdowns
(Brand can also be typed). Entries collect in a preview list and are saved together."""
from __future__ import annotations

import uuid

import pandas as pd
import streamlit as st

from core import config, mapping_sheet, masters
from core import prod_actual as pa
from core.auth import User
from core.sheets import SheetError, get_backend
from pages_src import common

BLANK = "—"
TABLES = [str(i) for i in range(1, 11)]

CSS = """<style>
/* 1 Dec (user-approved design): laptop = plain white form (caps section heads, labels on the left);
   phone = one card per step, two boxes a row, progress + buttons at the bottom */
.st-key-pa_card {border:1px solid #E3E8F0; border-radius:22px; padding:22px 24px; background:#FFFFFF;
  box-shadow:0 10px 30px rgba(40,60,100,.08);}
.pa-hd {display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:8px; margin-bottom:4px;}
.pa-hd b {font-size:1.55rem; font-weight:600; letter-spacing:-.01em; color:#0E1726; line-height:1.15;}
.pa-hd small {display:block; font-size:.86rem; color:#5B6678; font-weight:500; margin-top:3px;}
.pa-hd span {border:1px solid #E3E8F0; color:#5B6678; border-radius:999px; padding:5px 13px; font-size:.82rem;
  font-weight:500; white-space:nowrap;}
.pa-sec {font-size:.8rem; font-weight:700; letter-spacing:.04em; text-transform:uppercase; color:#0E1726;
  text-align:left; margin:14px 0 2px 0; display:flex; align-items:center; gap:10px;}
.pa-sec .chip {display:none; height:26px; padding:0 10px; border-radius:999px; background:#E8F0FE; color:#174EA6;
  font-size:.76rem; font-weight:700; align-items:center; white-space:nowrap; letter-spacing:0;}
.st-key-pa_next {border:2px solid #639922; background:#EAF3DE; border-radius:12px; padding:10px 14px;}
.pa-next {color:#27500A; font-size:1rem;}
.pa-lh {font-size:0.93rem; font-weight:800; color:#475569; text-align:center;}
.pa-line {font-size:1.08rem; color:#0F172A; padding:4px 2px;}
.st-key-pa_added [data-baseweb="select"] > div, .st-key-pa_added [data-testid="stNumberInputContainer"] {
  border:2px solid #EF9F27 !important; border-radius:10px; background:#FFFBF2 !important;}
.st-key-pa_added [data-baseweb="select"] div, .st-key-pa_added input {text-align:center; justify-content:center;
  font-weight:800; font-size:1rem;}
.st-key-pa_added button[data-testid="stNumberInputStepUp"],
.st-key-pa_added button[data-testid="stNumberInputStepDown"] {display:none;}
.pa-ex {background:#F4F8FE; color:#0C447C; border:1px solid #B5D4F4; border-radius:10px; padding:6px 12px;
  font-weight:800; margin:10px 0 4px 0; display:flex; justify-content:space-between; flex-wrap:wrap; gap:6px;}
.pa-ex span {font-weight:700; font-size:0.88rem; color:#185FA5;}
.st-key-pa_card [data-testid="stWidgetLabel"] p {font-size:.8rem; font-weight:600; color:#5B6678;}
.st-key-pa_card [data-baseweb="select"] > div, .st-key-pa_card [data-testid="stNumberInputContainer"],
.st-key-pa_card [data-testid="stTextInputRootElement"] {border:1px solid #D5DDE8; border-radius:12px; background:#fff;}
.st-key-pa_card button[data-testid="stNumberInputStepUp"],
.st-key-pa_card button[data-testid="stNumberInputStepDown"] {display:none;}
.pa-l {font-size:.8rem; font-weight:600; color:#5B6678; text-align:left; margin-bottom:6px;}
.pa-ro {height:42px; border-radius:12px; background:#F4F7FB; display:flex; align-items:center; justify-content:flex-start;
  padding:0 12px; gap:6px; font-weight:600; font-size:.86rem; color:#5B6678; cursor:not-allowed;}
.pa-ro.has {color:#0E1726; font-size:1rem;}
.pa-ro .sm, .pa-hd-m {display:none;}
.pa-ro small {font-size:.72rem; color:#5B6678; font-weight:600;}
.pa-ro.miss {background:#FCEBEB; color:#791F1F;}
.pa-prog b {font-size:.84rem; font-weight:600; color:#0E1726;}
.pa-prog span {font-size:.8rem; color:#8A4B00; margin-left:8px;}
.pa-prog .bar {height:6px; border-radius:3px; background:#E3E8F0; margin-top:8px; overflow:hidden;}
.pa-prog .bar div {height:6px; border-radius:3px; background:#0B63D6;}
.st-key-pa_foot {border-top:1px solid #E3E8F0; margin-top:14px; padding-top:14px;}
.pa-sub {font-size:.86rem; color:#174EA6; font-weight:600; text-align:left; margin:6px 0 0 0;}
@media (max-width: 640px) {
  .st-key-pa_card {border:0; box-shadow:none; padding:0; background:transparent;}
  /* 1 Dec 2:40 PM (user: exactly like the phone design) */
  .stApp:has(.st-key-pa_card) {background:#F7F9FC !important;}
  .pa-hd {display:none;}
  .pa-hd-m {display:block; padding:0 4px 2px;}
  .pa-hd-m b {font-size:1.5rem; font-weight:600; letter-spacing:-.01em; color:#0E1726;}
  .pa-hd-m i {font-style:normal; font-size:.86rem; color:#5B6678; margin-left:10px;}
  .pa-hd-m small {display:block; font-size:.8rem; color:#5B6678; margin-top:2px;}
  .pa-ro .lg {display:none;} .pa-ro .sm {display:inline;}
  .pa-prog span {display:none;} .pa-prog {padding-bottom:14px;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] {flex-direction:column !important; gap:.6rem !important;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] > div {width:100% !important; min-width:100% !important; flex:0 0 auto !important;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] > div:nth-child(1) {order:1;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] > div:nth-child(3) {order:2;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] > div:nth-child(2) {order:3;}
  .st-key-pa_card [class*="st-key-pa_step_"] {border:1px solid #E3E8F0; border-radius:20px; padding:14px 14px 16px;
    background:#fff; box-shadow:0 10px 30px rgba(40,60,100,.08); margin-top:10px;}
  .pa-sec {text-transform:none; letter-spacing:0; font-size:.92rem; font-weight:600; margin:0 0 4px 0;}
  .pa-sec .chip {display:inline-flex;} .pa-sec .num {display:none;}
  .st-key-pa_card [class*="st-key-pa_step_"] [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important; gap:.6rem !important;}
  .st-key-pa_card [class*="st-key-pa_step_"] [data-testid="stHorizontalBlock"] > div {
    min-width:calc(50% - .3rem) !important; width:calc(50% - .3rem) !important; flex:1 1 calc(50% - .3rem) !important;}
  .st-key-pa_foot {border:1px solid #E3E8F0; border-radius:20px; padding:14px; background:#fff;
    box-shadow:0 10px 30px rgba(40,60,100,.08);}
}
</style>"""


def _pick(label: str, opts: list[str], key: str, blank: bool = True, fmt=None) -> str:
    vals = ([BLANK] if blank else []) + opts
    if st.session_state.get(key) not in vals:
        st.session_state.pop(key, None)
    v = st.selectbox(label, vals, key=key, placeholder="Choose…", index=None if not blank else 0,
                     format_func=fmt or str)
    return "" if v in (None, BLANK) else v


def _typed(label: str, opts: list[str], key: str, hint: str) -> str:
    """A dropdown the user can also type a new value into (same box, Enter adds it)."""
    cur = st.session_state.get(key)
    if cur and cur not in opts:
        opts = opts + [cur]
    v = st.selectbox(label, opts, key=key, index=None, placeholder=hint, accept_new_options=True)
    return " ".join(str(v or "").split())


def _new_name(city: str, name: str, names: list[str]) -> None:
    """1 Dec (user): a name typed into the Executive name box that is not on this city's list is saved for
    the city at once (once per session), as the old '+ Add name' box did."""
    done = st.session_state.setdefault("pa_exec_added", set())
    key = (city.casefold(), name.casefold())
    if not name or key in done or name.casefold() in {x.casefold() for x in names}:
        return
    u = st.session_state.get("user") or {}
    try:
        pa.add_executive(get_backend(), city, name, str(u.get("email", "")))
    except Exception as e:  # noqa: BLE001
        st.toast(f"Name not saved: {e}", icon="⚠️")
        return
    done.add(key)


def _fk() -> str:
    """Key of the fruit row; it changes after every Add so the row comes back with nothing chosen."""
    return f"pa_parent_{st.session_state.get('pa_fruit_n', 0)}"


def _pending() -> list[dict]:
    return st.session_state.setdefault("pa_rows", [])


def _preview_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{"Fruit": r["parent_sku"], "Origin": r["origin"], "Variety": r["variety"],
                          "Brand name": r["brand"], "Spec size": r["size"], "Box kg": r["box_kg"], "Pcs/box": r["pcs_per_box"] or "",
                          "Executive": r.get("executive", ""), "Table": r["table_no"],
                          "Number of boxes": r["boxes_moved"], "Stock": r["stock_type"],
                          "Kg on table": round(float(r["box_kg"]) * float(r["boxes_moved"]), 2)} for r in rows])


@st.dialog("Save these entries?", width="large")
def _confirm(rows: list[dict], user: User, nxt: str = "") -> None:
    st.dataframe(common.numbered(_preview_df(rows)).rename(columns={"#": "No"}), hide_index=True,
                 width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("Save", type="primary", icon=":material/save:", width="stretch", key="pa_ok"):
        try:
            n = pa.save(get_backend(), [{k: v for k, v in r.items() if k not in ("added_at", "rid")} for r in rows], user.email)
        except SheetError as e:
            st.error(f"Not saved. {e}")
            return
        st.session_state["pa_rows"] = []
        st.session_state.pop("pa_just", None)
        common.flash("success", f"{n} entr{'y' if n == 1 else 'ies'} saved.")
        if nxt and nxt in common.PAGES:        # Save / Proceed for production
            st.switch_page(common.PAGES[nxt])
        st.rerun()
    if c2.button("Back", width="stretch", key="pa_back"):
        st.rerun()


def _line_name(r: dict) -> str:
    bits = [r.get("parent_sku", ""), r.get("variety", ""), r.get("size", ""), r.get("executive", ""),
            f"table {r.get('table_no', '')}", f"{pa._num(r.get('boxes_moved')) or 0:g} boxes"]
    return " · ".join(str(b) for b in bits if str(b).strip())


def _added(rows: list[dict]) -> None:
    """27 Nov (user): the added lines, per executive, with the table number and the number of boxes
    editable right on the line (amber boxes) and a ✕ to take the line out. Nothing else to open."""
    last = _last_times(rows, "executive", "added_at")
    names = list(dict.fromkeys(str(r.get("executive") or "").strip() for r in rows))
    with st.container(key="pa_added"):
        for name in names:
            mine = [r for r in rows if str(r.get("executive") or "").strip() == name]
            boxes = sum(pa._num(r.get("boxes_moved")) or 0 for r in mine)
            at = _clock(last.get(name, ""))
            st.markdown(f"<div class='pa-ex'>{name}<span>{'Last given ' + at + ' · ' if at else ''}{len(mine)} SKU"
                        f"{'' if len(mine) == 1 else 's'} · {boxes:g} boxes</span></div>", unsafe_allow_html=True)
            h = st.columns([4.2, 1.3, 1.3, 0.6])
            h[0].markdown("<div class='pa-lh' style='text-align:left'>Fruit taken</div>", unsafe_allow_html=True)
            h[1].markdown("<div class='pa-lh'>Table number ✎</div>", unsafe_allow_html=True)
            h[2].markdown("<div class='pa-lh'>Number of boxes ✎</div>", unsafe_allow_html=True)
            for n, r in enumerate(mine, start=1):
                rid = r.setdefault("rid", uuid.uuid4().hex[:8])
                c = st.columns([4.2, 1.3, 1.3, 0.6], vertical_alignment="center")
                what = " · ".join(str(x) for x in (r.get("parent_sku"), r.get("origin"), r.get("variety"),
                                                   r.get("brand"), r.get("size"),
                                                   f"{pa._num(r.get('box_kg')) or 0:g} kg box") if x)
                c[0].markdown(f"<div class='pa-line'><b>{n}.</b> {what}</div>", unsafe_allow_html=True)
                t0 = str(r.get("table_no") or "")
                t = c[1].selectbox("Table number", TABLES, index=TABLES.index(t0) if t0 in TABLES else None,
                                   key=f"pa_rt_{rid}", label_visibility="collapsed")
                b = c[2].number_input("Number of boxes", min_value=0.0, step=1.0, format="%g",
                                      value=float(pa._num(r.get("boxes_moved")) or 0), key=f"pa_rb_{rid}",
                                      label_visibility="collapsed")
                if t and t != t0:
                    r["table_no"] = t
                if b and b != (pa._num(r.get("boxes_moved")) or 0):
                    r["boxes_moved"] = b
                if not b:                 # an item cannot be 0: delete it or edit it
                    z = st.columns([3, 1.2, 1.2], vertical_alignment="center")
                    z[0].error(f"Line {n}: boxes cannot be 0. Delete the item or edit it?")
                    if z[1].button("🗑 Delete the item", key=f"pa_rz_{rid}", width="stretch"):
                        rows.remove(r)
                        st.rerun()
                    if z[2].button("✎ Edit the item", key=f"pa_re_{rid}", width="stretch"):
                        st.session_state.pop(f"pa_rb_{rid}", None)      # back to the last number
                        st.rerun()
                if c[3].button("✕", key=f"pa_rx_{rid}", help="Remove this line", width="stretch"):
                    rows.remove(r)
                    st.rerun()


def _clock(stamp) -> str:
    try:
        return pd.to_datetime(str(stamp)).strftime("%I:%M %p").lstrip("0")
    except (TypeError, ValueError):
        return ""


def _last_times(rows, name_key: str, time_key: str) -> dict[str, str]:
    """Executive name -> the latest time a lot was given to them."""
    out: dict[str, str] = {}
    for r in rows:
        n, t = str(r.get(name_key) or "").strip() or "Name not recorded (older entry)", str(r.get(time_key) or "")
        if t and t > out.get(n, ""):
            out[n] = t
    return out


def _to_top() -> None:
    """After Add the page goes back up to the fruits."""
    if not st.session_state.pop("pa_top", False):
        return
    import streamlit.components.v1 as components
    components.html("<script>const d = window.parent.document;"
                    "['stMain', 'stAppViewContainer'].forEach(t => {const e = d.querySelector"
                    "('[data-testid=\"' + t + '\"]'); if (e) e.scrollTo({top: 0, behavior: 'smooth'});});"
                    "window.parent.scrollTo(0, 0);</script>", height=0)


def render(user: User, nxt: str = "") -> None:
    common.show_flash()
    st.markdown(CSS, unsafe_allow_html=True)
    _to_top()
    common.page_head("Pre-Production Actual", "What goes onto the grading tables: one entry per lot taken out", user)
    try:
        m = masters.load_masters()
        saved = pa.read()
        brand_tab = pa.read_brands()
        exec_tab = pa.read_executives()
        _, parent_tab = mapping_sheet.load()
    except SheetError as e:
        common.sheet_error(e, "Could not load the masters.")
        return

    cities = [c for c in m.cities() if user.sees_all_cities or user.in_my_cities(c)]
    top = st.columns([1, 3])
    day = common.day_input(top[0], "pa_day")
    city = cities[0] if len(cities) == 1 else ""
    if len(cities) > 1:       # 27 Nov (user): the city is chosen, never assumed
        with top[1]:
            city = st.pills("City", cities, key="pa_city") or ""

    ready = bool(day and city)
    sku = m.sku[m.sku["City"] == city] if city else m.sku
    parents = sorted({str(p).strip() for p in sku["Parent SKU"] if str(p).strip()}, key=str.casefold)
    if ready and not parents:
        st.info("No fruits mapped for this city yet.")
        return
    if not ready:
        st.session_state.pop(_fk(), None)
    just = st.session_state.get("pa_just")
    if just and ready and _pending() and not st.session_state.get(_fk()):
        # 27 Nov (user): after Add it must be obvious what comes next
        with st.container(key="pa_next"):
            b1, b2 = st.columns([3, 1.3], vertical_alignment="center")
            b1.markdown(f"<div class='pa-next'>✓ Added: {just}<br><b>Next: pick the next fruit below</b>, "
                        "or save and go to production.</div>", unsafe_allow_html=True)
            if b2.button("Save / Proceed for production", icon=":material/arrow_forward:", key="pa_go_top",
                         type="primary", width="stretch"):
                _confirm(_pending(), user, nxt)
    elif st.session_state.get(_fk()):
        st.session_state.pop("pa_just", None)
    parent = st.pills("Pick the next fruit from inventory" if just and _pending() else "Fruit picked from inventory",
                      parents, key=_fk(), disabled=not ready)
    if not ready:
        st.caption("Choose the " + " and the ".join(x for x, ok in (("date", day), ("city", city)) if not ok)
                   + " first.")
    elif parent:
        _entry_card(parent, city, day, parent_tab, saved, brand_tab, exec_tab, user, nxt)
    else:
        st.caption("Pick a fruit to add what goes onto the tables.")

    rows = _pending()
    if rows:
        st.markdown(f"#### Added · {len(rows)} to save")
        _added(rows)
        if st.button("Save", type="primary", icon=":material/save:", key="pa_save"):
            _confirm(rows, user)

    if ready:
        _saved_today(saved, city, day, exec_tab, user)


def _sec(n: int, title: str) -> str:
    """Section head: '1 · TITLE' on a laptop, a 'Step 1' chip + title on a phone (CSS picks one)."""
    return (f"<div class='pa-sec'><span class='chip'>Step {n}</span><span><span class='num'>{n} · </span>"
            f"{title}</span></div>")


def _locked(col, label: str, val, unit: str, size: str) -> None:
    """Box kg / Pcs per box come from the master only (26 Nov, user): shown, never typed."""
    if val:
        body = f"{val:g}<small>{unit}</small> <span title='From the master'>🔒</span>"
        cls = "pa-ro has"
    else:
        body, cls = (("<span class='lg'>Choose a spec size first</span><span class='sm'>Spec size first</span>",
                      "pa-ro") if not size else ("Not in master", "pa-ro miss"))
    col.markdown(f"<div class='pa-l'>{label}</div><div class='{cls}'>{body}</div>", unsafe_allow_html=True)


def _entry_card(parent: str, city: str, day, parent_tab, saved, brand_tab=None, exec_tab=None, user=None,
                nxt: str = "") -> None:
    opts = pa.option_rows(parent, parent_tab, saved, brand_tab)
    k = f"pa_{pa.pkey(parent)}"
    only_box = False      # 27 Nov (user): a blueberry tray has pieces too (12 punnets, 1.5 kg)
    with st.container(key="pa_card"):
        when = f"{city} · {day.strftime('%d/%m/%Y')}"
        st.markdown(f"<div class='pa-hd'><div><b>New lot on table</b><small>{parent}</small></div>"
                    f"<span>{when}</span></div>"
                    f"<div class='pa-hd-m'><b>{parent}</b><i>New lot on table</i><small>{when}</small></div>",
                    unsafe_allow_html=True)
        s1 = st.container(key="pa_step_1")
        s1.markdown(_sec(1, "Fruit picked from inventory"), unsafe_allow_html=True)
        r1 = s1.columns(4)
        with r1[0]:
            origin = _pick("Origin", pa.choices(opts, "origin"), f"{k}_o")
        with r1[1]:
            variety = _pick("Variety", pa.choices(opts, "variety", origin=origin), f"{k}_v")
        with r1[2]:
            sw = pa.size_weights(opts, origin=origin, variety=variety)
            flat = [w[0] for w in sw.values() if len(w) == 1]
            usual = max(set(flat), key=flat.count) if flat else None

            def _spec(s, sw=sw, usual=usual):      # "60C · 10 kg": a spec that only comes in the other box
                w = sw.get(s) or []
                return f"{s} · {w[0]:g} kg" if len(w) == 1 and usual is not None and w[0] != usual else s
            size = _pick("Spec size", list(sw), f"{k}_s", blank=False, fmt=_spec)
        with r1[3]:   # brands per SKU (fruit + origin + variety + size) from the Brand_Master tab
            b_opts = pa.brands(opts, origin, variety, size)
            brand = _typed("Brand name", b_opts, f"{k}_b", "Choose or type new")

        _, pcs0 = pa.defaults(opts, origin=origin, variety=variety, size=size) if size else (None, None)
        weights = pa.box_weights(opts, origin=origin, variety=variety, size=size) if size else []
        pcs0 = 0 if only_box else int(pcs0 or 0)
        s2 = st.container(key="pa_step_2")
        s2.markdown(_sec(2, "Weight of the box"), unsafe_allow_html=True)
        r2 = s2.columns(1 if only_box else 2)
        if len(weights) > 1:      # several box weights in the master: the user says which box was taken
            wk = f"{k}_w_{origin}_{variety}_{size}"
            w = r2[0].selectbox("Box kg", weights, index=None, placeholder="Choose the box weight", key=wk,
                                format_func=lambda x: f"{x:g} kg")
            box_kg = float(w or 0)
        else:
            box_kg = float(weights[0]) if weights else 0.0
            _locked(r2[0], "Box kg", box_kg, "kg", size)
        pcs = pcs0                # 27 Nov (user): the count is never typed; only the box weight is chosen
        if not only_box:
            if pcs0 or not size:
                _locked(r2[1], "Pcs/box", pcs0, "pcs", size)
            elif pa.pkey(parent) in pr_piece_only():     # 3 Dec (user): Kiwi is sold in pieces; type the count
                pcs = int(r2[1].number_input("Pcs/box", min_value=0, step=1, value=None, placeholder="Pieces in a box",
                                             key=f"{k}_pcs_{origin}_{variety}_{size}") or 0)
            else:
                r2[1].markdown("<div class='pa-l'>Pcs/box</div><div class='pa-ro'>Kg only</div>",
                               unsafe_allow_html=True)

        s3 = st.container(key="pa_step_3")
        s3.markdown(_sec(3, "Assign to grading executive"), unsafe_allow_html=True)
        r3 = s3.columns(4)
        names = pa.executives(exec_tab, city)
        names += [n for n in dict.fromkeys(r.get("executive", "") for r in _pending() if r.get("city") == city)
                  if n and n.casefold() not in {x.casefold() for x in names}]
        ek = f"pa_ex_{pa.pkey(city)}"
        with r3[0]:    # names of this city only; ＋ Add name onboards a new one for the city at once
            person = _typed("Executive name", names, ek, "Choose or type new")
            _new_name(city, person, names)
        table = r3[1].selectbox("Table number", TABLES, index=None, placeholder="Choose…", key=f"{k}_t")
        with r3[2].container(key=f"pa_box_{k}"):
            boxes = st.number_input("Number of boxes", min_value=0.0, step=1.0, value=None,
                                    key=f"{k}_n", placeholder="Enter number", format="%g")
        stock = r3[3].selectbox("Stock", pa.STOCK_CHOICES, index=0, key=f"{k}_st")

        if boxes and box_kg:
            s3.markdown(f"<div class='pa-sub'>= {boxes * box_kg:g} kg on table "
                        f"{table or '?'}{f' · {pcs * boxes:g} pcs' if pcs else ''}</div>", unsafe_allow_html=True)
        entry = {"production_date": day.isoformat(), "city": city, "parent_sku": parent, "origin": origin,
                 "variety": variety, "brand": brand, "size": size, "box_kg": box_kg, "pcs_per_box": pcs or "",
                 "table_no": table or "", "boxes_moved": boxes or 0, "stock_type": stock, "executive": person}
        missing = [("Box kg (choose the weight)" if len(weights) > 1 else "Box kg (not in master)")
                   if m == "Box kg" and size else m for m in pa.entry_errors(entry)]
        foot = st.container(key="pa_foot")
        f1, f2, f3 = foot.columns([2, 1, 1.5], vertical_alignment="center")
        total = max(5, len(missing))
        left = (f"<span>Still to fill: {', '.join(missing)}</span>" if missing else "")
        f1.markdown(f"<div class='pa-prog'><b>{total - len(missing)} of {total} filled</b>{left}"
                    f"<div class='bar'><div style='width:{max(4, round(100 * (total - len(missing)) / total))}%'></div>"
                    "</div></div>", unsafe_allow_html=True)
        # never disabled: a number just typed is taken when the button is clicked (no Enter needed)
        if f2.button("Add another lot", icon=":material/add:", key=f"{k}_add", width="stretch"):
            if missing:
                st.toast("Still to fill: " + ", ".join(missing), icon="⚠️")
            else:
                _pending().append({**entry, "added_at": config.now_iso(), "rid": uuid.uuid4().hex[:8]})
                for x in (f"{k}_n", f"{k}_t"):
                    st.session_state.pop(x, None)
                # a fresh fruit row for the next SKU (a new key, so no fruit stays highlighted)
                st.session_state["pa_fruit_n"] = st.session_state.get("pa_fruit_n", 0) + 1
                st.session_state["pa_top"] = True
                st.session_state["pa_just"] = _line_name(entry)
                st.rerun()
        # 27 Nov (user): save here itself and go on to production (a filled card is included)
        if f3.button("Save and proceed for production", icon=":material/arrow_forward:", key=f"{k}_go",
                     width="stretch", type="primary"):
            todo = _pending() + ([] if missing else [entry])
            if not todo:
                st.toast("Nothing to save yet. Still to fill: " + ", ".join(missing), icon="⚠️")
            else:
                if not missing:
                    _pending().append({**entry, "added_at": config.now_iso(), "rid": uuid.uuid4().hex[:8]})
                    for x in (f"{k}_n", f"{k}_t"):
                        st.session_state.pop(x, None)
                _confirm(_pending(), user, nxt)


def _saved_today(saved: pd.DataFrame, city: str, day, exec_tab=None, user=None) -> None:
    """27 Nov (user): ONE table, 'Total Production Items Taken', with the executive name after #.
    Executive name, table and boxes can be corrected right in the table (✎ columns), then Save changes."""
    if saved is None or saved.empty or "production_date" not in saved.columns or "entry_id" not in saved.columns:
        return
    d = saved[(saved["production_date"].astype(str).str[:10] == day.isoformat())
              & (saved["city"].astype(str) == city)]
    if d.empty:
        return
    recs = d.to_dict("records")
    ids = [str(r.get("entry_id") or "") for r in recs]

    def txt(v):
        return "" if v is None or (isinstance(v, float) and v != v) else str(v).strip()
    def g(v):
        n = pa._num(v)
        return f"{n:g}" if n else ""
    EX, TB, BX = "Executive name ✎", "Table ✎", "Boxes ✎"
    base = pd.DataFrame({
        "No": [str(i) for i in range(1, len(recs) + 1)],        # text = left aligned (user 27 Nov)
        EX: [txt(r.get("executive")) or None for r in recs],
        "Fruit": [txt(r.get("parent_sku")) for r in recs], "Origin": [txt(r.get("origin")) for r in recs],
        "Variety": [txt(r.get("variety")) for r in recs], "Brand name": [txt(r.get("brand")) for r in recs],
        "Spec size": [txt(r.get("size")) for r in recs],
        "Box kg": [g(r.get("box_kg")) for r in recs], "Pcs/box": [g(r.get("pcs_per_box")) for r in recs],
        TB: [txt(r.get("table_no")) or None for r in recs],
        BX: [g(r.get("boxes_moved")) or "0" for r in recs],
        "Stock": [txt(r.get("stock_type")) for r in recs],
        "Given at": [_clock(r.get("saved_at")) for r in recs], "By": [txt(r.get("saved_by")).split("@")[0] for r in recs],
        "Kg on table": [f"{round((pa._num(r.get('box_kg')) or 0) * (pa._num(r.get('boxes_moved')) or 0), 2):g}"
                        for r in recs]})
    st.markdown(f"#### {day.strftime('%d/%b/%y')} - Total Production Items Taken · {len(recs)}")
    names = pa.executives(exec_tab, city)
    names += [n for n in dict.fromkeys(x for x in base[EX] if x) if n.casefold() not in {y.casefold() for y in names}]
    nonce = st.session_state.get("pa_saved_n", 0)
    # 27 Nov (user): the table stays as it was (white cells, its own size); only the HEADER is tinted
    # (theme.dataframeHeaderBackgroundColor in .streamlit/config.toml)
    out = st.data_editor(
        base, hide_index=True, width="stretch", num_rows="fixed", key=f"pa_saved_{day}_{city}_{nonce}",
        disabled=[c for c in base.columns if c not in (EX, TB, BX)],
        column_config={EX: st.column_config.SelectboxColumn(EX, options=names, required=False),
                       TB: st.column_config.SelectboxColumn(TB, options=TABLES, required=True),
                       BX: st.column_config.TextColumn(BX, validate=r"^\s*\d+(\.\d+)?\s*$", max_chars=8)})
    st.caption("To correct a saved line, change its **Executive name**, **Table** or **Boxes** in the table "
               "(the ✎ columns), then press Save changes. A new name is added with ＋ Add name in the card above.")
    changes, bad, zero, notes = {}, [], {}, []
    for k, eid in enumerate(ids):
        ch, what = {}, []
        if (out[EX].iloc[k] or "") != (base[EX].iloc[k] or ""):
            ch["executive"] = out[EX].iloc[k] or ""
            what.append(f"Executive {base[EX].iloc[k] or '—'} → {ch['executive'] or '—'}")
        if (out[TB].iloc[k] or "") != (base[TB].iloc[k] or ""):
            ch["table_no"] = out[TB].iloc[k] or ""
            what.append(f"Table {base[TB].iloc[k] or '—'} → {ch['table_no'] or '—'}")
        b = pa._num(out[BX].iloc[k]) or 0
        b0 = pa._num(base[BX].iloc[k]) or 0
        if b != b0:
            ch["boxes_moved"] = b
            what.append(f"Boxes {b0:g} → {b:g}")
        if not ch:
            continue
        name = f"No {k + 1} · " + " · ".join(x for x in (base["Fruit"].iloc[k], base["Variety"].iloc[k],
                                                          base["Spec size"].iloc[k]) if x)
        if not eid or not out[TB].iloc[k]:
            bad.append(k + 1)
        elif not b:                      # an item cannot be 0: delete it or go back and edit it
            zero[eid] = name
        else:
            changes[eid] = ch
            notes.append(f"**{name}**: " + ", ".join(what))
    if changes or bad or zero:
        c = st.columns([1.2, 1, 3], vertical_alignment="center")
        if bad:
            c[2].warning(f"No {', '.join(map(str, bad))}: the table cannot be empty.")
        if c[0].button(f"Save changes · {len(changes) + len(zero)}", type="primary", icon=":material/save:",
                       key="pa_saved_ok", disabled=bool(bad) or not (changes or zero), width="stretch"):
            _sure(changes, notes, zero, getattr(user, "email", ""), nonce)
        if c[1].button("Undo", key="pa_saved_undo", width="stretch"):
            st.session_state["pa_saved_n"] = nonce + 1
            st.rerun()


@st.dialog("Are you sure?")
def _sure(changes: dict, notes: list[str], zero: dict, email: str, nonce: int) -> None:
    """27 Nov (user): every correction of a saved line is confirmed; a line set to 0 boxes is either
    deleted entirely or taken back to be edited — it never stays at 0."""
    if zero:
        st.error("Boxes cannot be 0. Delete the item, or go back and edit it.")
        for name in zero.values():
            st.markdown(f"- **{name}**: boxes changed to 0")
    if notes:
        st.markdown("These lines will be changed:" if not zero else "Also changed:")
        for n in notes:
            st.markdown(f"- {n}")

    def apply(delete: bool) -> None:
        try:
            backend = get_backend()
            n = pa.update_entries(backend, changes, email) if changes else 0
            d = pa.delete_entries(backend, list(zero)) if delete and zero else 0
        except SheetError as e:
            st.error(f"Not saved. {e}")
            return
        st.session_state["pa_saved_n"] = nonce + 1
        common.flash("success", " · ".join(x for x in (f"{n} line(s) changed" if n else "",
                                                        f"{d} item(s) deleted" if d else "") if x) or "Nothing changed.")
        st.rerun()
    c1, c2 = st.columns(2)
    if zero:
        if c1.button("🗑 Delete the item" + ("s" if len(zero) > 1 else ""), type="primary", width="stretch",
                     key="pa_sure_del"):
            apply(True)
        if c2.button("✎ Edit the item" + ("s" if len(zero) > 1 else ""), width="stretch", key="pa_sure_edit"):
            st.rerun()          # back to the table: the number is still there to correct
    else:
        if c1.button("Yes, change", type="primary", width="stretch", key="pa_sure_yes"):
            apply(False)
        if c2.button("Back", width="stretch", key="pa_sure_back"):
            st.rerun()


def pr_piece_only() -> set:
    """Fruits sold in piece lots only (core.processed.PIECE_ONLY)."""
    from core import processed
    return set(processed.PIECE_ONLY)
