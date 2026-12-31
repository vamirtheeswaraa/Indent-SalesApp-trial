"""Dashboard (12 Dec, user-approved preview): the first page of the Indents menu; Home is out of the menu.

Read only, apart from the Create indent button (Sales / Owner / Creator only; 15 Dec). Filters in one row (15 Dec
6:30 PM, user-approved preview): day buttons T-3 / T-2 / T-1 / Today / Tomorrow (each sets From = To = that day),
the From - to dates for a range, City (PTP Bangalore first when the user has it) and Create indent. Opens on Today. Then
Total Indents + Total POs with the city split (Indents, Cux delivery points), the Uploaded POs and
Awaiting For PO tiles, and one box per customer (open on load) with a row per city: Indents, Boxes,
Categories. Its own colours (the preview's green / dark tiles), whatever the app's theme.
"""
from __future__ import annotations

from datetime import date, timedelta
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from core import config, dashboard, indents
from core.auth import User
from core.sheets import SheetError
from pages_src import common

ALL = "All cities"
TODAY = "Today"
# 15 Dec (user): day buttons replace "Last 7 days"; offset from today
DAYS = {"T-3": -3, "T-2": -2, "T-1": -1, TODAY: 0, "Tomorrow": 1}
DEFAULT_CITY = "PTP Bangalore"

# 14 Dec (user-approved preview): the customer cards are one component, so the cursor on a customer's name
# shows its indents (boxes + categories each) and a click opens that indent big, on the Dashboard itself
_cards = components.declare_component("dash_cards", path=str(Path(__file__).parent / "dashcards"))


@st.cache_resource(ttl=600, show_spinner=False)
def _map_store() -> dict | None:
    """The mapping the boxes are worked out from + every SKU already looked up, kept 10 minutes for everyone
    (14 Dec: looking each SKU up on every run made Last 7 days take ~20 s)."""
    try:
        from core import masters, mapping_sheet, preprod
        try:
            from pages_src.preprod_actual import _opts
        except ImportError:
            from pages_src.production import _opts
        data = {preprod.BATCHING_MASTER: preprod._read(preprod.BATCHING_MASTER)}
        data["_mapping"] = mapping_sheet.load()
        return {"m": masters.load_masters(), "data": data, "opts": _opts, "seen": {}}
    except Exception:       # the numbers still show; lines then count as "no spec"
        return None


def _opts_for():
    """line -> that SKU's counts / box kg, as the estimate tabs read them (None = mapping not readable)."""
    store = _map_store()
    if store is None:
        _map_store.clear()      # try again on the next run
        return None
    seen = store["seen"]

    def one(r):
        key = tuple(str(r.get(k, "")) for k in ("city", "customer", "customer_sku_name", "parent_sku", "variety", "remarks"))
        if key not in seen:
            try:
                seen[key] = store["opts"](store["m"], store["data"], r)
            except Exception:
                seen[key] = {}
        return seen[key]
    return one


def render(user: User) -> None:
    _page(user)


def day_of(label: str | None, today: date) -> date | None:
    """The date a day button stands for (T-3 ... Tomorrow)."""
    return today + timedelta(days=DAYS[label]) if label in DAYS else None


def label_of(a: date | None, b: date | None, today: date) -> str | None:
    """The day button that matches From = To, else None (a range or a day outside the buttons)."""
    if a is None or a != b:
        return None
    return next((k for k, v in DAYS.items() if today + timedelta(days=v) == a), None)


def _on_range() -> None:
    today = config.now_ist().date()
    d = day_of(st.session_state.get("dash_rng"), today)
    if d is not None:
        st.session_state["dash_from"] = st.session_state["dash_to"] = d


def _on_dates() -> None:
    today = config.now_ist().date()
    st.session_state["dash_rng"] = label_of(st.session_state.get("dash_from"), st.session_state.get("dash_to"), today)


def default_city(cities: list[str]) -> str | None:
    """PTP Bangalore when the user sees it (15 Dec, user), else the first city."""
    return DEFAULT_CITY if DEFAULT_CITY in cities else (cities[0] if cities else None)


def _span(a: date, b: date) -> str:
    return f"{a:%a %d %b}" if a == b else f"{a:%d %b} – {b:%d %b}"


