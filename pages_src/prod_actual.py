"""Pre-Production Actual page (25 Nov, trial): put lots on grading tables.

Fruit (parent SKU) is the only header; everything else is picked from short dropdowns
(Brand can also be typed). Entries collect in a preview list and are saved together."""
from __future__ import annotations


import pandas as pd
import streamlit as st

from core import config, indents, mapping_sheet, masters
from core import prod_actual as pa
from core.auth import User
from core.sheets import SheetError, get_backend
from pages_src import common

BLANK = "—"
TABLES = [str(i) for i in range(1, 11)]

CSS = """<style>
/* 3 Dec (user-approved preview): the trial's form layout in live colours, no blue card border */
.st-key-pa_card {border:0; padding:0; background:#FFFFFF;}
.pa-hd {font-size:1.08rem; background:#F4F8FE; color:#0C447C; border-radius:12px; padding:10px 14px;
  display:flex; justify-content:space-between; align-items:center; font-weight:800; flex-wrap:wrap; gap:6px;}
.pa-hd span {background:#fff; color:#0C447C; border:1px solid #B5D4F4; border-radius:999px; padding:2px 10px;
  font-size:0.86rem; font-weight:700;}
.pa-sec {font-size:.82rem; font-weight:800; letter-spacing:.04em; text-transform:uppercase; color:#2C5496;
  text-align:left; margin:14px 0 2px 2px; display:flex; align-items:center; gap:10px;}
.pa-sec .chip {display:none; height:24px; padding:0 10px; border-radius:999px; background:#E6F1FB; color:#0C447C;
  font-size:.76rem; font-weight:700; align-items:center; white-space:nowrap; letter-spacing:0; text-transform:none;}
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
.st-key-pa_card [class*="_go"] button {background:#1F6B4A; border-color:#1F6B4A; color:#fff; font-weight:800;}
.st-key-pa_card [data-testid="stWidgetLabel"] p {font-size:.86rem; font-weight:700; color:#475569;}
.st-key-pa_card [data-baseweb="select"] > div, .st-key-pa_card [data-testid="stNumberInputContainer"],
.st-key-pa_card [data-testid="stTextInputRootElement"] {border:1px solid #c9d3e0; border-radius:12px; background:#fff;}
.st-key-pa_card [data-baseweb="select"] div, .st-key-pa_card input {font-weight:600;}
.st-key-pa_card button[data-testid="stNumberInputStepUp"],
.st-key-pa_card button[data-testid="stNumberInputStepDown"] {display:none;}
.pa-l {font-size:.86rem; font-weight:700; color:#475569; text-align:left; margin-bottom:6px;}
.pa-ro {height:42px; border-radius:12px; background:#E6F1FB; display:flex; align-items:center; justify-content:flex-start;
  padding:0 12px; gap:6px; font-weight:800; color:#0C447C; cursor:not-allowed;}
.pa-ro small {font-size:0.72rem; color:#185FA5; font-weight:700;}
.pa-ro.miss {background:#FCEBEB; color:#791F1F;}
.st-key-pa_foot {border-top:1px solid #E3E8F0; margin-top:14px; padding-top:12px;}
.pa-todo {background:#FAEEDA; color:#633806; border-radius:999px; padding:4px 12px; font-size:0.94rem; font-weight:700;}
.pa-bar {height:6px; border-radius:3px; background:#E3E8F0; margin-top:10px; overflow:hidden;}
.pa-bar div {height:6px; border-radius:3px; background:#2563EB;}
.pa-sub {font-size:0.9rem; color:#185FA5; font-weight:700; text-align:left; margin:6px 0 0 0;}
.st-key-pa_card [class*="_add"] button {background:#2563EB; border-color:#2563EB; color:#fff;
  font-weight:800;}
/* 9 Dec (user): date and city = two dark dropdowns side by side; fruits in one row that scrolls sideways */
.st-key-pa_top [data-testid="stSelectbox"] [role="group"] {background:#1f2329 !important; border-color:#1f2329 !important;
 border-radius:999px !important;}
.st-key-pa_top [data-testid="stSelectbox"] input {color:#fff !important; -webkit-text-fill-color:#fff !important;
 font-weight:700 !important;}
.st-key-pa_top [data-testid="stSelectbox"] input::placeholder {color:#c9ccd1 !important; -webkit-text-fill-color:#c9ccd1 !important;}
.st-key-pa_top [data-testid="stSelectbox"] svg {fill:#fff !important; color:#fff !important;}
.st-key-pa_fruits div:has(> button) {flex-wrap:nowrap !important; overflow-x:auto !important; scrollbar-width:none;
 padding-bottom:4px;}
.st-key-pa_fruits div:has(> button)::-webkit-scrollbar {display:none;}
.st-key-pa_fruits button {flex:0 0 auto !important; white-space:nowrap;}
[class*="st-key-pa_exdel_"] button {min-height:40px; padding:0 8px; color:#b42318; font-size:18px; line-height:1;}
/* 12 Dec (user): "+ New" next to Brand name / Executive name, green tick to add */
[class*="st-key-pa_nwb_"] button {min-height:40px; padding:0 10px; background:#e3f4e8 !important; color:#1e7a3c !important;
 border:1px solid #bfe3c9 !important; font-weight:700; white-space:nowrap;}
[class*="st-key-pa_nwok_"] button {min-height:40px; padding:0 10px; background:#1e7a3c !important; color:#fff !important;
 border-color:#1e7a3c !important; font-weight:800;}
[class*="st-key-pa_nwx_"] button {min-height:40px; padding:0 10px;}
.pa-lbl {font-size:14px; font-weight:600; margin:0 0 4px 0; line-height:1.6; color:inherit;}
[class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:.4rem !important;}
[class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div {min-width:0 !important;}
[class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div:first-child {flex:1 1 auto !important; width:auto !important;}
[class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div:not(:first-child) {flex:0 0 auto !important; width:auto !important;}
@media (max-width: 640px) {
[class*="st-key-pa_exdel_"] {display:none !important;}
.st-key-pa_card [data-testid="stHorizontalBlock"] > div:has([class*="st-key-pa_nwrow_"]) {flex:1 1 100% !important;
 width:100% !important; min-width:100% !important; order:9;}
[class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div:has([class*="st-key-pa_exdel_"]) {display:none !important;}
 .st-key-pa_top [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:.5rem !important;}
 .st-key-pa_top [data-testid="stHorizontalBlock"] > div {min-width:0 !important; width:50% !important;
 flex:1 1 50% !important;}
 .st-key-pa_top [data-testid="stHorizontalBlock"] > div:nth-child(3) {display:none !important;}
  .pa-sec .chip {display:inline-flex;} .pa-sec .num {display:none;}
  .pa-sec {text-transform:none; letter-spacing:0; font-size:.95rem; margin:0 0 4px 0;}
  .st-key-pa_card [class*="st-key-pa_step_"] {border:1px solid #E3E8F0; border-radius:16px; padding:12px 12px 14px;
    background:#fff; margin-top:10px;}
  .st-key-pa_card [class*="st-key-pa_step_"] [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important; gap:.6rem !important;}
  .st-key-pa_card [class*="st-key-pa_step_"] [data-testid="stHorizontalBlock"] > div {
    min-width:calc(50% - .3rem) !important; width:calc(50% - .3rem) !important; flex:1 1 calc(50% - .3rem) !important;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] {flex-direction:column !important; gap:.6rem !important;}
  .st-key-pa_foot [data-testid="stHorizontalBlock"] > div {width:100% !important; min-width:100% !important;}
  .st-key-pa_card [class*="st-key-pa_step_"] [data-testid="stHorizontalBlock"] > div:has([class*="st-key-pa_nwrow_"]) {
    min-width:100% !important; width:100% !important; flex:1 1 100% !important; order:9;}
  .st-key-pa_card [class*="st-key-pa_step_"] [class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] {
    flex-wrap:nowrap !important; gap:.4rem !important;}
  .st-key-pa_card [class*="st-key-pa_step_"] [class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div {
    min-width:0 !important; width:auto !important; flex:0 0 auto !important;}
  .st-key-pa_card [class*="st-key-pa_step_"] [class*="st-key-pa_nwrow_"] [data-testid="stHorizontalBlock"] > div:first-child {
    flex:1 1 auto !important;}
}
</style>"""


