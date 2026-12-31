"""Production Detail Process (27 Nov, trial; was 'Processed · option 2'): by grading executive, + its tracking.

Only tables still in process are listed (folded; tap to open). Inside a table, per item: MT Ready per customer
lot, then left-over / GT / dump once for the item, a sum check (97-102 %), Save draft and Submit. A submitted
item leaves the list (Done today; owners can reopen). Logic: core/processed2.py."""
from __future__ import annotations

import hashlib
import uuid

import pandas as pd
import streamlit as st

from core import config, indents, masters
from core import prod_actual as pa
from core import processed as pr
from core import processed2 as p2
from core.auth import User
from core.sheets import SheetError, get_backend
from pages_src import common

PICK = "Choose…"
LABEL = {"mt_packs": "MT Ready (Cux lots) D1", "mt_loose_kg": "MT Ready (loose kg) D2",
         "left_box": "Vendor lots E1", "left_kg": "Loose kg E2", "left_pcs": "Loose pcs E3",
         "gt_box": "Box F1", "gt_kg": "Loose kg F2", "gt_pcs": "Loose pcs F3",
         "dump_kg": "Dump kg G1", "dump_pcs": "Dump pcs G2"}
PCS_FIELDS = {"left_pcs", "gt_pcs", "dump_pcs"}
SUM_COL = {"empty": ("#F1F5F9", "#64748B"), "low": ("#FAEEDA", "#633806"), "ok": ("#EAF3DE", "#27500A"),
           "over": ("#FCEBEB", "#791F1F")}

CSS = """<style>
.p2-hd {font-size:1.08rem; background:#F4F8FE; border:2px solid #85B7EB; border-radius:12px; padding:8px 12px; color:#0C447C;
  font-weight:800; display:flex; justify-content:space-between; flex-wrap:wrap; gap:6px; margin-bottom:10px;}
.p2-hd span {background:#fff; border:1px solid #B5D4F4; border-radius:999px; padding:2px 10px; font-size:0.88rem;}
[class*="st-key-p2t_"] {background:#fff; border:2px solid #E2E8F0; border-radius:14px; padding:12px 16px 14px 16px;
  margin-bottom:8px;}
[class*="st-key-p2t_"] [data-testid="stMarkdownContainer"] {margin-bottom:0;}
[class*="st-key-p2t_"] [data-testid="stMarkdownContainer"] p {margin-bottom:0;}
[class*="st-key-p2t_on_"] {border-color:#3B82F6;}
.p2-tn {font-weight:800; font-size:1.25rem; color:#000; line-height:1.35;}
.p2-tx {font-size:0.9rem; color:#475569; line-height:1.55; margin-top:2px;}
.p2-var {background:#F3E8FF; color:#6B21A8; border-radius:999px; padding:1px 8px; font-weight:700;}
.p2-st {border-radius:999px; padding:3px 10px; font-size:0.86rem; font-weight:800; display:inline-block;}
[class*="st-key-p2i_"] {background:#fff; border:1px solid #E2E8F0; border-radius:12px; padding:10px;
  margin:0 0 10px 0;}
[class*="st-key-p2mt_"] {background:#F4F8FE; border:2px solid #BFDBFE; border-radius:12px; padding:10px;}
[class*="st-key-p2tb_"] {background:#F8FAFC; border:2px solid #E2E8F0; border-radius:12px; padding:10px;}
.p2-chip {display:inline-block; border-radius:6px; padding:2px 10px; color:#fff; font-size:0.86rem;
  font-weight:800; margin-bottom:4px;}
.p2-no {background:#334155; color:#fff; border-radius:8px; height:40px; display:flex; align-items:center;
  justify-content:center; font-weight:800; margin-top:28px;}
.p2-l {font-size:0.8rem; font-weight:700; color:#475569; text-align:center; margin-bottom:4px; height:24px; line-height:24px;
white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.p2-k {height:40px; border-radius:10px; display:flex; align-items:center; justify-content:center;
  font-weight:800; background:#EFF6FF; color:#1E3A8A;}
.p2-sub {font-size:0.86rem; font-weight:800; margin:6px 0 0 0;}
[class*="st-key-p2i_"] [data-testid="stWidgetLabel"] {justify-content:center; width:100%;}
[class*="st-key-p2i_"] [data-testid="stWidgetLabel"] p {font-size:0.8rem; font-weight:700; color:#475569;
  text-align:center;}
[class*="st-key-p2i_"] input {text-align:center; font-weight:800;}
[class*="st-key-p2i_"] [data-testid="stNumberInputContainer"],
[class*="st-key-p2i_"] [data-testid="stTextInputRootElement"] {border:2px solid #CBD5E1; border-radius:10px;
  background:#fff;}
[class*="st-key-p2i_"] [data-baseweb="select"] > div {border:2px solid #93C5FD; border-radius:10px;
  font-weight:800; background:#fff;}
[class*="st-key-p2i_"] button[data-testid="stNumberInputStepUp"],
[class*="st-key-p2i_"] button[data-testid="stNumberInputStepDown"] {display:none;}
[class*="st-key-p2add_"] button {border:2px dashed #85B7EB; background:#F4F8FE; color:#185FA5; font-weight:800;}
.p2-sum {border-radius:12px; padding:8px 12px; margin:8px 0; font-size:0.9rem; font-weight:800;}
.p2-sum > div {display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;}
.p2-bar {height:8px; border-radius:999px; background:#E2E8F0; overflow:hidden; margin:5px 0;}
.p2-bar div {height:100%;}
.p2-view {border:1px solid #BFDBFE; border-radius:10px; overflow:hidden; margin:6px 0 4px 0; font-size:0.8rem;}
.p2-vh {background:#F4F8FE; color:#0C447C; font-weight:800; padding:5px 10px; display:flex;
  justify-content:space-between; flex-wrap:wrap; gap:6px;}
.p2-vh span:last-child {border-radius:999px; padding:1px 10px;}
.p2-view table {width:100%; border-collapse:collapse;}
.p2-view th {background:#fff; color:#475569; font-size:0.72rem; padding:4px 6px; text-align:center;
  border-bottom:1px solid #E2E8F0;}
.p2-view td {padding:4px 6px; text-align:center; font-weight:700; color:#000; border-bottom:1px solid #F1F5F9;}
.p2-vt td {background:#EFF6FF; color:#1E3A8A; font-weight:800;}
.p2-vf {display:flex; gap:14px; flex-wrap:wrap; padding:5px 10px; font-weight:800;}
.p2-lock {height:40px; border-radius:10px; display:flex; align-items:center; justify-content:center;
  font-weight:700; font-size:0.84rem; background:#F1F5F9; color:#94A3B8; border:1px dashed #CBD5E1;
  cursor:not-allowed;}
.st-key-p2next button {background:#2563EB; border-color:#2563EB; color:#fff; font-weight:800;}
.st-key-p2day button {background:#1F6B4A; border-color:#1F6B4A; color:#fff; font-weight:800;}
.p2-note {border-radius:10px; padding:8px 10px; font-size:0.9rem; font-weight:700; margin-bottom:8px;}
[class*="st-key-p2sub_"] button:not(:disabled) {background:#16A34A; border-color:#15803D; color:#fff;
  font-weight:800;}
.st-key-p2_top [data-testid="stSelectbox"] [role="group"] {background:#1f2329 !important; border-color:#1f2329 !important;
border-radius:999px !important;}
.st-key-p2_top [data-testid="stSelectbox"] input {color:#fff !important; -webkit-text-fill-color:#fff !important;
font-weight:700 !important;}
.st-key-p2_top [data-testid="stSelectbox"] svg {fill:#fff !important; color:#fff !important;}
.st-key-p2_exs div:has(> button) {flex-wrap:nowrap !important; overflow-x:auto !important; scrollbar-width:none;
padding-bottom:4px;}
.st-key-p2_exs div:has(> button)::-webkit-scrollbar {display:none;}
.st-key-p2_exs button {flex:0 0 auto !important; white-space:nowrap;}
.p2-dcards {display:none;}
.p2-dc {border:1px solid #E2E8F0; border-radius:10px; padding:8px 10px; margin-top:7px; background:#fff;}
.p2-dct {display:flex; justify-content:space-between; gap:6px; align-items:flex-start; font-size:0.9rem;}
.p2-dcs {display:grid; grid-template-columns:repeat(4,1fr); margin-top:5px; font-size:0.78rem; text-align:center;
color:#64748B;}
.p2-dcs b {color:#000;}
@media (max-width: 640px) {
[class*="st-key-p2i_"] input {font-size:16px;} .p2-no {margin-top:0;}
.st-key-p2_top [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:8px;}
.st-key-p2_top [data-testid="stHorizontalBlock"] > div {width:50% !important; min-width:0 !important;
flex:1 1 50% !important;}
.st-key-p2_top [data-testid="stHorizontalBlock"] > div:nth-child(3) {display:none !important;}
.st-key-p2_dtbl {display:none !important;}
.p2-dcards {display:block;}
[class*="st-key-p2t_"] {padding:8px 10px;}
[class*="st-key-p2t_"] [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important; flex-direction:row !important;
gap:4px 8px;}
[class*="st-key-p2t_"] [data-testid="stHorizontalBlock"] > div:nth-child(1) {width:100% !important;
flex:1 1 100% !important;}
[class*="st-key-p2t_"] [data-testid="stHorizontalBlock"] > div:nth-child(2),
[class*="st-key-p2t_"] [data-testid="stHorizontalBlock"] > div:nth-child(3) {width:auto !important;
min-width:0 !important; flex:1 1 0 !important;}
.p2-tn {font-size:1rem;} .p2-tx {font-size:0.8rem;}
[class*="st-key-p2mt_"], [class*="st-key-p2tb_"] {padding:8px;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"], [class*="st-key-p2tb_"] [data-testid="stHorizontalBlock"]
{flex-wrap:wrap !important; flex-direction:row !important; gap:4px 6px;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div {min-width:0 !important;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(1) {display:none !important;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(2) {width:38% !important;
flex:0 0 38% !important;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(3),
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(4) {width:28% !important;
flex:1 1 0 !important;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(5) {width:70% !important;
flex:1 1 70% !important;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(6) {width:40px !important;
flex:0 0 40px !important;}
[class*="st-key-p2tb_"] [data-testid="stHorizontalBlock"] > div {width:31% !important; flex:1 1 0 !important;
min-width:0 !important;}
[class*="st-key-p2i_"] [data-testid="stWidgetLabel"] p, .p2-l {font-size:0.7rem !important;}
.p2-lock {font-size:0.7rem; height:38px;}
[class*="st-key-p2i_"], [class*="st-key-p2mt_"], [class*="st-key-p2tb_"] {gap:6px !important;}
[class*="st-key-p2i_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important;
flex-direction:row !important; gap:8px !important;}
[class*="st-key-p2i_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > div {min-width:0 !important;
width:auto !important; flex:1 1 0 !important;}
[class*="st-key-p2i_"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > div:last-child {flex:2 1 0 !important;}
.p2-sum {padding:6px 10px !important; font-size:0.72rem !important; margin:2px 0 !important; line-height:1.25 !important;}
.p2-sum > div {gap:2px 8px !important;} .p2-sum .p2-bar {margin:3px 0 !important;}
[class*="st-key-p2tb_"] .p2-sub {margin:4px 0 0 0 !important; font-size:0.78rem !important; line-height:1.2;}
[class*="st-key-p2i_"] [data-testid="stMarkdownContainer"]:has(.p2-sub),
[class*="st-key-p2i_"] [data-testid="stMarkdownContainer"]:has(.p2-sum) {margin-bottom:0 !important;}
.p2-k {height:34px !important; font-size:0.9rem;}
[class*="st-key-p2mt_"] [data-testid="stHorizontalBlock"] > div:nth-child(5) .p2-l {display:none;}
[class*="st-key-p2i_"] [data-testid="stNumberInputContainer"],
[class*="st-key-p2i_"] [data-testid="stTextInputRootElement"] {height:38px;}
[class*="st-key-p2i_"] [data-testid="stTextInput"] [data-testid="stWidgetLabel"] {display:none !important;}
[class*="st-key-p2i_"] [data-testid="stWidgetLabel"] {min-height:0 !important; height:16px !important; margin-bottom:2px !important;}
[class*="st-key-p2i_"] .p2-l {height:16px !important; line-height:16px !important; margin-bottom:2px !important;}
.p2-hd {font-size:0.95rem;} .p2-hd span {font-size:0.72rem;}
}
</style>"""