@st.fragment
def _page(user: User) -> None:
    common.show_flash()
    try:
        df = indents.read_lines()
        po = indents.read_po_freeze()
    except SheetError as e:
        common.sheet_error(e, "Data could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    today = config.now_ist().date()
    cities = sorted(set(summ["city"].astype(str)), key=dashboard.rank) if not summ.empty else []
    if "dash_from" not in st.session_state:   # 15 Dec (user): opens on Today
        st.session_state["dash_from"] = st.session_state["dash_to"] = today
        st.session_state["dash_rng"] = TODAY
    elif st.session_state.get("dash_day") != today:     # a page kept open past midnight: buttons follow the clock
        st.session_state["dash_rng"] = label_of(st.session_state.get("dash_from"), st.session_state.get("dash_to"), today)
    st.session_state["dash_day"] = today
    # cities = every city of the user's indents (all dates), so Bangalore stays the default on a day with none
    if "dash_city" not in st.session_state and len(cities) > 1:
        st.session_state["dash_city"] = default_city(cities) or ALL

    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f"<div class='db-ttl'>Dashboard<span>{escape(indents.scope_text(user))}</span></div>",
                unsafe_allow_html=True)
    with st.container(key="dash_bar"):
        # 15 Dec (user): one row on a laptop at 100 % zoom (fixed widths; the phone wraps)
        c = st.columns([2.75, 1.2, 1.2, 1.5, 1.3], vertical_alignment="bottom", gap="small")
        c[0].segmented_control("Delivery dates", list(DAYS), key="dash_rng", on_change=_on_range,
                               format_func=lambda k: f"{k}  \n:small[{day_of(k, today):%d %b}]")
        c[1].date_input("From", key="dash_from", format="DD-MM-YYYY", on_change=_on_dates)
        c[2].date_input("To", key="dash_to", format="DD-MM-YYYY", on_change=_on_dates)
        city = c[3].selectbox("City", [ALL] + cities, key="dash_city") if len(cities) > 1 else None
        # 15 Dec (user): only Sales / Owner / Creator get Create indent; the Dashboard itself is read only
        role = str(getattr(user, "role", "") or "").lower()
        if role in ("sales", "owner", "owner_full") and "indent" in common.PAGES and c[4].button(
                "Create indent", icon=":material/add_circle:", type="primary", width="stretch", key="dash_new"):
            st.switch_page(common.PAGES["indent"])
    a = st.session_state.get("dash_from") or today
    b = st.session_state.get("dash_to") or a
    if a > b:
        a, b = b, a
    rows = dashboard.in_range(summ, a.isoformat(), b.isoformat(), None if city in (None, ALL) else city)
    with st.spinner("Working out the boxes…"):
        data = dashboard.build(rows, indents.current_rows(df) if not df.empty else df, po,
                               _opts_for() if rows is not None and not rows.empty else None)
    st.markdown(f"<div class='db-cap'>Delivery {_span(a, b)}"
                + (f" · {escape(city)}" if city and city != ALL else "") + "</div>", unsafe_allow_html=True)
    st.markdown(_body(data, a, b), unsafe_allow_html=True)
    if data["blocks"]:
        short = {c["city"]: c["short"] for c in data["cities"]}
        for blk in data["blocks"]:
            for i in blk["list"]:
                i["short"] = short.get(i["city"], "")
        _cards(blocks=data["blocks"], key="dash_cards", default=None,
               cap=("Today, " if a == b == today else "") + _span(a, b)
               + (f" · {city}" if city and city != ALL else ""))


def _tile(label: str, value, sub: str, tone: str) -> str:
    return (f"<div class='db-tile {tone}'><div class='l'>{escape(label)}</div><div class='v'>{value}</div>"
            f"<div class='s'>{escape(sub)}</div></div>")