def _pick(label: str, opts: list[str], key: str, blank: bool = True, fmt=None) -> str:
    vals = ([BLANK] if blank else []) + opts
    if st.session_state.get(key) not in vals:
        st.session_state.pop(key, None)
    v = st.selectbox(label, vals, key=key, placeholder="Choose…", index=None if not blank else 0,
                     format_func=fmt or str)
    return "" if v in (None, BLANK) else v


def _type_new(key: str, hint: str):
    """The typing row of "+ New": text box + green tick + x. Returns the name on the tick, False on x, else None."""
    c = st.columns([5, 1, 1], gap="small", vertical_alignment="bottom")
    t = c[0].text_input(hint, key=f"{key}_nwtxt", placeholder=hint, label_visibility="collapsed")
    with c[1].container(key=f"pa_nwok_{key}"):
        ok = st.button("✓", key=f"{key}_nwok", help="Add")
    with c[2].container(key=f"pa_nwx_{key}"):
        no = st.button("✕", key=f"{key}_nwx", help="Cancel")
    if no:
        return False
    if ok:
        v = " ".join(str(t or "").split())
        if not v:
            st.toast("Type the name first", icon="⚠️")
            return None
        return v
    return None


def _brand_box(opts: list[str], key: str, where: str) -> str:
    """12 Dec (user): Brand name = pick from the list, or "+ New" -> type -> green tick. The list never adds by itself."""
    mode, newk = f"{key}_nwmode", f"{key}_nwval"
    added = st.session_state.get(newk)
    if added and added.casefold() not in {o.casefold() for o in opts}:
        opts = opts + [added]
    st.markdown("<div class='pa-lbl'>Brand name</div>", unsafe_allow_html=True)
    with st.container(key=f"pa_nwrow_{key}"):
        if st.session_state.get(mode):
            v = _type_new(key, "Type the new brand")
            if v is False:
                st.session_state[mode] = False
                st.rerun()
            if v:
                same = next((o for o in opts if o.casefold() == v.casefold()), None)
                st.session_state[newk] = None if same else v
                st.session_state[key] = same or v
                st.session_state[mode] = False
                st.session_state.pop(f"{key}_nwtxt", None)
                st.rerun()
            return ""
        if st.session_state.get(key) not in opts:
            st.session_state.pop(key, None)
        c = st.columns([5, 1], gap="small", vertical_alignment="bottom")
        b = c[0].selectbox("Brand name", opts, key=key, index=None, placeholder="Pick a brand",
                           label_visibility="collapsed")
        with c[1].container(key=f"pa_nwb_{key}"):
            if st.button("＋ New", key=f"{key}_nwbtn"):
                st.session_state[mode] = True
                st.rerun()
    b = " ".join(str(b or "").split())
    if b and added and b.casefold() == added.casefold():
        st.markdown(_NEW_TICK.format(f"New brand · added for {where} · saved with this lot"), unsafe_allow_html=True)
    return b