def _iid(day: str, city: str, key: str) -> str:
    return hashlib.md5(f"{day}|{city}|{key}".encode()).hexdigest()[:8]


def _new_line(src: dict | None = None) -> dict:
    src = src or {}
    return {"id": uuid.uuid4().hex[:8], "pack": src.get("pack", ""), "mt_packs": src.get("mt_packs"),
            "mt_loose_kg": src.get("mt_loose_kg")}


def _plain(e: dict) -> dict:
    """What gets compared / saved (no widget ids)."""
    return {"lines": [(ln["pack"], pr._f(ln.get("mt_packs")), pr._f(ln.get("mt_loose_kg")))
                      for ln in e["lines"] if ln["pack"]],
            "tbl": {f: pr._f(e["tbl"].get(f)) for f in p2.TABLE_FIELDS}, "comment": e["comment"].strip()}


def _store(day: str, city: str, its: dict, saved: dict) -> dict:
    """Session copy of every item (values survive while a table is folded)."""
    box = st.session_state.setdefault("p2_data", {}).setdefault(f"{day}|{city}", {})
    for key in its:
        if key in box:
            continue
        s = saved.get(f"{day}|{city}|{key}")
        e = {"lines": [_new_line(p2.clean_line(x)) for x in (s["lines"] if s else [])] or [_new_line()],
             "tbl": dict(s["tbl"]) if s else {f: None for f in p2.TABLE_FIELDS},
             "comment": s["comment"] if s else "", "status": s["status"] if s else "new"}
        e["saved"] = _plain(e) if s else None
        box[key] = e
    return box


def _sync(box: dict, day: str, city: str) -> None:
    ss = st.session_state
    for key, e in box.items():
        iid = _iid(day, city, key)
        for ln in e["lines"]:
            k = f"p2_{ln['id']}_pack"
            if k in ss:
                ln["pack"] = "" if ss[k] in (None, PICK) else ss[k]
            for f in p2.MT_FIELDS:
                if f"p2_{ln['id']}_{f}" in ss:
                    ln[f] = ss[f"p2_{ln['id']}_{f}"]
        for f in p2.TABLE_FIELDS:
            if f"p2_{iid}_{f}" in ss:
                e["tbl"][f] = ss[f"p2_{iid}_{f}"]
        if f"p2_{iid}_comment" in ss:
            e["comment"] = str(ss[f"p2_{iid}_comment"] or "")


def _seed(k: str, v, kind: str = "num") -> str:
    if k not in st.session_state:
        st.session_state[k] = ((v or PICK) if kind == "pack" else (str(v or "") if kind == "txt"
                               else (None if v in (None, "") else float(v))))
    return k


def _num(label: str, key: str, value, whole: bool = False) -> None:
    """whole=True (27 Nov, user): pieces and packs are whole numbers, never 2.5."""
    if whole:
        if key not in st.session_state or isinstance(st.session_state[key], float):
            v = st.session_state.get(key, value)
            st.session_state[key] = None if v in (None, "") else int(round(float(v)))
        st.number_input(label, min_value=0, step=1, key=key, format="%d", placeholder="0")
        return
    st.number_input(label, min_value=0.0, step=1.0, key=_seed(key, value), format="%g", placeholder="0")


NO_NAME = "Name not recorded"
ALL = "All"


def _name(it: dict) -> str:
    return " · ".join(x for x in [str(it.get("parent_sku", "")), str(it.get("variety", "")),
                                  str(it.get("size", ""))] if x)


def _ex(it: dict) -> str:
    return str(it.get("executive") or "").strip() or NO_NAME


def _clock(stamp) -> str:
    try:
        return pd.to_datetime(str(stamp)).strftime("%I:%M %p").lstrip("0")
    except (TypeError, ValueError):
        return ""


def _to_top() -> None:
    if not st.session_state.pop("p2_top", False):
        return
    import streamlit.components.v1 as components
    components.html("<script>const d = window.parent.document;"
                    "['stMain', 'stAppViewContainer'].forEach(t => {const e = d.querySelector"
                    "('[data-testid=\"' + t + '\"]'); if (e) e.scrollTo({top: 0, behavior: 'smooth'});});"
                    "window.parent.scrollTo(0, 0);</script>", height=0)


def _day_pick(box):
    """Date as a black dropdown (9 Dec, as Pre-Production Actual); the day carries to the other pages (o2_day)."""
    from datetime import timedelta
    today = pd.to_datetime(config.now_iso()).date()
    opts = [today + timedelta(days=d) for d in range(1, -15, -1)]
    cur = st.session_state.get("p2_daysel") or st.session_state.get("o2_day") or today
    if cur not in opts:
        opts = sorted(set(opts) | {cur}, reverse=True)
    if st.session_state.get("p2_daysel") not in opts:
        st.session_state.pop("p2_daysel", None)
    day = box.selectbox("Date", opts, key="p2_daysel", index=opts.index(cur),
                        format_func=lambda d: d.strftime("%a %d %b %Y"))
    st.session_state["o2_day"] = day
    return day


def render(user: User) -> None:
    """27 Nov (user): 'Production Detail Process', by grading executive. Save just saves, Submit just submits;
    one table at the end to check; 9 Dec (user): no day confirm, Submit per item is the last step."""
    common.show_flash()
    st.markdown(CSS, unsafe_allow_html=True)
    _to_top()
    st.markdown("### Production Detail Process")
    try:
        m = masters.load_masters()
        lots = pa.read()
        lines = indents.current_rows(indents.read_lines())
        saved_df = p2.read()
    except SheetError as e:
        common.sheet_error(e, "Could not load.")
        return
    cities = [c for c in m.cities() if user.sees_all_cities or user.in_my_cities(c)]
    with st.container(key="p2_top"):    # 9 Dec (user): black Date + City dropdowns, as Pre-Production Actual
        top = st.columns([1, 1, 2])
    day = _day_pick(top[0]).isoformat()
    city = cities[0] if cities else ""
    if len(cities) > 1:
        if st.session_state.get("p2_citysel") not in cities:
            st.session_state["p2_citysel"] = cities[0]
        city = top[1].selectbox("Dispatch City", cities, key="p2_citysel") or cities[0]
    raw = lots.copy() if lots is not None and not lots.empty else pd.DataFrame()
    if not raw.empty and "production_date" in raw.columns:
        raw = raw[(raw["production_date"].astype(str).str[:10] == day) & (raw["city"].astype(str) == city)]
    its = p2.items(raw)
    if not its:
        st.info("No lots given to executives for this date yet. Add them on **Pre-Production Actual** first.")
        return
    box = _store(day, city, its, p2.latest(saved_df, day, city))
    _body(its, box, lines, day, city, user, None)    # 9 Dec: no day lock any more