def _body(data: dict, a: date, b: date) -> str:
    head = "".join(f"<th title='{escape(c['city'])}'>{escape(c['short'])}</th>" for c in data["cities"])
    ind = "".join(f"<td>{c['indents']}</td>" for c in data["cities"])
    pts = "".join(f"<td>{c['points']}</td>" for c in data["cities"])
    split = (f"<table class='db-split'><thead><tr><th></th>{head}<th class='tc'>Total</th></tr></thead><tbody>"
             f"<tr><td>Indents</td>{ind}<td class='tc'>{data['indents']}</td></tr>"
             f"<tr><td>Cux delivery points</td>{pts}<td class='tc'>{data.get('points', 0)}</td></tr>"
             "</tbody></table>") if data["cities"] else ""
    w = data["waiting"]
    tiles = ("<div class='db-tiles'><div class='db-tile big'><div class='row1'>"
             f"<span class='l'>Total Indents</span><span class='v'>{data['indents']}</span><span class='gap'></span>"
             f"<span class='l'>Total POs</span><span class='v po'>{data['pos']}</span></div>"
             f"<div class='db-scroll'>{split}</div></div><div class='db-side'>"
             + _tile("Uploaded POs", data["pos"], "PO files / freezes", "good")
             + _tile("Awaiting For PO", w, "indents, no PO yet", "warn" if w else "")
             + "</div></div>")
    if not data["blocks"]:
        return tiles + f"<div class='db-empty'>No indents for {_span(a, b)}.</div>"
    return tiles