def _typed(label: str, opts: list[str], key: str, hint: str) -> str:
    """A dropdown the user can also type a new value into (same box, Enter adds it)."""
    cur = st.session_state.get(key)
    if cur and cur not in opts:
        opts = opts + [cur]
    v = st.selectbox(label, opts, key=key, index=None, placeholder=hint, accept_new_options=True)
    v = " ".join(str(v or "").split())
    if v and v.casefold() not in {str(x).casefold() for x in opts if x != cur}:
        st.markdown(_NEW_TICK.format(f"New {label.split()[0].lower()} · saved with this lot"),
                    unsafe_allow_html=True)
    return v


# 12 Dec (user): a small green tick tells the team a typed name is new and will be added
_NEW_TICK = ("<div style='font-size:12px;color:#1e7a3c;margin:-6px 0 4px'>"
             "<span style='display:inline-block;width:15px;height:15px;line-height:15px;text-align:center;"
             "border-radius:50%;background:#e3f4e8;margin-right:4px'>✓</span>{}</div>")


def _new_name(city: str, name: str, names: list[str]) -> None:
    """A name typed into the Executive name box that is not on this city's list is saved for the city at once
    (once per session) and shows in the list straight away (9 Dec). Number-only text is never saved."""
    done = st.session_state.setdefault("pa_exec_added", set())
    key = (city.casefold(), name.casefold())
    if not name or key in done or name.casefold() in {x.casefold() for x in names} or not pa.valid_name(name):
        return
    u = st.session_state.get("user") or {}
    try:
        pa.add_executive(get_backend(), city, name, str(u.get("email", "")))
    except Exception as e:  # noqa: BLE001
        st.toast(f"Name not saved: {e}", icon="⚠️")
        return
    done.add(key)
    c = city.casefold()
    st.session_state.setdefault("pa_exec_extra", {}).setdefault(c, []).append(name)
    st.session_state.setdefault("pa_exec_gone", {}).get(c, set()).discard(name.casefold())
    st.toast(f"Added {name} to {city}", icon="✅")