@st.fragment
def _body(its: dict, box: dict, lines, day: str, city: str, user: User, closed: dict | None) -> None:
    _sync(box, day, city)
    locked = bool(closed) and not user.is_owner
    names = list(dict.fromkeys(_ex(it) for it in its.values()))
    names.sort(key=lambda n: (n == NO_NAME, n.casefold()))
    count = {n: sum(1 for it in its.values() if _ex(it) == n) for n in names}
    if closed:
        st.success(f"This day is confirmed · {closed['by']} · {_clock(closed['at'])}."
                   + (" Owners can still correct it." if user.is_owner else " Nothing can be changed."))
    opts = [ALL] + names
    go = st.session_state.pop("p2_ex_go", None)        # set by 'Save and next executive'
    if go in opts:
        st.session_state["p2_ex"] = go
    if st.session_state.get("p2_ex") not in opts:
        st.session_state["p2_ex"] = ALL
    with st.container(key="p2_exs"):    # 9 Dec: one row, scrolls sideways on a phone
        pick = st.pills("Executive", opts, key="p2_ex",
                        format_func=lambda n: f"{n} · {len(its) if n == ALL else count[n]}") or ALL
    shown = names if pick == ALL else [pick]
    cur = st.session_state.get("p2_open")

    def _rank(k: str) -> int:           # 11 Dec: open lots on top (not started, in process), submitted last
        e = box[k]
        if e["status"] == "submitted":
            return 2
        return 1 if (_plain(e)["lines"] or any(_plain(e)["tbl"].values())) else 0

    keys = [k for k, it in its.items() if _ex(it) in shown]
    order = sorted(keys, key=_rank)     # stable: the table order is kept inside each part
    parts = [("Open", [k for k in order if _rank(k) < 2]), ("Submitted", [k for k in order if _rank(k) == 2])]
    for title, ks in parts:
        if not ks:
            continue
        boxes = sum(pr._f(its[k]["boxes_moved"]) for k in ks)
        at = _clock(max((its[k].get("last_at", "") for k in ks), default=""))
        st.markdown(f"<div class='p2-hd'>{title} · {len(ks)}<span>{'Last given ' + at + ' · ' if at else ''}"
                    f"{boxes:g} boxes · {len(parts[1][1])} of {len(keys)} submitted</span></div>",
                    unsafe_allow_html=True)
        for k in ks:
            it, e = its[k], box[k]
            is_open = cur == k
            stt, col = (("Not started", "background:#F1F5F9;color:#475569"),
                        ("In process", "background:#FAEEDA;color:#633806"),
                        ("Submitted", "background:#EAF3DE;color:#27500A"))[_rank(k)]
            who = f"{_ex(it)} · " if pick == ALL else ""
            with st.container(key=f"p2t_{'on' if is_open else 'off'}_{_iid(day, city, k)}"):
                c = st.columns([4, 1.4, 1], vertical_alignment="center")
                c[0].markdown(f"<div class='p2-tn'>Table {it['table_no']} · {_name(it)}</div><div class='p2-tx'>"
                              f"{who}Taken: {_taken(it)}{_short(it, e)}</div>", unsafe_allow_html=True)
                c[1].markdown(f"<span class='p2-st' style='{col}'>{stt}</span>", unsafe_allow_html=True)
                word = "▲ Close" if is_open else ("✎ Edit" if e["status"] == "submitted" else "▼ Open")
                if c[2].button(word, key=f"p2_tog_{_iid(day, city, k)}", width="stretch", disabled=locked):
                    st.session_state["p2_open"] = None if is_open else k
                    st.rerun(scope="fragment")
            if is_open and not locked:
                _item(it, e, lines, day, city, user)
    if pick != ALL and not locked:
        nxt = names[(names.index(pick) + 1) % len(names)] if len(names) > 1 else ""
        c = st.columns([2, 1.6])
        with c[1].container(key="p2next"):
            if st.button(f"Save and next executive: {nxt} →" if nxt else "Save", key="p2_next", width="stretch"):
                _save_all([k for k, it in its.items() if _ex(it) == pick], its, box, day, city, user)
                if nxt:
                    st.session_state["p2_ex_go"] = nxt
                    st.session_state["p2_open"] = None
                    st.session_state["p2_top"] = True
                st.rerun()
    _entered(its, box, day)
    _day_end(its, box, day, city, user, closed)


def _taken(it: dict) -> str:
    unit = "trays" if pa.box_only(it.get("parent_sku", "")) else "boxes"
    pcs = f" · {it['taken_pcs']:,.0f} pcs" if it.get("taken_pcs") else ""
    return f"{pr._f(it['boxes_moved']):g} {unit} · {it['taken_kg']:,.1f} kg{pcs}"


def _short(it: dict, e: dict) -> str:
    """One line of what is SAVED for a folded item."""
    sv = e.get("saved")
    if not sv or not (sv["lines"] or any(sv["tbl"].values())):
        return ""
    lines = [{"pack": p, "mt_packs": n, "mt_loose_kg": kg} for p, n, kg in sv["lines"]]
    t = p2.total(it, lines, sv["tbl"])
    return (f"<br><b>Saved:</b> MT {t['mt_kg']:,.1f} · left over {t['left_kg']:,.1f} · GT {t['gt_kg']:,.1f} · "
            f"Dump {t['dump_kg']:,.1f} kg · sum {pr.pct(t['sum'])}")


def _locked(col, label: str, text: str) -> None:
    col.markdown(f"<div class='p2-l'>{label}</div><div class='p2-lock' title='{text}'>🔒 {text}</div>",
                 unsafe_allow_html=True)


def _pcs_fix(it: dict, iid: str, user: User) -> None:
    """11 Dec: a piece fruit (Kiwi) saved on Pre-Production Actual without Pcs/box: MT packs can't be turned
    into kg. Type the count here; it is written onto the saved lot(s) of this table."""
    with st.container(key=f"p2pcs_{iid}", border=True):
        st.markdown("<div style='color:#92400E;font-weight:600'>Pieces per box missing for this lot. "
                    "Type it to get MT kg (it is saved on the lot).</div>", unsafe_allow_html=True)
        c = st.columns([1.2, 1, 2], vertical_alignment="bottom")
        n = c[0].number_input("Pcs/box", min_value=0, step=1, value=None, placeholder="Pieces in a box",
                              key=f"p2_{iid}_pcsfix")
        if c[1].button("Save Pcs/box", key=f"p2_{iid}_pcsfix_go", type="primary", disabled=not n,
                       width="stretch"):
            ids = it.get("entry_ids") or []
            try:
                done = pa.update_entries(get_backend(), {eid: {"pcs_per_box": int(n)} for eid in ids}, user.email)
            except SheetError as err:
                common.sheet_error(err, "Could not save Pcs/box.")
                return
            if done:
                common.flash("success", f"Saved {int(n)} pcs per box on table {it.get('table_no')}.")
                st.rerun()
            st.error("Could not find this lot in the sheet. Edit it on Pre-Production Actual.")


def _item(it: dict, e: dict, lines, day: str, city: str, user: User) -> None:
    iid = _iid(day, city, it["key"])
    t = p2.total(it, e["lines"], e["tbl"])
    piece = bool(t["x"])
    packs = pr.lot_choices(str(it.get("parent_sku", "")), piece,
                           list(pr.packs_for(lines, str(it.get("parent_sku", "")), day, city)))
    with st.container(key=f"p2i_{iid}"):
        extra = " · ".join(x for x in [str(it.get("origin") or ""), f"brand {it['brand']}" if it.get("brand") else "",
                                       f"{pr._f(it['box_kg']):g} kg box",
                                       f"{pr._f(it.get('pcs_per_box')):g} pcs" if piece else ""] if x)
        st.markdown(f"<div class='p2-tx'>{extra}</div>", unsafe_allow_html=True)
        needs_pcs = (not piece and pr._f(it.get("box_kg")) > 0
                     and (pa.pkey(it.get("parent_sku")) in pr.PIECE_ONLY
                          or any(p2.lot_unit(ln["pack"]) == "PC" for ln in e["lines"])))
        if needs_pcs:
            _pcs_fix(it, iid, user)
        with st.container(key=f"p2mt_{iid}"):
            st.markdown("<span class='p2-chip' style='background:#2563EB'>1 · MT Ready by customer lot</span>",
                        unsafe_allow_html=True)
            used = {ln["pack"] for ln in e["lines"] if ln["pack"]}
            for n, (ln, kg) in enumerate(zip(e["lines"], t["mt_per_line"]), 1):
                c = st.columns([0.4, 1.1, 1.4, 1.4, 1.1, 0.5])
                c[0].markdown(f"<div class='p2-no'>{n}</div>", unsafe_allow_html=True)
                opts = [PICK] + [p for p in packs if p == ln["pack"] or p not in used]
                if ln["pack"] and ln["pack"] not in opts:
                    opts.append(ln["pack"])
                k = _seed(f"p2_{ln['id']}_pack", ln["pack"], "pack")
                if st.session_state.get(k) not in opts:
                    st.session_state[k] = PICK
                bkg = pr._f(it.get("box_kg"))      # '1Box · 9 kg': the box lot shows this item's own box weight
                c[1].selectbox("Customer lot", opts, key=k,
                               format_func=lambda p, bkg=bkg: f"{p} · {bkg:g} kg" if pr.is_box(p) and bkg else p)
                # 27 Nov (user): a piece lot is typed ONLY in packs, a kg lot ONLY in kg (this line only;
                # left over, GT and dump keep every box)
                unit = p2.lot_unit(ln["pack"])
                if unit in ("PC", "Pack"):
                    with c[2]:
                        _num(LABEL["mt_packs"], f"p2_{ln['id']}_mt_packs", ln.get("mt_packs"), whole=True)
                    _locked(c[3], "MT Ready (kg)", "Not for pieces" if unit == "PC" else
                            "Boxes only" if pr.is_box(ln["pack"]) else "Packs only")
                    _drop(ln, "mt_loose_kg")
                elif unit == "Kg":
                    _locked(c[2], "MT Ready (packs)", "Not for kg")
                    _drop(ln, "mt_packs")
                    with c[3]:
                        _num("MT Ready (kg)", f"p2_{ln['id']}_mt_loose_kg", ln.get("mt_loose_kg"))
                else:
                    _locked(c[2], "MT Ready (packs)", "Choose the lot")
                    _locked(c[3], "MT Ready (kg)", "Choose the lot")
                if unit == "PC" and not piece:      # 11 Dec: no pieces per box -> say so, not "0.0 kg"
                    c[4].markdown("<div class='p2-l'>MT kg</div><div class='p2-k' style='color:#B91C1C'>"
                                  "Needs Pcs/box</div>", unsafe_allow_html=True)
                else:
                    c[4].markdown(f"<div class='p2-l'>MT kg</div><div class='p2-k'>{kg:,.1f} kg</div>",
                                  unsafe_allow_html=True)
                if len(e["lines"]) > 1:
                    c[5].markdown("<div class='p2-l'>&nbsp;</div>", unsafe_allow_html=True)
                    if c[5].button("✕", key=f"p2_{ln['id']}_rm", help="Remove this customer lot"):
                        e["lines"].remove(ln)
                        st.rerun(scope="fragment")
            ready = all(ln["pack"] for ln in e["lines"])
            with st.container(key=f"p2add_{iid}"):
                if st.button("＋ Add customer lot", key=f"p2_{iid}_add", width="stretch", disabled=not ready,
                             help=None if ready else "Pick the customer lot above first"):
                    e["lines"].append(_new_line())
                    st.rerun(scope="fragment")
        with st.container(key=f"p2tb_{iid}"):
            st.markdown("<span class='p2-chip' style='background:#475569'>2 · For the whole table (once)</span>",
                        unsafe_allow_html=True)
            for title, colr, fields in [("Left over MT Ready · back to stock", "#1E3A8A",
                                         ["left_box", "left_kg", "left_pcs"]),
                                        ("GT Stock", "#9F1239", ["gt_box", "gt_kg", "gt_pcs"]),
                                        ("Dump", "#5B21B6", ["dump_kg", "dump_pcs"])]:
                st.markdown(f"<div class='p2-sub' style='color:{colr}'>{title}</div>", unsafe_allow_html=True)
                cols = st.columns(3)
                for col, f in zip(cols, fields):
                    if f in PCS_FIELDS and not piece:
                        continue
                    with col:
                        _num(LABEL[f], f"p2_{iid}_{f}", e["tbl"].get(f), whole=f in PCS_FIELDS)
        st.text_input("Comments (optional)", key=_seed(f"p2_{iid}_comment", e["comment"], "txt"),
                      placeholder="Type a note")
        state = p2.state_of(t)
        bg, fg = SUM_COL[state]
        pct = 0 if t["sum"] is None else max(0.0, min(t["sum"], 1.0)) * 100
        st.markdown(f"<div class='p2-sum' style='background:{bg};color:{fg}'><div><span>Table {it['table_no']} sum "
                    f"check · (MT + GT + Dump) ÷ used</span><span>{t['out_kg']:,.1f} of {t['used_kg']:,.1f} kg · "
                    f"{pr.pct(t['sum']) if state != 'empty' else '–'}</span></div><div class='p2-bar'><div "
                    f"style='width:{pct:.0f}%;background:{fg}'></div></div><div style='font-weight:600'><span>"
                    f"Efficiency (all customer lots) {pr.pct(t['efficiency']) if state != 'empty' else '–'}</span>"
                    f"<span>MT {t['mt_kg']:,.1f} · GT {t['gt_kg']:,.1f} · Dump {t['dump_kg']:,.1f} · left over "
                    f"{t['left_kg']:,.1f} kg</span></div></div>", unsafe_allow_html=True)
        if state == "over":
            st.markdown(f"<div class='p2-note' style='background:#FCEBEB;color:#791F1F'>Can't save or submit · "
                        f"{pr.pct(t['sum'])} of the kg used. It can't be more than 102%. Check MT / GT / Dump."
                        "</div>", unsafe_allow_html=True)
        elif state == "low":
            st.markdown(f"<div class='p2-note' style='background:#FAEEDA;color:#633806'>{t['to_go']:,.1f} kg not "
                        "accounted yet (target 97–102%).</div>", unsafe_allow_html=True)
        why = p2.submit_block(t, st.session_state.get(f"p2_{iid}_comment", e["comment"])) \
            if state not in ("over", "empty") else ""
        if why:
            st.markdown(f"<div class='p2-note' style='background:#FCEBEB;color:#791F1F'>{why} Save still works."
                        "</div>", unsafe_allow_html=True)
        # never disabled and no pop-up: Save just saves, Submit just submits (user 27 Nov)
        c = st.columns([1, 2])
        if c[0].button("Save", key=f"p2_{iid}_save", width="stretch"):
            _write(it, e, "draft", day, city, user, state)
        with c[1].container(key=f"p2sub_{iid}"):
            if st.button("✓ Submit", key=f"p2_{iid}_submit", width="stretch"):
                _write(it, e, "submitted", day, city, user, state)