# the preview's own colours, scoped to this page (st-key-dash_bar + db-* classes)
CSS = """<style>
.db-ttl{font-size:1.5rem;font-weight:700;line-height:1.1;color:#1f2a24;margin:.2rem 0 .5rem}
.db-ttl span{display:block;font-size:.8rem;font-weight:400;color:#5b6b62;margin-top:3px}
.st-key-dash_bar label p{color:#5b6b62 !important;font-size:.8rem !important}
.st-key-dash_bar [role="radiogroup"]{flex-wrap:nowrap !important;display:inline-flex !important;gap:0 !important;overflow:visible !important;background:none !important;border:0 !important;padding:0 !important;box-shadow:none !important}
.st-key-dash_bar button[data-variant="segmented_control"]{white-space:nowrap !important;border:1px solid #d6e2dc !important;margin:0 !important;box-shadow:none !important;background:#fff !important;color:#1f2a24 !important;
  border-color:#d6e2dc !important;border-radius:0 !important;min-height:40px}
.st-key-dash_bar button[data-variant="segmented_control"]{padding:0 .85rem !important;line-height:1.05 !important;min-height:42px}
.st-key-dash_bar button[data-variant="segmented_control"] p{margin:0 !important;line-height:1.05 !important;white-space:nowrap}
.st-key-dash_bar button[data-variant="segmented_control"] small{display:block;font-size:.72rem;color:#5b6b62;font-weight:400}
.st-key-dash_bar button[data-variant="segmented_control"][aria-checked="true"] small{color:#1c6b49}
.st-key-dash_bar [data-testid="stHorizontalBlock"]{flex-wrap:nowrap}
@media (max-width:900px){.st-key-dash_bar [data-testid="stHorizontalBlock"]{flex-wrap:wrap}}
.st-key-dash_bar [data-baseweb="input"],.st-key-dash_bar [data-baseweb="select"]>div,.st-key-dash_bar [data-testid="stBaseButton-primary"]{min-height:42px}
.st-key-dash_bar button[data-variant="segmented_control"]:first-child{border-radius:9px 0 0 9px !important}
.st-key-dash_bar button[data-variant="segmented_control"]:last-child{border-radius:0 9px 9px 0 !important}
.st-key-dash_bar button[data-variant="segmented_control"][aria-checked="true"]{background:#e3f4e8 !important;
  color:#1c6b49 !important;font-weight:700}
.st-key-dash_bar button[data-variant="segmented_control"]:hover{background:#eef5f1 !important;color:#1c6b49 !important}
.st-key-dash_bar [data-baseweb="input"],.st-key-dash_bar [data-baseweb="select"]>div{background:#f3f7f5 !important;
  border-color:#d6e2dc !important;border-radius:9px !important}
.st-key-dash_bar [data-testid="stBaseButton-primary"]{background:#1c6b49 !important;border:0 !important;
  border-radius:9px !important;color:#fff !important;min-height:40px}
.st-key-dash_bar [data-testid="stBaseButton-primary"]:hover{background:#17593d !important}
.st-key-dash_bar [data-testid="stBaseButton-primary"] *{color:#fff !important}
.db-cap{font-size:.85rem;color:#5b6b62;margin:.3rem 0 .6rem}
.db-tiles{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1fr);gap:10px;margin-bottom:18px}
.db-tiles>*,.db-dash>*{min-width:0}
.db-tiles{align-items:stretch}.db-side{display:grid;gap:10px;grid-template-rows:1fr 1fr}
.db-side .db-tile{padding:.8rem 1rem;display:flex;flex-direction:column;justify-content:center}
.db-side .db-tile .v{font-size:2.1rem;line-height:1.15}
.db-tile{background:#1f2328;color:#f1f4f7;border-radius:14px;padding:.6rem .9rem}
.db-tile .l{font-size:.8rem;color:#c9d1d9;font-weight:600}
.db-tile .v{font-size:1.3rem;font-weight:700;line-height:1.2;font-variant-numeric:tabular-nums;color:#f1f4f7}
.db-tile .s{font-size:.78rem;color:#9da7b1}
.db-tile.good .v{color:#3fb950}.db-tile.warn .v{color:#e3b341}
.db-tile.big{padding:.8rem 1rem}
.db-tile.big .v{font-size:2.1rem;color:#6cb6ff}.db-tile.big .v.po{color:#3fb950}
.db-tile .row1{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 12px;padding-bottom:.5rem;border-bottom:1px solid #3a4048}
.db-tile .row1 .l{font-size:.95rem}.db-tile .row1 .gap{width:28px}
.db-scroll{overflow-x:auto}
.db-split{width:100%;border-collapse:collapse;margin-top:.3rem}
.db-split th,.db-split td{text-align:center;padding:8px 10px;border:0}
.db-split th{color:#6cb6ff;font-size:.9rem;font-weight:700;border-bottom:1px solid #3a4048;background:none}
.db-split td{color:#f1f4f7;font-size:1.05rem;font-weight:600;border-bottom:1px solid #2c3238;
  font-variant-numeric:tabular-nums}
.db-split tr:last-child td{border-bottom:0}
.db-split td:first-child{text-align:left;color:#c9d1d9;font-size:.85rem;white-space:nowrap}
.db-split .tc{color:#6cb6ff;border-left:1px solid #3a4048}
.db-dash{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px}
.db-card{border:1px solid #d6e2dc;border-radius:14px;padding:.75rem .9rem .5rem;background:#fff;
  box-shadow:0 1px 2px rgba(16,40,28,.06)}
.db-card .hd{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:.4rem}
.db-card .hd b{font-size:1.04rem;color:#1f2a24}
.db-card .chips{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
.db-card .chip{font-size:.74rem;font-weight:600;padding:2px 8px;border-radius:999px;background:#eef3f0;
  color:#3b4a42;white-space:nowrap}
.db-card .chip.w{background:#fff4d6;color:#8a6100}.db-card .chip.ok{background:#e3f4e8;color:#1c6b49}
.db-card table{width:100%;border-collapse:collapse;font-size:.88rem;margin:0}
.db-card th{text-align:right;font-weight:600;color:#5b6b62;font-size:.76rem;border:0;
  border-bottom:1px solid #e4ece8;padding:4px 6px;background:none}
.db-card td{text-align:right;padding:5px 6px;border:0;border-bottom:1px solid #f0f4f2;color:#1f2a24;
  font-variant-numeric:tabular-nums}
.db-card th:first-child,.db-card td:first-child{text-align:left}
.db-card tr:last-child td{border-bottom:0}
.db-card tr.t td{font-weight:700;border-top:1px solid #d6e2dc}
.db-empty{padding:14px;border-radius:10px;background:#eef5fb;color:#1d4f7a}
@media (max-width:640px){.db-tiles{grid-template-columns:1fr}.db-side{grid-template-columns:1fr 1fr;grid-template-rows:auto}
  .db-side .db-tile .v{font-size:1.7rem}
  .db-dash{grid-template-columns:1fr}.db-tile.big .v{font-size:1.7rem}.db-tile .row1 .gap{width:10px}
  .db-tile.big{padding:.7rem .6rem}.db-split th,.db-split td{padding:6px 2px}.db-split th{font-size:.74rem}.db-split td{font-size:.86rem}.db-split td:first-child{white-space:normal;font-size:.74rem;width:64px;line-height:1.2}.db-card{padding:.65rem .7rem .4rem}
  .db-card .hd{flex-wrap:wrap}.db-card table{font-size:.84rem}}
</style>"""