def _exec_names(city: str, names: list[str]) -> list[str]:
    """The city's names + names added this session − names removed this session."""
    c = city.casefold()
    extra = st.session_state.get("pa_exec_extra", {}).get(c, [])
    gone = st.session_state.get("pa_exec_gone", {}).get(c, set())
    seen, out = set(), []
    for n in list(names) + list(extra):
        if n.casefold() in gone or n.casefold() in seen:
            continue
        seen.add(n.casefold())
        out.append(n)
    return sorted(out, key=str.casefold)


def _on_exec(city: str, names: list[str], ek: str) -> None:
    name = " ".join(str(st.session_state.get(ek) or "").split())
    if not name or name.casefold() in {x.casefold() for x in names}:
        return    # a name already on the list can always be chosen (so an old wrong one can be removed)
    if not pa.valid_name(name):
        st.session_state[ek] = None
        st.session_state["pa_ex_bad"] = name
        return
    _new_name(city, name, names)


@st.dialog("Remove this name?")
def _remove_exec(city: str, name: str, ek: str) -> None:
    st.markdown(f"Remove **{name}** from the {city} executive list? Lots already saved keep the name.")
    a, b = st.columns(2)
    if a.button("Remove", type="primary", key="pa_exrm_yes", width="stretch"):
        try:
            pa.remove_executive(get_backend(), city, name)
        except Exception as e:  # noqa: BLE001
            st.error(f"Not removed: {e}")
            return
        c, n = city.casefold(), name.casefold()
        st.session_state.setdefault("pa_exec_gone", {}).setdefault(c, set()).add(n)
        extra = st.session_state.setdefault("pa_exec_extra", {})
        extra[c] = [x for x in extra.get(c, []) if x.casefold() != n]
        st.session_state.setdefault("pa_exec_added", set()).discard((c, n))
        st.session_state["pa_ex_clear"] = ek
        st.toast(f"Removed {name}", icon="🗑️")
        st.rerun()
    if b.button("Cancel", key="pa_exrm_no", width="stretch"):
        st.rerun()


def _exec_box(city: str, names: list[str], ek: str, k: str) -> str:
    """Executive name: choose, or type a new name (added at once); × removes the chosen name (laptop only)."""
    if st.session_state.get("pa_ex_clear") == ek:
        st.session_state.pop("pa_ex_clear", None)
        st.session_state[ek] = None    # set (not pop), so the box really shows empty
    names = _exec_names(city, names)
    cur = st.session_state.get(ek)
    opts = names + ([cur] if cur and cur not in names else [])
    mode = f"{ek}_nwmode"
    person = ""
    st.markdown("<div class='pa-lbl'>Executive name</div>", unsafe_allow_html=True)
    with st.container(key=f"pa_nwrow_{k}_ex"):
        if st.session_state.get(mode):      # 12 Dec (user): "+ New" -> type -> green tick adds it for the city
            v = _type_new(f"{k}_ex", "Type the person's name")
            if v is False:
                st.session_state[mode] = False
                st.rerun()
            if v:
                same = next((x for x in names if x.casefold() == v.casefold()), None)
                if not same and not pa.valid_name(v):
                    st.session_state["pa_ex_bad"] = v
                else:
                    if not same:
                        _new_name(city, v, names)
                    st.session_state[ek] = same or v
                    st.session_state[mode] = False
                    st.session_state.pop(f"{k}_ex_nwtxt", None)
                    st.rerun()
        else:
            c = st.columns([5, 1, 1], gap="small", vertical_alignment="bottom")
            v = c[0].selectbox("Executive name", opts, key=ek, index=None, placeholder="Pick a name",
                               label_visibility="collapsed")
            person = " ".join(str(v or "").split())
            with c[1].container(key=f"pa_nwb_{k}_ex"):
                if st.button("＋ New", key=f"{k}_ex_nwbtn"):
                    st.session_state[mode] = True
                    st.rerun()
            known = bool(person) and person.casefold() in {x.casefold() for x in names}
            if c[2].button("×", key=f"pa_exdel_{pa.pkey(city)}", disabled=not known,
                           help="Remove this name from the city's list"):
                _remove_exec(city, person, ek)
    if person and person.casefold() in {x.casefold() for x in st.session_state.get("pa_exec_extra", {})
                                          .get(city.casefold(), [])}:
        st.markdown(_NEW_TICK.format(f"New name · added to {city}"), unsafe_allow_html=True)
    bad = st.session_state.pop("pa_ex_bad", None)
    if bad:
        st.caption(f":red[“{bad}” is not a name: type the person's name.]")
    return person