def _drop(ln: dict, field: str) -> None:
    """Empty the MT box that is locked for this lot type (and its widget value)."""
    ln[field] = None
    st.session_state.pop(f"p2_{ln['id']}_{field}", None)


def _write(it: dict, e: dict, status: str, day: str, city: str, user: User, state: str) -> None:
    if state == "over":
        st.toast("Not saved: more than 102% of the kg used.", icon="⚠️")
        return
    if state == "empty":
        st.toast("Nothing entered yet.", icon="⚠️")
        return
    why = p2.submit_block(p2.total(it, e["lines"], e["tbl"]), e["comment"]) if status == "submitted" else ""
    if why:
        st.toast(why, icon="⚠️")
        return
    rows = p2.snapshot(it, e["lines"], e["tbl"], e["comment"], status, day, city, user.email)
    try:
        p2.save(get_backend(), rows)
    except SheetError as err:
        st.error(f"Not saved. {err}")
        return
    e["status"] = status
    e["saved"] = _plain(e)
    if status == "submitted":
        st.session_state["p2_open"] = None
    common.flash("success", f"Table {it['table_no']} · {_name(it)} {'submitted' if status == 'submitted' else 'saved'}.")
    st.rerun()


def _save_all(keys: list[str], its: dict, box: dict, day: str, city: str, user: User,
              submit: bool = False) -> int:
    """Save every changed item of these keys in one write (their status is kept unless `submit`)."""
    rows, done = [], []
    for k in keys:
        it, e = its[k], box[k]
        state = p2.state_of(p2.total(it, e["lines"], e["tbl"]))
        if state in ("over", "empty"):
            continue
        status = "submitted" if submit or e["status"] == "submitted" else "draft"
        if status == "submitted" and e["status"] != "submitted" and \
                p2.submit_block(p2.total(it, e["lines"], e["tbl"]), e["comment"]):
            status = "draft"          # below 95 %, or below 100 % without a comment: stays saved, not submitted
        if e["saved"] == _plain(e) and e["status"] == status:
            continue
        rows += p2.snapshot(it, e["lines"], e["tbl"], e["comment"], status, day, city, user.email)
        done.append((e, status))
    if rows:
        try:
            p2.save(get_backend(), rows)
        except SheetError as err:
            st.error(f"Not saved. {err}")
            return 0
        for e, status in done:
            e["status"] = status
            e["saved"] = _plain(e)
        common.flash("success", f"{len(done)} item(s) saved.")
    return len(done)


def _entered_df(its: dict, box: dict) -> pd.DataFrame:
    rows = []
    for n, (k, it) in enumerate(its.items(), 1):
        e = box[k]
        sv = e.get("saved")
        base = {"No": str(n), "Executive": _ex(it), "Table": it["table_no"], "Fruit": it.get("parent_sku", ""),
                "Variety": it.get("variety", ""), "Spec size": it.get("size", ""),
                "Boxes": f"{pr._f(it['boxes_moved']):g}"}
        if sv and (sv["lines"] or any(sv["tbl"].values())):
            ls = [{"pack": p, "mt_packs": a, "mt_loose_kg": b} for p, a, b in sv["lines"]]
            t = p2.total(it, ls, sv["tbl"])
            rows.append({**base, "Customer lots": ", ".join(x["pack"] for x in ls), "MT kg": f"{t['mt_kg']:,.1f}",
                         "Left over kg": f"{t['left_kg']:,.1f}", "GT kg": f"{t['gt_kg']:,.1f}",
                         "Dump kg": f"{t['dump_kg']:,.1f}", "Sum": pr.pct(t["sum"]),
                         "Efficiency": pr.pct(t["efficiency"]),
                         "Status": "Submitted" if e["status"] == "submitted" else "Saved"})
        else:
            rows.append({**base, "Customer lots": "", "MT kg": "", "Left over kg": "", "GT kg": "", "Dump kg": "",
                         "Sum": "", "Efficiency": "", "Status": "Not started"})
    return pd.DataFrame(rows)


def _entered(its: dict, box: dict, day: str) -> None:
    """The one table at the end of the page to check what was saved (everyone)."""
    df = _entered_df(its, box)
    st.markdown(f"#### {day[8:]}/{pd.to_datetime(day).strftime('%b')}/{day[2:4]} - Production Detail Entered · "
                f"{len(df)}")
    tint = {"Submitted": "#EAF3DE", "Saved": "#FAEEDA"}
    with st.container(key="p2_dtbl"):    # laptop: the table
        st.dataframe(df.style.map(lambda v: f"background-color:{tint[v]}" if v in tint else "", subset=["Status"]),
                     hide_index=True, width="stretch")
    st.markdown(_entered_cards(df), unsafe_allow_html=True)    # phone: one card per lot (9 Dec)


def _entered_cards(df: pd.DataFrame) -> str:
    """Phone view of the day table: one small card per lot (the CSS shows it only on a phone)."""
    from html import escape
    chip = {"Submitted": "background:#EAF3DE;color:#27500A", "Saved": "background:#FAEEDA;color:#633806"}
    out = []
    for r in df.to_dict("records"):
        title = escape(f"{r['No']} · {r['Executive']} · T{r['Table']} · "
                       + " ".join(str(r[c]) for c in ("Fruit", "Variety", "Spec size") if r[c]))
        sty = chip.get(r["Status"], "background:#F1F5F9;color:#475569")
        stt = escape(str(r["Status"]))
        stats = "".join(f"<span>{lab}<br><b>{escape(str(r[c]) or '–')}</b></span>" for lab, c in
                        (("MT kg", "MT kg"), ("GT kg", "GT kg"), ("Dump kg", "Dump kg"), ("Efficiency", "Efficiency")))
        out.append(f"<div class='p2-dc'><div class='p2-dct'><b>{title}</b><span class='p2-st' style='{sty}'>"
                   f"{stt}</span></div><div class='p2-dcs'>{stats}</div></div>")
    return "<div class='p2-dcards'>" + "".join(out) + "</div>"


def _day_end(its: dict, box: dict, day: str, city: str, user: User, closed: dict | None) -> None:
    """9 Dec (user): no 'Confirm the day' any more. Submit on each item is the only step: it is saved to the
    sheet and shown on Production Summary at once."""
    df = _entered_df(its, box)
    sub, not_started = int((df["Status"] == "Submitted").sum()), int((df["Status"] == "Not started").sum())
    st.caption(f"{sub} of {len(df)} submitted · {not_started} not started.")


BAND = {"green": "#EAF3DE", "amber": "#FAEEDA", "yellow": "#FFF6C2", "red": "#FCEBEB"}