def _loose_box(r: dict) -> float:
    """The part of a saved line that was typed as loose pieces (Returns, 12 Dec), in boxes."""
    per = pa._num(r.get("pcs_per_box"))
    return (pa._num(r.get("loose_pcs")) or 0) / per if per else 0.0


def _whole(r: dict) -> float:
    return max(0.0, (pa._num(r.get("boxes_moved")) or 0) - _loose_box(r))


def _whole_extra(r: dict) -> float:
    return _loose_box(r)


def _sec(n: int, title: str) -> str:
    """Section head: '1 · TITLE' on a laptop, a 'Step 1' chip + title on a phone (CSS picks one)."""
    return (f"<div class='pa-sec'><span class='chip'>Step {n}</span><span><span class='num'>{n} · </span>"
            f"{title}</span></div>")


def _fk() -> str:
    """Key of the fruit row; it changes after every Add so the row comes back with nothing chosen."""
    return f"pa_parent_{st.session_state.get('pa_fruit_n', 0)}"


def _line_name(r: dict) -> str:
    bits = [r.get("parent_sku", ""), r.get("variety", ""), r.get("size", ""), r.get("executive", ""),
            f"table {r.get('table_no', '')}", f"{pa._num(r.get('boxes_moved')) or 0:g} boxes"]
    return " · ".join(str(b) for b in bits if str(b).strip())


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


def _day_pick(box):
    """9 Dec (user): the date as a dropdown (two weeks back .. tomorrow). The day chosen is shared with the
    other Pre-production pages, as common.day_input does."""
    from datetime import timedelta
    today = config.now_ist().date()
    opts = [today + timedelta(days=d) for d in range(1, -15, -1)]
    cur = st.session_state.get("pa_day") or st.session_state.get("o2_day") or today
    if cur not in opts:
        opts = sorted(set(opts) | {cur}, reverse=True)
    if st.session_state.get("pa_day") not in opts:
        st.session_state.pop("pa_day", None)
    day = box.selectbox("Date", opts, key="pa_day", index=opts.index(cur),
                        format_func=lambda d: d.strftime("%a %d %b %Y"))
    st.session_state["o2_day"] = day
    return day


def _facilities(city: str) -> list[str]:
    """9 Dec (user): Taken from facility = the city's stock facilities when set (Mumbai), else the city's own
    facilities (Bangalore: Cheemchandra, Spar, Huskur)."""
    try:
        return list(config.stock_facilities(city) or config.facilities(city) or [])
    except Exception:  # noqa: BLE001
        return []



def render(user: User, nxt: str = "") -> None:
    common.show_flash()
    st.markdown(CSS, unsafe_allow_html=True)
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
    old = st.session_state.pop("pa_rows", None) or []      # lines added before 7 Dec's change: saved now
    for r in old:
        pa.add_later(get_backend(), {k: v for k, v in r.items() if k not in ("added_at", "rid")}, user.email)
    _body(user, m, saved, brand_tab, exec_tab, parent_tab, cities)


@st.fragment
def _body(user: User, m, saved, brand_tab, exec_tab, parent_tab, cities: list[str]) -> None:
    """7 Dec (user): the whole entry area is one fragment, so picking a fruit, filling the card and Add
    redraw only this part; Add saves the line in the background and goes straight to the next fruit."""
    _to_top()
    with st.container(key="pa_top"):   # 9 Dec (user): date and city = two dark dropdowns side by side
        top = st.columns([1, 1, 2])
        day = _day_pick(top[0])
        city = cities[0] if len(cities) == 1 else ""
        if len(cities) > 1:  # 27 Nov (user): the city is chosen, never assumed
            if st.session_state.get("pa_city") not in cities:
                st.session_state.pop("pa_city", None)
            city = top[1].selectbox("Dispatch City", cities, key="pa_city", index=None,
                                    placeholder="Choose…") or ""

    ready = bool(day and city)
    sku = m.sku[m.sku["City"] == city] if city else m.sku
    parents = sorted({str(p).strip() for p in sku["Parent SKU"] if str(p).strip()}, key=str.casefold)
    if ready and not parents:
        st.info("No fruits mapped for this city yet.")
        return
    if not ready:
        st.session_state.pop(_fk(), None)
    just = st.session_state.get("pa_just")
    if just and ready and not st.session_state.get(_fk()):
        # 7 Dec (user): Add is saved at once; nothing to confirm, only what comes next
        with st.container(key="pa_next"):
            st.markdown(f"<div class='pa-next'>✓ Added: {just}<br><b>Pick the next fruit below.</b></div>",
                        unsafe_allow_html=True)
    elif st.session_state.get(_fk()):
        st.session_state.pop("pa_just", None)
    with st.container(key="pa_fruits"):   # 9 Dec (user): one row, scrolls sideways
        parent = st.pills("Pick the next fruit from inventory" if just else "Fruit picked from inventory",
                          parents, key=_fk(), disabled=not ready)
    if not ready:
        st.caption("Choose the " + " and the ".join(x for x, ok in (("date", day), ("city", city)) if not ok)
                   + " first.")
    elif parent:
        _entry_card(parent, city, day, parent_tab, saved, brand_tab, exec_tab, user)
    else:
        st.caption("Pick a fruit to add what goes onto the tables.")

    if ready:
        _saved_today(saved, city, day, exec_tab, user)


def _usual_source(city: str, day, parent: str) -> str:
    """5 Dec: the facility the Batching sheet says most lines of this fruit come from (delivery today or
    tomorrow of this production day); '' when none is set."""
    from datetime import timedelta
    from core import transfers
    try:
        take = transfers.read_take_from()
        if not take:
            return ""
        lines = indents.current_rows(indents.read_lines())
    except Exception:  # noqa: BLE001 - only a default
        return ""
    days = [day.isoformat(), (day + timedelta(days=1)).isoformat()]
    return transfers.usual_take_from(take, days, city, parent, lines)


def _locked(col, label: str, val, unit: str, size: str) -> None:
    """Box kg / Pcs per box come from the master only (26 Nov, user): shown, never typed."""
    if val:
        body = f"{val:g}<small>{unit}</small> <span title='From the master'>🔒</span>"
        cls = "pa-ro"
    else:
        body, cls = ("Choose a spec size first", "pa-ro") if not size else ("Not in master", "pa-ro miss")
    col.markdown(f"<div class='pa-l'>{label}</div><div class='{cls}'>{body}</div>", unsafe_allow_html=True)