# 27 Dec (user: "colours like the G sheet, table view and font like the Production sheet"): the Production Summary
# tables are drawn like the Production sheet (font, size, borders) with the heads and chips of the Mumbai "Auto" tab.
_SUM_CSS = """<style>
.sum-wrap{overflow:auto;max-height:760px;margin:.4rem 0 .6rem;border:1px solid #b9c4ac;border-radius:4px;background:#fff}
.sum-sheet{border-collapse:separate !important;border-spacing:0 !important;width:100%;font-size:.86rem;margin:0 !important;color:#1f1f1f}
.sum-sheet th{position:sticky;top:0;z-index:2;background:#EAF3DE;color:#27500A !important;font-weight:600;text-align:center;
padding:9px 7px !important;border:0 !important;border-right:1px solid #c3cfb5 !important;border-bottom:1px solid #b9c4ac !important;line-height:1.2;white-space:normal;vertical-align:middle}
.sum-sheet th small{display:block;font-weight:500;font-size:.72rem;color:#5d7a43;margin-top:1px}
.sum-sheet td{padding:0 7px !important;height:32px;border:0 !important;border-right:1px solid #dcdfd8 !important;border-bottom:1px solid #dcdfd8 !important;background:#fff;
text-align:center;white-space:nowrap;vertical-align:middle;font-variant-numeric:tabular-nums}
.sum-sheet tr:last-child td{border-bottom:0 !important}
.sum-sheet tbody tr:hover td{background:#FAFCF7}
.sum-sheet .l{text-align:left} .sum-sheet .n{text-align:right} .sum-sheet .b{font-weight:700} .sum-sheet .z{color:#b5bab1}
.sum-sheet tr>*:last-child{border-right:0 !important}
.sum-sheet td.no{background:#F6F8F3;color:#6b756f;font-size:.8rem}
.sum-sheet .fz{position:sticky;z-index:1;box-shadow:-1px 0 0 #dcdfd8;box-sizing:content-box;overflow:hidden;text-overflow:ellipsis} .sum-sheet th.fz{z-index:3;box-shadow:-1px 0 0 #c3cfb5} .sum-sheet td.fz:first-child{box-shadow:-3px 0 0 #F6F8F3} .sum-sheet th.fz:first-child{box-shadow:-3px 0 0 #EAF3DE} .sum-sheet .fe{border-right:1px solid #8ea07a !important;box-shadow:2px 0 4px rgba(39,80,10,.14)}
.sum-sheet tbody tr:hover td.fz{background:#FAFCF7}
.sum-sheet .chip,.sum-c .chip{display:inline-block;padding:1px 9px;border-radius:999px;font-size:.8rem;line-height:19px;font-weight:500;white-space:nowrap}
.sum-sheet .pill,.sum-c .pill{display:inline-block;min-width:54px;padding:1px 9px;border-radius:5px;font-weight:700;line-height:19px;text-align:center}
.sum-sheet td.wrap{white-space:normal;min-width:104px;max-width:260px;text-align:left;font-size:.8rem;color:#4b554e;line-height:1.3;padding-top:3px !important;padding-bottom:3px !important}
.sum-cust{display:flex;flex-wrap:wrap;gap:2px 18px;align-items:baseline;margin:.9rem 0 0;font-size:.86rem;color:#4b554e}
.sum-cust>b{font-size:1.05rem;color:#1F6B4A} .sum-cust span b{color:#1f1f1f}
.sum-cards{display:none}
@media (max-width:640px){
.sum-sheet .fz{position:static} .sum-sheet th.fz{position:sticky;left:auto !important;z-index:2}
.sum-wrap.has-cards{display:none} .sum-cards{display:block}
.sum-c{border:1px solid #cfd8c4;border-radius:14px;background:#fff;margin-bottom:.7rem;overflow:hidden;color:#1f1f1f}
.sum-c .hd{background:#EAF3DE;padding:.6rem .8rem;display:flex;justify-content:space-between;align-items:center;gap:8px}
.sum-c .hd .chip{margin:2px 4px 2px 0}
.sum-c .gr{display:grid;grid-template-columns:repeat(3,1fr)}
.sum-c .gr div{padding:.45rem .8rem;border-top:1px solid #eef0ea;font-weight:600;font-size:.92rem}
.sum-c .gr small{display:block;font-weight:400;color:#6b756f;font-size:.74rem}
.sum-c .ft{padding:.45rem .8rem;border-top:1px solid #eef0ea;color:#4b554e;font-size:.82rem}
}
</style>"""


PILL_FG = {"#EAF3DE": "#27500A", "#FAEEDA": "#854F0B", "#FFF6C2": "#6B5600", "#FCEBEB": "#A32D2D"}


def _chip_html(txt: str, kind: str) -> str:
    """A name in its colour, the same as its dropdown chip in the Google Sheets."""
    from html import escape
    from core import auto_style as sty
    known = sty.STATUS.get(txt) if kind == "status" else None
    if known:
        bg, fg = known
    else:
        fill = sty.chip_of(txt, "" if kind == "status" else kind)["dropdownStyle"]
        bg, fg = ("#%02x%02x%02x" % tuple(round(fill[k]["rgbColor"][x] * 255) for x in ("red", "green", "blue"))
                  for k in ("backgroundColorStyle", "foregroundColorStyle"))
    return f'<span class="chip" style="background:{bg};color:{fg}">{escape(txt)}</span>'


def _pill(txt: str, bg: str) -> str:
    from html import escape
    return f'<span class="pill" style="background:{bg};color:{PILL_FG.get(bg.upper(), "#1f1f1f")}">{escape(txt)}</span>' if bg else escape(txt)


def _sheet_html(df: pd.DataFrame, chips: dict | None = None, paint: dict | None = None, left: tuple = (),
                wrap: tuple = (), num: tuple = (), bold: tuple = (), freeze: dict | None = None, cards: str = "") -> str:
    """28 Dec (user): one table in the Production sheet's look (green head, roomy rows). `chips` {column: kind} = names in
    the Google Sheets' dropdown colours, `paint` {column: fn(value) -> colour of the % pill}, `num` = right-aligned
    numbers, `freeze` {first columns: width px} = stay in
    place while the table is scrolled sideways, as frozen panes in Excel, `cards` = the phone's cards (else the table scrolls)."""
    import re
    from html import escape
    chips, paint, freeze = chips or {}, paint or {}, freeze or {}
    lefts, at = {}, 0
    for f, w in freeze.items():
        lefts[f], at = at, at + w
    last = next(reversed(freeze), None)

    def side(c):
        return " ".join(x for x in ("l" if c in left else "n" if c in num else "", "no" if c in ("No", "#") else "",
                                    "fz" if c in lefts else "", "fe" if c == last else "") if x)

    def pin(c):
        return f' style="left:{lefts[c] or -1}px;width:{freeze[c] - 15}px;min-width:{freeze[c] - 15}px;max-width:{freeze[c] - 15}px"' if c in lefts else ""

    def th(c):
        m = re.fullmatch(r"(.*?)\s*(\([^()]*\))", str(c).replace("\n", " "))      # "MT kg (K)" -> K small, under it
        txt = f"{escape(m.group(1))}<small>{escape(m.group(2)[1:-1])}</small>" if m else escape(str(c))
        wide = f' style="min-width:{min(150, max(44, round(len(str(c)) * 3.6)))}px"' if freeze else ""
        return f'<th class="{side(c)}"{pin(c) or wide}>{txt}</th>'

    def td(c, v):
        txt = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
        cls = " ".join(x for x in ("wrap" if c in wrap else "", side(c), "b" if c in bold else "") if x)
        if txt in ("", "–", "-"):
            return f'<td class="{cls} z"{pin(c)}>–</td>'
        if c in chips:
            return f'<td class="{cls}"{pin(c)}>{_chip_html(txt, chips[c])}</td>'
        return f'<td class="{cls}"{pin(c)}>{_pill(txt, paint[c](txt)) if c in paint else escape(txt)}</td>'
    head = "".join(th(c) for c in df.columns)
    body = "".join("<tr>" + "".join(td(c, v) for c, v in zip(df.columns, row)) + "</tr>"
                   for row in df.itertuples(index=False, name=None))
    return (f"{_SUM_CSS}\n<div class='sum-wrap{' has-cards' if cards else ''}'><table class='sum-sheet'><thead><tr>{head}</tr>"
            f"</thead><tbody>{body}</tbody></table></div>" + (f"<div class='sum-cards'>{cards}</div>" if cards else ""))


def _cat_cards(show: pd.DataFrame) -> str:
    """Category efficiency on a phone: one card per row."""
    from html import escape
    out = []
    for r in show.to_dict("records"):
        names = "".join(_chip_html(r[c], k) for c, k in (("Fruit", "fruit"), ("Variety", "variety"), ("Country", "origin"),
                                                         ("Brand", "brand")) if r[c])
        eff_c = "Category Efficiency % (K / J)"
        eff = r[eff_c]
        cells = "".join(f"<div><small>{lab}</small>{escape(str(r[c]) or '–')}</div>" for lab, c in (
            ("Boxes", "Boxes"), ("Kg taken", "Kg taken"), ("Lotting loss kg", p2.LOT_KG), ("MT", eff_c),
            ("GT", "GT Created % (L / J)"), ("Dump", "Dump % (M / J)")))
        out.append(f"<div class='sum-c'><div class='hd'><div>{names}</div>{_pill(eff, _pct_band(eff)) if eff else ''}</div>"
                   f"<div class='gr'>{cells}</div><div class='ft'>{escape(str(r['Counts clubbed']))} · {escape(str(r['Status']))}</div></div>")
    return "".join(out)


def _pct_band(v) -> str:
    n = pr._f(str(v).replace("%", "")) / 100 if str(v).endswith("%") else None
    b = p2.eff_band(n)
    return BAND[b] if b else ""


def _pct_sum(v) -> str:
    n = pr._f(str(v).replace("%", "")) / 100 if str(v).endswith("%") else None
    return "" if n is None else pr.sum_colour(n)[0]


_TOP_CSS = """<style>
.st-key-t2_filters [data-testid="stDateInputField"],
.st-key-t2_filters .react-aria-ComboBox > div[role="group"]{background:#1f2328!important;border:0!important;
border-radius:12px!important;height:42px!important;min-height:42px!important;box-shadow:0 2px 6px rgba(0,0,0,.18)}
.st-key-t2_filters [data-testid="stDateInputField"] *{color:#fff!important;font-weight:500}
.st-key-t2_filters [data-testid="stDateInputField"] button{background:transparent!important}
.st-key-t2_filters .react-aria-ComboBox input{color:#fff!important;-webkit-text-fill-color:#fff!important;
background:transparent!important;caret-color:#fff;font-weight:500}
.st-key-t2_filters .react-aria-ComboBox button{color:#fff!important;background:transparent!important}
.st-key-t2_filters .react-aria-ComboBox svg{fill:#fff!important;color:#fff!important}
.st-key-t2_quick,.st-key-t2_quick>div,.st-key-t2_quick [data-testid="stButtonGroup"]{min-height:0!important}
.st-key-t2_quick [role="radiogroup"]{box-sizing:border-box;width:100%!important;margin:0!important;background:#1f2328;border-radius:12px;height:42px;padding:4px;gap:2px;
flex-wrap:nowrap!important;box-shadow:0 2px 6px rgba(0,0,0,.18)}
.st-key-t2_quick button{background:transparent!important;border:0!important;border-radius:9px!important;height:34px!important;
min-height:34px!important;padding:0 6px!important;flex:1 1 auto!important;color:#fff!important;box-shadow:none!important}
.st-key-t2_quick button *{color:#fff!important;white-space:nowrap}
.st-key-t2_quick button:hover{background:#343a41!important}
.st-key-t2_quick button[aria-checked="true"]{background:#59616b!important}
</style>"""


QUICK = ["Today", "Yesterday", "Last 7 days", "This month"]


def quick_range(name: str, today):
    """(from, to) of a quick pick; "Last 7 days" = today and the 6 days before."""
    from datetime import timedelta
    if name == "Yesterday":
        return today - timedelta(days=1), today - timedelta(days=1)
    if name == "Last 7 days":
        return today - timedelta(days=6), today
    if name == "This month":
        return today.replace(day=1), today
    return today, today


def moved(d1, d2, changed: str, single: bool):
    """(from, to) after one box was changed. While one day is shown, To follows From; a range keeps its other end,
    unless the two would cross."""
    if changed == "from":
        return d1, d1 if single or d2 < d1 else d2
    return (d2, d2) if d2 < d1 else (d1, d2)


def _dates(top):
    """27 Dec (user): the dates of Production Summary: quick picks (the lit one is what From / To say; none for any
    other range), From and To. Opens on the day of the other Pre-production pages; only a single day is handed
    back to them, so a range never moves the entry pages to an old date."""
    s, today = st.session_state, config.now_ist().date()
    if not s.get("t2_day") or not s.get("t2_to"):
        s["t2_day"] = s["t2_to"] = s.get("o2_day") or today
    s["t2_single"] = s["t2_day"] == s["t2_to"]

    def _quick():
        if s.get("t2_quick"):
            s["t2_day"], s["t2_to"] = quick_range(s["t2_quick"], today)

    def _box(which):
        if s.get("t2_day") and s.get("t2_to"):
            s["t2_day"], s["t2_to"] = moved(s["t2_day"], s["t2_to"], which, s.get("t2_single", True))
    s["t2_quick"] = next((q for q in QUICK if quick_range(q, today) == (s["t2_day"], s["t2_to"])), None)
    top[0].segmented_control("Dates", QUICK, key="t2_quick", on_change=_quick, width="stretch")
    d1 = top[1].date_input("From", key="t2_day", format="DD/MM/YYYY", on_change=_box, args=("from",))
    d2 = top[2].date_input("To", key="t2_to", format="DD/MM/YYYY", on_change=_box, args=("to",))
    if d1 == d2:
        s["o2_day"] = d1
    return d1, d2


def render_tracking(user: User) -> None:
    """27 Nov (user): 'Production Summary' with two views: the Production tracker (as before) and Category
    efficiency (fruit + variety + country + brand, counts clubbed). One date, or a date range."""
    common.show_flash()
    st.markdown("### Production Summary")
    try:
        m = masters.load_masters()
        from core import prod_v3      # 25 Dec (user): the new pre-production pages' vendor lots too
        lots, saved = prod_v3.as_old(None, pa.read(), p2.read())
    except SheetError as e:
        common.sheet_error(e, "Could not load.")
        return
    cities = [c for c in m.cities() if user.sees_all_cities or user.in_my_cities(c)]
    # 27 Dec (user: "better ui, matching and aligning", then the date range): one row of dark boxes like the
    # Production sheet's filters: quick picks, From, To, city
    st.markdown(_TOP_CSS, unsafe_allow_html=True)
    top = st.container(key="t2_filters").columns([2.1, 1, 1, 1.4], vertical_alignment="bottom")
    d1, d2 = _dates(top)
    city = cities[0] if cities else ""
    if len(cities) > 1:
        if st.session_state.get("t2_city") not in cities:
            st.session_state["t2_city"] = cities[0]
        city = top[3].selectbox("Dispatch City", cities, key="t2_city") or cities[0]
    elif city:
        top[3].selectbox("Dispatch City", [city], key="t2_city_one", disabled=True)
    days = {d.date().isoformat() for d in pd.date_range(d1, d2)}
    label = d1.isoformat() if d1 == d2 else f"{d1.isoformat()}_to_{d2.isoformat()}"
    try:
        packs = _pack_lines(days, city)
    except SheetError as e:
        common.sheet_error(e, "Could not load.")
        return
    left, ret = packs[prod_v3.LEFTOVER], packs[prod_v3.RETURNS]
    # 28 Dec (user): the overall view of all three types first, then each type on its own tab
    tabs = st.tabs(["Category efficiency", "Unused Vendor Lots", "MT Leftover", "Returns", "GT Stock"])
    with tabs[0]:
        st.markdown("#### Unused Vendor Lots")
        _category(lots, saved, days, city, label)
        _pack_overall("MT Leftover", left, "Left over", False)
        _pack_overall("Returns", ret, "Came back", True)
    with tabs[1]:
        _tracker(lots, saved, days, city, label)
    with tabs[2]:
        _mt_ready(days, city)
        _returns(left, "MT Leftover", label)
    with tabs[3]:
        _returns(ret, "Returns", label)
    with tabs[4]:
        _gt_two(days, city, label)


def _amt(v, w: str) -> str:
    """One format for every GT amount: kilos with one decimal, pieces whole."""
    return f"{v:,.1f} {w}" if w == "kg" or abs(v - round(v)) > 0.05 else f"{v:,.0f} {w}"


def _gt_two(days, city: str, label: str) -> None:
    """30 Dec (user-approved preview): GT of the vendor lots count by count, in boxes; GT of the returns (and of MT Leftover) per
    fruit, in total kg, its pieces weighed with the average piece of the week's lots."""
    from html import escape
    from core import prod_v3 as v3
    lots, saved, lines, proc = pa.read(), p2.read(), v3.read_lines(), v3.latest(v3.read_process())

    def part(df, vendor):                      # an empty tab has no columns
        return df[(df["stock_type"] == v3.VENDOR) == vendor] if "stock_type" in df.columns else df
    st.markdown("#### 1 · GT from Unused Vendor Lots")
    _gt_stock(v3.gt_boxes(days, city, part(lots, True), saved, part(lines, True), proc), label)
    st.markdown("#### 2 · GT from Returns")
    data = v3.gt_returns(v3.gt_boxes(days, city, part(lots, False), saved, part(lines, False), proc), v3.piece_kg(v3.as_old()[0], city, max(days)))
    if not data:
        st.caption("No GT from returns for this date.")
        return

    def add(d):
        return " + ".join(_amt(v, w) for w, v in d.items() if v)

    def total(kg, left, about):                # what has no known weight is named, never counted as 0
        return " + ".join(x for x in (f"{'≈ ' if about else ''}{_amt(kg, 'kg')}" if kg else "", add(left)) if x)
    show, cards, units, left = [], [], {}, {}
    for g in data:
        for d, x in ((units, g["units"]), (left, g["left"])):
            for w, v in x.items():
                d[w] = d.get(w, 0) + v
        row = {"No": str(len(show) + 1), "Fruit": g["fruit"], "In kg": _amt(g["kg"], "kg") if g["kg"] else "", "In pieces": add(g["units"]),
               "1 piece (average)": f"{g['one'] * 1000:,.0f} g" if g["one"] else "", "Total GT": total(g["total"], g["left"], g["about"])}
        show.append(row)
        cards.append(f"<div class='sum-c'><div class='hd'><div>{_chip_html(g['fruit'], 'fruit')}</div><b>{row['Total GT']}</b></div><div class='gr'>"
                     + "".join(f"<div><small>{a}</small>{row[a] or '–'}</div>" for a in ("In kg", "In pieces", "1 piece (average)")) + "</div></div>")
    kg, end = sum(g["kg"] for g in data), total(sum(g["total"] for g in data), left, any(g["about"] for g in data))
    cards.insert(0, f"<div class='sum-c'><div class='hd'><b>Total</b><b>{end}</b></div></div>")
    html = _sheet_html(pd.DataFrame(show), {"Fruit": "fruit"}, left=("Fruit",), num=("In kg", "In pieces", "1 piece (average)", "Total GT"),
                       bold=("Total GT",), cards="".join(cards))
    line = "position:sticky;bottom:0;border-top:2px solid #8fae7a;font-weight:700;background:#f4f8ee"
    last = "".join(f"<td class='{c}' style='{line}'>{escape(v)}</td>" for c, v in (
        ("no", ""), ("l", "Total"), ("n", _amt(kg, "kg") if kg else "–"), ("n", add(units) or "–"), ("n", ""), ("n", end)))
    st.markdown(html.replace("</tbody>", f"<tr>{last}</tr></tbody>", 1), unsafe_allow_html=True)