def _entry_card(parent: str, city: str, day, parent_tab, saved, brand_tab=None, exec_tab=None, user=None,
                nxt: str = "") -> None:
    opts = pa.option_rows(parent, parent_tab, saved, brand_tab)
    k = f"pa_{pa.pkey(parent)}"
    only_box = False      # 27 Nov (user): a blueberry tray has pieces too (12 punnets, 1.5 kg)
    with st.container(key="pa_card"):
        st.markdown(f"<div class='pa-hd'>{parent} · new lot on table<span>{city} · {day.strftime('%d/%m/%Y')}"
                    "</span></div>", unsafe_allow_html=True)
        s1 = st.container(key="pa_step_1")
        s1.markdown(_sec(1, "Fruit picked from inventory"), unsafe_allow_html=True)
        facs = _facilities(city)   # 9 Dec (user): the city's own facilities, as chips; no container no.
        taken_from = ""
        if facs:
            fk = f"{k}_tf"
            if st.session_state.get(fk) not in facs:
                st.session_state.pop(fk, None)
                usual = _usual_source(city, day, parent)
                if usual in facs:
                    st.session_state[fk] = usual
            with s1:
                taken_from = st.pills("Taken from facility", facs, key=fk) or ""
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
            brand = _brand_box(b_opts, f"{k}_b", " · ".join(x for x in (parent, origin) if x))

        _, pcs0 = pa.defaults(opts, origin=origin, variety=variety, size=size) if size else (None, None)
        weights = pa.box_weights(opts, origin=origin, variety=variety, size=size) if size else []
        pcs0 = 0 if only_box else int(pcs0 or 0)
        s2 = st.container(key="pa_step_2")
        s2.markdown(_sec(2, "Weight of the box"), unsafe_allow_html=True)
        r2 = s2.columns(1 if only_box else 2)
        wk = f"{k}_w_{origin}_{variety}_{size}"
        if len(weights) > 1:      # several box weights in the master: the user says which box was taken
            w = r2[0].selectbox("Box kg", weights, index=None, placeholder="Choose or type the box weight", key=wk,
                                format_func=lambda x: f"{float(x):g} kg", accept_new_options=True)
        else:                     # 3 Dec (user): box weight is not locked; the master's weight is only the start
            w = r2[0].number_input("Box kg", min_value=0.0, step=0.5, format="%g", key=wk,
                                   value=float(weights[0]) if weights else None, placeholder="Box weight in kg")
        try:
            box_kg = float(w or 0)
        except (TypeError, ValueError):
            box_kg = 0.0
        pcs = pcs0                # 27 Nov (user): the count is never typed; only the box weight is chosen
        if not only_box:
            if pcs0 or not size:
                _locked(r2[1], "Pcs/box", pcs0, "pcs", size)
            elif pa.pkey(parent) in pr_piece_only():     # 3 Dec (user): Kiwi is sold in pieces; type the count
                dflt = pr_default_pcs(parent)   # 11 Dec (user): Kiwi box = 100 pcs, filled in, can be changed
                pcs = int(r2[1].number_input("Pcs/box", min_value=0, step=1, value=int(dflt) if dflt else None,
                                             placeholder="Pieces in a box",
                                             key=f"{k}_pcs_{origin}_{variety}_{size}") or 0)
            else:
                r2[1].markdown("<div class='pa-l'>Pcs/box</div><div class='pa-ro'>Kg only</div>",
                               unsafe_allow_html=True)

        s3 = st.container(key="pa_step_3")
        s3.markdown(_sec(3, "Assign box to grading executive"), unsafe_allow_html=True)
        # 12 Dec (user): Stock first; Returns can be boxes, loose pieces or both (pieces need Pcs/box)
        sk = f"{k}_st"
        if st.session_state.get(sk) not in pa.STOCK_CHOICES:
            st.session_state.pop(sk, None)
        loose_ok = st.session_state.get(sk, pa.STOCK_CHOICES[0]) == "Returns" and bool(pcs)
        r3 = s3.columns([1, 2, 0.9, 1, 1] if loose_ok else [1, 2, 1, 1])
        stock = r3[0].selectbox("Stock", pa.STOCK_CHOICES, index=0, key=sk)
        names = pa.executives(exec_tab, city)
        ek = f"pa_ex_{pa.pkey(city)}"
        with r3[1]:    # names of this city only; a new name typed here is added for the city at once
            person = _exec_box(city, names, ek, k)
        table = r3[2].selectbox("Table number", TABLES, index=None, placeholder="Choose…", key=f"{k}_t")
        with r3[3].container(key=f"pa_box_{k}"):
            n_box = st.number_input("Number of boxes", min_value=0.0, step=1.0, value=None,
                                    key=f"{k}_n", placeholder="Enter number of box", format="%g")
        n_pcs = None
        if loose_ok:
            with r3[4].container(key=f"pa_pcs_{k}"):
                n_pcs = st.number_input("+ Loose pieces", min_value=0, step=1, value=None,
                                        key=f"{k}_np", placeholder="Pieces")
        boxes = (n_box or 0) + pa.pcs_to_boxes(n_pcs, pcs)

        if loose_ok and n_pcs and box_kg:
            whole = f"{n_box:g} boxes + " if n_box else ""
            st.markdown(f"<div class='pa-sub'>= {whole}{n_pcs:g} pcs = {boxes * pcs:g} pcs ≈ "
                        f"{boxes * box_kg:.2f} kg on table {table or '?'}</div>", unsafe_allow_html=True)
        elif boxes and box_kg:
            st.markdown(f"<div class='pa-sub'>= {boxes * box_kg:g} kg on table "
                        f"{table or '?'}{f' · {pcs * boxes:g} pcs' if pcs else ''}</div>", unsafe_allow_html=True)
        entry = {"production_date": day.isoformat(), "city": city, "parent_sku": parent, "origin": origin,
                 "variety": variety, "brand": brand, "size": size, "box_kg": box_kg, "pcs_per_box": pcs or "",
                 "table_no": table or "", "boxes_moved": boxes or 0, "stock_type": stock, "executive": person,
                 "taken_from": taken_from, "lot_no": "", "loose_pcs": n_pcs or ""}
        missing = pa.entry_errors(entry)
        if loose_ok:
            missing = ["Number of boxes or pieces" if m == "Number of boxes" else m for m in missing]
        if facs and not taken_from:
            missing = ["Taken from facility"] + missing
        foot = st.container(key="pa_foot")
        f1, f2 = foot.columns([2, 1], vertical_alignment="center")
        total = max(5, len(missing))
        done_pct = max(4, round(100 * (total - len(missing)) / total))
        f1.markdown((f"<span class='pa-todo'>Still to fill: {', '.join(missing)}</span>" if missing else "")
                    + f"<div class='pa-bar'><div style='width:{done_pct}%'></div></div>", unsafe_allow_html=True)
        # never disabled: a number just typed is taken when the button is clicked (no Enter needed)
        if f2.button("Add", icon=":material/add:", key=f"{k}_add", width="stretch"):
            if missing:
                st.toast("Still to fill: " + ", ".join(missing), icon="⚠️")
            else:
                # 7 Dec (user): Add = saved. The write runs in the background; the page moves on at once.
                pa.add_later(get_backend(), entry, getattr(user, "email", ""))
                for x in (f"{k}_n", f"{k}_t"):
                    st.session_state.pop(x, None)
                # a fresh fruit row for the next SKU (a new key, so no fruit stays highlighted)
                st.session_state["pa_fruit_n"] = st.session_state.get("pa_fruit_n", 0) + 1
                st.session_state["pa_top"] = True
                st.session_state["pa_just"] = _line_name(entry)
                st.rerun(scope="fragment")