def _mt_ready(days, city: str) -> None:
    """30 Dec (user): MT Leftover on its own: its GT is counted in the Returns table, the rest is MT Ready. One row per fruit + pack."""
    from html import escape
    from core import prod_v3 as v3
    by = v3.leftover_ready(days, city, v3.read_lines(), v3.latest(v3.read_process()))
    if not by:
        return
    st.markdown("#### MT Ready from MT Leftover")
    cols = [("Left over", "base"), ("Moved to GT (counted in GT Stock)", "gt"), ("Dump", "dump")]
    if any(g["open"] for g in by.values()):
        cols.append(("Not graded yet", "open"))
    cols.append(("MT Ready", "same"))
    show, cards, tot = [], [], {k: {} for _, k in cols}
    for (f, pack, w), g in sorted(by.items(), key=lambda x: (x[0][0].casefold(), v3._order(x[0][1]))):
        for _, k in cols:
            tot[k][w] = tot[k].get(w, 0) + g[k]
        row = {"No": str(len(show) + 1), "Fruit": f, "Pack": pack, **{h: _amt(g[k], w) if g[k] else "" for h, k in cols}, "MT Ready packs": f"{g['packs']:,.4g}"}
        show.append(row)
        cards.append(f"<div class='sum-c'><div class='hd'><div>{_chip_html(f, 'fruit')} <b>{escape(pack)}</b></div><b>{row['MT Ready packs']} packs</b></div><div class='gr'>"
                     + "".join(f"<div><small>{h.split(' (')[0]}</small>{row[h] or '–'}</div>" for h, _ in cols) + "</div></div>")
    ends = [" + ".join(_amt(v, w) for w, v in tot[k].items() if v) or "–" for _, k in cols]
    packs = f"{sum(g['packs'] for g in by.values()):,.0f}"
    cards.insert(0, f"<div class='sum-c'><div class='hd'><b>Total MT Ready</b><b>{packs} packs</b></div><div class='ft'>{ends[-1]}</div></div>")
    html = _sheet_html(pd.DataFrame(show), {"Fruit": "fruit"}, left=("Fruit",), num=tuple(h for h, _ in cols) + ("MT Ready packs",),
                       bold=("MT Ready", "MT Ready packs"), cards="".join(cards))
    line = "position:sticky;bottom:0;border-top:2px solid #8fae7a;font-weight:700;background:#f4f8ee"
    total = f"<td class='no' style='{line}'></td><td class='l' colspan='2' style='{line}'>Total</td>" + "".join(f"<td class='n' style='{line}'>{v}</td>" for v in ends + [packs])
    st.markdown(html.replace("</tbody>", f"<tr>{total}</tr></tbody>", 1), unsafe_allow_html=True)


def _gt_stock(rows: list[dict], label: str) -> None:
    """29 Dec (user-approved preview): how many boxes of GT stock production made, count by count (one table)."""
    from html import escape
    from core import prod_v3 as v3
    if not rows:
        st.caption("No GT stock for this date.")
        return
    loose_h, show, cards, gt, loose = "Loose left (not a full box)", [], [], {}, {}

    def qty(v, w):
        return _amt(v, w) if v else ""

    def tot(d):
        return " + ".join(qty(d[w], w) for w in sorted(d, key=lambda w: w != "kg") if d[w]) or "–"

    def box(n):
        return f"{n:,} box{'' if n == 1 else 'es'}"
    for g in rows:
        w = v3.UNIT_WORD[g["unit"]]
        gt[w], loose[w] = gt.get(w, 0) + g["gt"], loose.get(w, 0) + g["loose"]
        row = {"No": str(len(show) + 1), "Fruit": g["fruit"], "Variety": g["variety"], "Origin": g["origin"],
               "Count": g["count"] or "No count", "1 box holds": f"{g['per']:g} {w}" if g["per"] else "", "GT stock": qty(g["gt"], w),
               "GT boxes (full)": "" if g["boxes"] is None else f"{g['boxes']:,}", loose_h: qty(g["loose"], w)}
        show.append(row)
        cells = "".join(f"<div><small>{a}</small>{b or '–'}</div>" for a, b in (
            ("GT stock", row["GT stock"]), ("1 box holds", row["1 box holds"]), ("Loose left", row[loose_h])))
        foot = escape(" · ".join(x for x in (g["variety"], g["origin"]) if x)) or "Returns / MT leftover"
        cards.append(f"<div class='sum-c'><div class='hd'><div>{_chip_html(g['fruit'], 'fruit')} <b>{escape(row['Count'])}</b></div>"
                     f"<b>{'–' if g['boxes'] is None else box(g['boxes'])}</b></div><div class='gr'>{cells}</div>"
                     f"<div class='ft'>{foot}</div></div>")
    boxes = sum(g["boxes"] or 0 for g in rows)
    cards.insert(0, f"<div class='sum-c'><div class='hd'><b>Total</b><b>{box(boxes)}</b></div>"
                    f"<div class='ft'>GT stock {tot(gt)}<br>Loose left {tot(loose)}</div></div>")
    html = _sheet_html(pd.DataFrame(show), {"Fruit": "fruit", "Variety": "variety", "Origin": "origin"}, left=("Fruit",),
                       num=("1 box holds", "GT stock", "GT boxes (full)", loose_h), bold=("GT boxes (full)",), cards="".join(cards))
    line = "position:sticky;bottom:0;border-top:2px solid #8fae7a;font-weight:700;background:#f4f8ee"      # always in view
    total = "".join(f"<td class='{c}'{x} style='{line}'>{v}</td>" for c, x, v in (
        ("no", "", ""), ("l", " colspan='5'", "Total"), ("n", "", tot(gt)), ("n", "", f"{boxes:,}"), ("n", "", tot(loose))))
    st.markdown(html.replace("</tbody>", f"<tr>{total}</tr></tbody>", 1), unsafe_allow_html=True)
    st.download_button("CSV", data=pd.DataFrame(show).to_csv(index=False).encode(), file_name=f"GT_Stock_{label}.csv", mime="text/csv",
                       icon=":material/download:", key="t2_gt_csv")


def _pack_lines(days: set[str], city: str) -> dict[str, list]:
    """The day's / range's Returns and MT Ready Leftover lines of the city, by type (deleted ones left out)."""
    from core import prod_v3
    from core import auto_style as sty
    want = {sty.serial(d, day_only=True) for d in days}
    rows = [r for r in prod_v3.returns_rows(None, city) if r[0] in want and r[1] == city and r[prod_v3.R_STATUS] != "Deleted"]
    return {t: [r for r in rows if r[prod_v3.R_TYPE] == t] for t in (prod_v3.LEFTOVER, prod_v3.RETURNS)}


def _pack_overall(title: str, rows: list, qty: str, cust: bool) -> None:
    """28 Dec (user): Returns / MT Leftover on the Category efficiency tab, one row per fruit."""
    from html import escape
    from core import prod_v3
    st.markdown(f"#### {title}")
    data = prod_v3.pack_category(rows)
    if not data:
        st.caption(f"No {title} for this date.")
        return

    def pc(v):
        return "" if v is None else f"{round(v * 100)}%"
    eff, show, cards = f"Category Efficiency % (MT / {qty.lower()})", [], []
    for i, g in enumerate(data, start=1):
        show.append({"No": str(i), "Fruit": g["Fruit"], **({"Customers": g["Customers"]} if cust else {}),
                     "Packs clubbed": g["Packs clubbed"], "Packs": f"{g['Packs']:,.4g}", qty: g["Quantity"], eff: pc(g["eff"]),
                     "GT Created %": pc(g["gt"]), "Dump %": pc(g["dump"]), "Status": g["Status"]})
        cells = "".join(f"<div><small>{a}</small>{escape(b or '–')}</div>" for a, b in (
            ("Packs", f"{g['Packs']:,.4g}"), (qty, g["Quantity"]), ("Packs clubbed", g["Packs clubbed"]), ("MT", pc(g["eff"])),
            ("GT", pc(g["gt"])), ("Dump", pc(g["dump"]))))
        cards.append(f"<div class='sum-c'><div class='hd'><div>{_chip_html(g['Fruit'], 'fruit')}</div>"
                     f"{_pill(pc(g['eff']), _pct_band(pc(g['eff']))) if g['eff'] is not None else ''}</div><div class='gr'>{cells}</div>"
                     f"<div class='ft'>{escape(' · '.join(x for x in (g['Customers'], g['Status']) if x))}</div></div>")
    st.markdown(_sheet_html(pd.DataFrame(show), {"Fruit": "fruit"}, {eff: _pct_band}, left=("Fruit", "Customers", "Packs clubbed"),
                            num=("Packs", qty), wrap=("Status",), cards="".join(cards)), unsafe_allow_html=True)


def _returns(rows: list, title: str, label: str) -> None:
    """The Returns or the MT Ready Leftover lines of Inventory Taken (Pre Prod) / Production Detail, as in the city's
    "Auto Returns" tab, one tab each (28 Dec, user; vendor lots are on their own tab)."""
    from datetime import datetime, timedelta
    from core import prod_v3
    ret = title == "Returns"
    if not rows:
        st.info(f"No {title} for this date yet. They are entered on **Inventory Taken (Pre Prod)**.")
        return
    if not ret:
        st.markdown("#### Every entry")
    df = pd.DataFrame(rows, columns=[h.replace("\n", " ") for h in prod_v3.RETURNS_HEAD])

    def when(v, day=False):
        if not isinstance(v, (int, float)) or v == "":
            return v
        t = datetime(1899, 12, 30) + timedelta(days=float(v))
        return t.strftime("%d %b %Y") if day else t.strftime("%d %b, %I:%M %p")
    df["Production Date"] = df["Production Date"].map(lambda v: when(v, True))
    for c in ("Entered at", "Last updated at"):
        df[c] = df[c].map(when)
    for c in ("Sum 0 Check", "MT Efficiency %", "GT %", "Dump %"):
        df[c] = df[c].map(lambda v: f"{round(v * 100)}%" if isinstance(v, (int, float)) else v)
    c = st.columns(4)
    c[0].metric("Lines", len(df))
    for x, w in zip(c[1:], ("Submitted", "In process", "Not started")):
        x.metric(w, int((df["Status"] == w).sum()))
    show = df.drop(columns=["City", "Entered at", "Entered by", "Last updated at", "Last updated by",       # 28 Dec (user): who
                            "Production prod Classification",                                             # the tab says it
                            # 29 Dec: the sheet's six new columns are in the CSV; this list stays as it was
                            "Kg / Pcs per Box or Lot", "Qty (Vendor Lots)", "MT Ready (Cux Lots)",
                            "Converted into (pack x qty)", "GT %", "Dump %"]
                   + ([] if ret else ["Converted to other packs", "Customer Name", "Customer Delivery Point"]))
    show = show.rename(columns={"Came back / left over": "Came back" if ret else "Left over"})
    if ret:                                     # whose return it is, next to the fruit
        for i, x in enumerate(("Customer Name", "Customer Delivery Point")):
            show.insert(3 + i, x, show.pop(x))
    show = show.map(lambda v: f"{v:g}" if isinstance(v, float) else v)
    show.insert(0, "#", [str(i) for i in range(1, len(show) + 1)])
    st.markdown(_sheet_html(show, {"Production Facility": "",
                                   "Parent SKU Name": "fruit", "Unit": "unit", "Status": "status"},
                            {"MT Efficiency %": _pct_band, "Sum 0 Check": _pct_sum},
                            left=("Prod -Exec name", "Customer Name", "Customer Delivery Point"),
                            wrap=("Operations team Comments",), freeze={"#": 34, "Production Date": 96}),
                unsafe_allow_html=True)
    st.download_button("CSV", data=lambda: df.to_csv(index=False).encode(), file_name=f"{title.replace(' ', '_')}_{label}.csv",
                       mime="text/csv", on_click="ignore", key=f"t2_ret_csv_{int(ret)}")
    if ret:
        _by_customer(rows)