def _saved_today(saved: pd.DataFrame, city: str, day, exec_tab=None, user=None) -> None:
    """27 Nov (user): ONE table, 'Total Production Items Taken', with the executive name after #.
    Executive name, table and boxes can be corrected right in the table (✎ columns), then Save changes."""
    ok = not (saved is None or saved.empty or "production_date" not in saved.columns
              or "entry_id" not in saved.columns)
    recs = saved[(saved["production_date"].astype(str).str[:10] == day.isoformat())
                 & (saved["city"].astype(str) == city)].to_dict("records") if ok else []
    # 7 Dec: lines just added show at once, before the sheet read has them
    wait = pa.waiting(city, day.isoformat(), {str(r.get("entry_id") or "") for r in recs})
    failed = [w for w in wait if w["state"] == "failed"]
    recs += [{**w["entry"], "saved_at": w["at"], "saved_by": w["user"]} for w in wait if w["state"] != "failed"]
    for w in failed:
        e = w["entry"]
        c = st.columns([4, 1, 1], vertical_alignment="center")
        c[0].error(f"Not saved: {_line_name(e)}. {w['error']}")
        if c[1].button("Retry", key=f"pa_retry_{e['entry_id']}", width="stretch"):
            pa.retry(e["entry_id"])
            st.rerun(scope="fragment")
        if c[2].button("Remove", key=f"pa_drop_{e['entry_id']}", width="stretch"):
            pa.forget(e["entry_id"])
            st.rerun(scope="fragment")
    if not recs:
        return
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
        "Fruit": [txt(r.get("parent_sku")) for r in recs],
        **({"Taken from": [txt(r.get("taken_from")) for r in recs]}
           if any(txt(r.get("taken_from")) for r in recs) else {}),
        "Origin": [txt(r.get("origin")) for r in recs],
        "Variety": [txt(r.get("variety")) for r in recs], "Brand name": [txt(r.get("brand")) for r in recs],
        "Spec size": [txt(r.get("size")) for r in recs],
        "Box kg": [g(r.get("box_kg")) for r in recs], "Pcs/box": [g(r.get("pcs_per_box")) for r in recs],
        TB: [txt(r.get("table_no")) or None for r in recs],
        BX: [g(_whole(r)) or "0" for r in recs],
        **({"Loose pcs": [g(r.get("loose_pcs")) for r in recs]} if any(g(r.get("loose_pcs")) for r in recs) else {}),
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
               "(the ✎ columns), then press Save changes. A new name is added with ＋ New in the card above.")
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
            ch["boxes_moved"] = round(b + (_whole_extra(recs[k]) if k < len(recs) else 0), 6)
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
            if not pa.flush(list(changes) + list(zero)):     # a line added seconds ago: wait for its write
                st.error("That line is still being saved. Try again in a few seconds.")
                return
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


def pr_default_pcs(parent):
    from core import processed
    return processed.default_pcs(parent)


def pr_piece_only() -> set:
    """Fruits sold in piece lots only (core.processed.PIECE_ONLY)."""
    from core import processed
    return set(processed.PIECE_ONLY)