def _by_customer(rows: list) -> None:
    """28 Dec (user): under the Returns list, one table per customer: what came back and how much of it was graded."""
    from html import escape
    from core import prod_v3

    def n(v):
        return f"{v:,.4g}" if v else "0"

    def pc(v):
        return "" if v is None else f"{round(v * 100)}%"

    def band(v):                                  # all of it graded = green, part = amber, nothing yet = red
        x = pr._f(str(v).replace("%", ""))
        return BAND["green"] if x >= 97 else BAND["amber"] if x > 0 else BAND["red"]
    st.markdown("#### Customer level")
    st.caption("What each customer sent back and how much of it was graded. Graded = MT + GT + Dump.")
    for c in prod_v3.customer_returns(rows):
        def total(f):
            return " + ".join(f"{n(t[f])} {u}" for u, t in c["tot"].items())
        show, cards = [], []
        for i, g in enumerate(c["items"], start=1):
            mt = pc(g["mt"] / g["graded"]) if g["graded"] else ""
            show.append({"No": str(i), "Delivery point": g["point"], "Fruit": g["fruit"], "Pack": g["pack"], "Packs": n(g["packs"]),
                         "Came back": f"{n(g['back'])} {g['unit']}", "Graded": f"{n(g['graded'])} {g['unit']}", "Graded %": pc(g["pct"]),
                         "MT": n(g["mt"]), "GT": n(g["gt"]), "Dump": n(g["dump"]), "MT % (of graded)": mt, "Status": g["status"]})
            cells = "".join(f"<div><small>{a}</small>{escape(b or '–')}</div>" for a, b in (
                ("Came back", f"{n(g['back'])} {g['unit']}"), ("Graded", f"{n(g['graded'])} {g['unit']}"), ("MT % of graded", mt),
                ("MT", n(g["mt"])), ("GT", n(g["gt"])), ("Dump", n(g["dump"]))))
            cards.append(f"<div class='sum-c'><div class='hd'><div>{_chip_html(g['fruit'], 'fruit')}<b>{escape(g['pack'])}</b></div>"
                         f"{_pill(pc(g['pct']) + ' graded', band(pc(g['pct'])))}</div><div class='gr'>{cells}</div>"
                         f"<div class='ft'>{escape(' · '.join(x for x in (g['point'], n(g['packs']) + ' packs', g['status']) if x))}</div></div>")
        st.markdown(f"<div class='sum-cust'><b>{escape(c['customer'])}</b><span>Came back <b>{total('back')}</b></span>"
                    f"<span>Graded <b>{total('graded')}</b></span><span>MT <b>{total('mt')}</b></span><span>GT <b>{total('gt')}</b></span>"
                    f"<span>Dump <b>{total('dump')}</b></span></div>", unsafe_allow_html=True)
        st.markdown(_sheet_html(pd.DataFrame(show), {"Fruit": "fruit", "Status": "status"}, {"Graded %": band, "MT % (of graded)": _pct_band},
                                left=("Delivery point", "Fruit"), num=("Packs", "Came back", "Graded", "MT", "GT", "Dump"),
                                cards="".join(cards)), unsafe_allow_html=True)


def _category(lots, saved, days: set[str], city: str, label: str) -> None:
    rows, tot = p2.category_rows(lots, saved, days, city)
    if not rows:
        st.info("Nothing was given to executives for this date yet. Start on **Inventory Taken (Pre Prod)**.")
        return

    def pc(v):
        return "–" if v is None else f"{round(v * 100)}%"
    c = st.columns(5)
    c[0].metric("Kg used (J)", f"{tot['j']:,.0f}")
    c[1].metric("Category efficiency (K / J)", pc(tot["efficiency"]))
    c[2].metric("GT created (L / J)", pc(tot["gt"]))
    c[3].metric("Dump (M / J)", pc(tot["dump"]))
    c[4].metric("Lotting loss (+ loss / − gain)", f"{tot['lot']:+,.1f} kg" if tot["j"] else "–",
                None if tot["lotting"] is None else f"{tot['lotting'] * 100:+.1f}% of kg used", delta_color="off")
    if tot["saved"] or tot["none"]:
        st.caption(" · ".join(x for x in (
            f"**{tot['saved']}** item(s) are saved but not submitted yet; they are counted in these percentages"
            if tot["saved"] else "",
            f"**{tot['none']}** item(s) are not started; they are not counted" if tot["none"] else "") if x) + ".")
    pcts = ["Category Efficiency % (K / J)", "GT Created % (L / J)", "Dump % (M / J)"]
    signed = {p2.LOT_KG: ("{:+,.2f}", 2), p2.LOT_PCT: ("{:+.1%}", 3)}
    df = pd.DataFrame(rows, columns=p2.CAT_HEAD).astype(object)   # object: an empty % stays None, not NaN
    df = df.where(df.notna(), None)
    show = df.copy()
    for col in ("Boxes", "Kg taken", "Kg used (J)", "MT kg (K)", "GT kg (L)", "Dump kg (M)"):
        show[col] = [f"{float(v):,.1f}".rstrip("0").rstrip(".") if v else "" for v in df[col]]
    for col in pcts:
        show[col] = ["" if v is None else f"{round(float(v) * 100)}%" for v in df[col]]
    for col, (fmt, nd) in signed.items():      # round first, so a tiny gain is "0.00", never "-0.00"
        show[col] = ["" if v is None else (fmt.format(round(float(v), nd)) if round(float(v), nd) else "0")
                     for v in df[col]]
    show.insert(0, "No", [str(i) for i in range(1, len(show) + 1)])

    # 28 Dec (user): only the MT / GT / Dump shares on the page; the kg behind them stay in the CSV
    seen = show.drop(columns=["Kg used (J)", "MT kg (K)", "GT kg (L)", "Dump kg (M)"])
    st.markdown(_sheet_html(seen, {"Fruit": "fruit", "Country": "origin", "Variety": "variety", "Brand": "brand"},
                            {pcts[0]: _pct_band}, left=("Fruit", "Variety", "Country", "Brand", "Counts clubbed"),
                            num=("Boxes", "Kg taken", p2.LOT_KG), wrap=("Status",),
                            cards=_cat_cards(show)), unsafe_allow_html=True)
    st.caption("One row per fruit + variety + country + brand; every count, table and day in the range is added "
               "together. Green 90% and above · amber 80–90% · yellow 70–80% · red below 70%.")
    st.download_button("CSV", data=show.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"Category_Efficiency_{label}.csv", mime="text/csv",
                       icon=":material/download:", key="t2_cat_csv")


def _tracker(lots, saved, days: set[str], city: str, label: str) -> None:
    df = pd.DataFrame(p2.track_rows(lots, saved), columns=p2.TRACK_HEAD)
    if not df.empty:
        df = df[(df["City"] == city) & df["Production Date"].isin(days)]
    if df.empty:
        st.info("Nothing on the tables for this date yet. Start on **Inventory Taken (Pre Prod)**.")
        return
    tot = df                     # 1 Dec: one row per item
    used = tot["Actual NW used for Production Kgs (J = H - I)"].map(pr._f).sum()
    mt = tot["MT Ready in Kgs (K)"].map(pr._f).sum()
    c = st.columns(5)
    c[0].metric("Items on tables", len(tot))
    c[1].metric("Submitted", int((tot["Status"] == "Submitted").sum()))
    c[2].metric("In process", int((tot["Status"] == "In process").sum()))
    c[3].metric("Not started", int((tot["Status"] == "Not started").sum()))
    c[4].metric("Efficiency", f"{round(mt / used * 100)}%" if used else "–")

    shown = df.drop(columns=["City"]).map(lambda v: f"{v:g}" if isinstance(v, float) else v)      # the city is in the filter
    shown["Production Date"] = pd.to_datetime(shown["Production Date"]).dt.strftime("%d %b %Y")
    shown.insert(0, "#", [str(i) for i in range(1, len(shown) + 1)])
    st.markdown(_sheet_html(shown, {"Parent SKU Name": "fruit", "Origin": "origin", "Variety": "variety",
                                       "Brand": "brand", "Production prod Classification": "type",
                                       "Status": "status"},
                            {"Category Efficiency% (K / J)": _pct_band, "Sum check (K+L+M) / J": _pct_sum},
                            left=("Executive", "Cux Lot"), wrap=("Operations team Comments",),
                            freeze={"#": 34, "Production Date": 96, "Table #": 70, "Executive": 112, "Parent SKU Name": 104}),
                unsafe_allow_html=True)
    st.caption("One row per item on a table; **Cux Lot** lists each customer lot with its MT. Also in the "
               "**Production_Tracking_2** tab of the Google Sheet (rewritten after every save).")
    b = st.columns([1, 1, 4])
    b[0].download_button("CSV", data=df.to_csv(index=False).encode("utf-8-sig"),
                         file_name=f"Production_Tracking_2_{label}.csv", mime="text/csv",
                         icon=":material/download:", width="stretch", key="t2_csv")
    if b[1].button("Update sheet tab", icon=":material/sync:", width="stretch", key="t2_pub"):
        n = p2.publish(get_backend())
        st.success(f"{n} row(s) written.") if n >= 0 else st.error("Could not write the tab.")
