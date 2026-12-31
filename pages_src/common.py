"""Shared UI helpers: styling, flash messages, signed-in user, sidebar."""
from __future__ import annotations

import streamlit as st

from core import auth, config, indents, masters
from core.sheets import SheetError, get_backend
from core.schema import role_name

ACCENT = "#1c6b49"

# Filled in by app.py so pages can call st.switch_page(PAGES["indent"]).
PAGES: dict[str, object] = {}

_CSS = f"""
<style>
  /* 15 Dec (user): every page is sized for a laptop at 100 % zoom (1366-1440 px wide), not 67 %:
     one smaller base text (Streamlit's sizes are in rem, so the whole page follows) and a fixed sidebar */
  html {{ font-size: 14px; }}
  section[data-testid="stSidebar"] {{ width: 220px !important; min-width: 220px !important; }}
  section[data-testid="stSidebar"] > div:first-child {{ width: 220px !important; }}
  /* Tabular numbers everywhere numbers line up */
  [data-testid="stMetricValue"], [data-testid="stDataFrame"], [data-testid="stTable"],
  .num {{ font-variant-numeric: tabular-nums; }}
  .block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 3.6rem; padding-bottom: 3rem; }}
  .mt-strip {{ display:flex; flex-wrap:wrap; gap:.4rem 1.4rem; padding:.55rem .8rem;
      border:1px solid rgba(28,107,73,.25); border-radius:.5rem; background:rgba(28,107,73,.05);
      font-size:.92rem; }}
  .mt-strip b {{ color:{ACCENT}; font-weight:600; margin-right:.25rem; }}
  .mt-badge {{ display:inline-block; padding:.05rem .5rem; border-radius:1rem; font-size:.78rem;
      font-weight:600; border:1px solid currentColor; }}
  .mt-badge.sub {{ color:{ACCENT}; }}
  .mt-badge.frz {{ color:#8a5a00; }}
  .mt-badge.cnl {{ color:#b42318; }}
  .mt-muted {{ color: rgba(49,51,63,.6); font-size:.85rem; }}
  .mt-num {{ color: rgba(49,51,63,.45); font-size:.72rem; margin-right:.45rem; font-variant-numeric: tabular-nums; }}

  /* ---- Pill buttons (customers, stores, cities): dark "hovering" boxes ----
     Streamlit marks them data-variant="pills"; the chosen one has aria-checked="true". */
  button[data-variant="pills"] {{
      border-radius: 999px !important; padding: .42rem 1.05rem !important; min-height: 2.3rem;
      font-weight: 600 !important; letter-spacing: .1px;
      background: #1f2328 !important; color: #f1f4f7 !important; border: 1px solid #343a42 !important;
      box-shadow: 0 2px 6px rgba(15,23,42,.18); transition: transform .12s ease, box-shadow .12s ease;
  }}
  button[data-variant="pills"]:hover:not([aria-disabled="true"]):not(:disabled) {{
      transform: translateY(-2px); box-shadow: 0 8px 18px rgba(15,23,42,.28); border-color: #2f81f7 !important; }}
  button[data-variant="pills"][aria-checked="true"] {{
      background: #0d2c4f !important; color: #6cb6ff !important; border: 1px solid #2f81f7 !important;
      box-shadow: 0 0 0 2px rgba(47,129,247,.25), 0 4px 12px rgba(15,23,42,.25); }}
  button[data-variant="pills"] p, button[data-variant="pills"] span {{ color: inherit !important; }}
  button[data-variant="pills"]:disabled, button[data-variant="pills"][aria-disabled="true"] {{ opacity: .45; }}
  [role="radiogroup"]:has(> button[data-variant="pills"]) {{ gap: .55rem !important; flex-wrap: wrap; }}

  /* ---- Segmented control (delivery day): dark bar, lighter chosen segment ---- */
  [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{
      background: #1f2328; border-radius: 12px; padding: 4px; display: inline-flex; gap: 2px;
      box-shadow: 0 2px 8px rgba(15,23,42,.2); width: fit-content; }}
  button[data-variant="segmented_control"] {{
      border: none !important; border-radius: 9px !important; padding: .45rem 1.1rem !important;
      font-weight: 600 !important; background: transparent !important; color: #d0d7de !important; }}
  button[data-variant="segmented_control"]:hover {{ background: #2d333b !important; color: #fff !important; }}
  button[data-variant="segmented_control"][aria-checked="true"] {{ background: #5b636e !important; color: #fff !important; }}
  button[data-variant="segmented_control"] p, button[data-variant="segmented_control"] span {{ color: inherit !important; }}

  .mt-lbl {{ font-size:.875rem; margin-bottom:.1rem; }}
  .mt-id {{ font-size:.82rem; white-space:nowrap; font-variant-numeric: tabular-nums; }}
  /* Upload PO button on Home: blue, next to the green Create indent */
  .st-key-home_po_btn button {{ background:#0d2c4f !important; border-color:#2f81f7 !important; color:#fff !important; }}
  .st-key-home_po_btn button:hover {{ background:#164a80 !important; }}

  /* delivery card */
  .st-key-mt_delivery_card {{ background: linear-gradient(180deg, rgba(28,107,73,.04), rgba(28,107,73,0));
      border-radius: 14px; }}

  /* ---- Home dashboard tiles ---- */
  .mt-tiles {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(118px, 1fr)); gap:10px; margin:.4rem 0 1rem; }}
  .mt-tile {{ background:#1f2328; color:#f1f4f7; border-radius:14px; padding:.8rem 1rem;
      box-shadow:0 2px 8px rgba(15,23,42,.18); }}
  .mt-tile .lbl {{ font-size:.8rem; color:#c9d1d9; font-weight:600; }}
  .mt-tile .val {{ font-size:1.55rem; font-weight:700; font-variant-numeric: tabular-nums; line-height:1.2; }}
  .mt-tile .sub {{ font-size:.78rem; color:#9da7b1; }}
  .mt-tile.good .val {{ color:#3fb950; }} .mt-tile.warn .val {{ color:#e3b341; }}
  .mt-tile.bad .val {{ color:#f85149; }} .mt-tile.info .val {{ color:#6cb6ff; }}
  .mt-cust {{ border:1px solid #e3e8e5; border-radius:14px; padding:.7rem .9rem; margin-bottom:.8rem;
      background:#fff; box-shadow:0 1px 4px rgba(15,23,42,.06); }}
  .mt-cust h4 {{ margin:0 0 .35rem 0; font-size:1rem; }}
  .mt-chip {{ display:inline-block; border-radius:999px; padding:.2rem .65rem; margin:.15rem .25rem .15rem 0;
      font-size:.8rem; font-weight:600; border:1px solid transparent; }}
  .mt-chip.none {{ background:#f2f4f7; color:#57606a; border-color:#d0d7de; }}
  .mt-chip.open {{ background:#fff8c5; color:#7d4e00; border-color:#e3b341; }}
  .mt-chip.done {{ background:#dafbe1; color:#116329; border-color:#4ac26b; }}
  .mt-chip.cnl  {{ background:#ffebe9; color:#a40e26; border-color:#ff8182; text-decoration: line-through; }}
  .mt-bar {{ height:8px; border-radius:6px; background:#e9edf0; overflow:hidden; display:flex; }}
  .mt-bar span {{ display:block; height:100%; }}
  /* ---- Home: one compact row per customer ---- */
  .mt-crow {{ display:flex; align-items:center; gap:.8rem; flex-wrap:wrap; padding:.5rem .8rem;
             border:1px solid #e3e8e5; border-left:5px solid #e3b341; border-radius:10px; margin:.35rem 0;
             background:#fff; }}
  .mt-crow.done {{ border-left-color:#2da44e; }}
  .mt-crow .who {{ min-width:190px; }}
  .mt-crow .cnt {{ font-size:.85rem; color:#57606a; min-width:120px; }}
  .mt-crow .cnt .g {{ color:#1a7f37; font-weight:600; }} .mt-crow .cnt .y {{ color:#9a6700; font-weight:600; }}
  .mt-crow .chips {{ flex:1; }}
  .mt-legend {{ margin:.2rem 0 .1rem; }}

  /* ---- Home: one line per customer ---- */
  .mt-line {{ display:flex; align-items:center; gap:.6rem; padding:.45rem .7rem; margin:0 0 .35rem;
             border:1px solid #e3e8e5; border-left:5px solid #e3b341; border-radius:10px; background:#fff;
             white-space:nowrap; min-height:38px; }}
  .mt-line.done {{ border-left-color:#2da44e; }}
  .mt-line .nm {{ flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; }}
  .mt-line .ct {{ color:#6e7781; font-size:.85rem; }}
  .mt-line .cnt {{ color:#57606a; font-size:.82rem; font-variant-numeric:tabular-nums; }}
  .mt-line .st {{ border-radius:999px; padding:.15rem .6rem; font-size:.8rem; font-weight:600; }}
  .mt-line .st.done {{ background:#dafbe1; color:#116329; border:1px solid #4ac26b; }}
  .mt-line .st.open {{ background:#fff8c5; color:#7d4e00; border:1px solid #d4a72c; }}
  .mt-tiles.k3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); margin-bottom:.5rem; }}
  .mt-h {{ font-size:1.4rem; font-weight:700; line-height:1.15; white-space:nowrap; }}
  .mt-h span {{ display:block; font-size:.78rem; font-weight:400; color:#6e7781; margin-top:2px; }}
  .st-key-mtbar_home {{ margin-bottom:.35rem; }}
  .st-key-mtbar_home [data-testid="stButtonGroup"] {{ margin:0; }}
  .st-key-mtbar_home [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{ overflow:visible; }}
  .st-key-mtbar_home button[data-variant="segmented_control"] {{ white-space:nowrap; padding:.42rem .8rem !important; }}
  .st-key-mtbar_home .stButton button {{ min-height:2.6rem; }}
  .mt-bar {{ margin:.1rem 0 .7rem !important; }}

  /* ---- cards (Home "Indents to act on", Upload PO, items on phone) ---- */
  [class*="st-key-mtcard"] {{ border-radius:14px !important; }}
  .mt-card-head {{ font-size:1rem; line-height:1.4; margin-bottom:.15rem; }}
  .mt-card-head .mt-badge, .mt-card-head span[class*="badge"] {{ margin-left:.3rem; }}
  [class*="st-key-mtcard"] [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:.5rem; }}
  [class*="st-key-mtcard"] [data-testid="stColumn"] {{ min-width:0 !important; flex:1 1 0 !important; width:auto !important; }}
  [class*="st-key-mtmob"] {{ display:none !important; }}

  /* ---- phones ---- */
  @media (max-width: 640px) {{
    .block-container, [data-testid="stMainBlockContainer"] {{ padding:3.4rem .7rem 3rem !important; }}
    h3 {{ font-size:1.35rem !important; }}
    .mt-tiles {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap:8px; }}
    .mt-tile {{ padding:.6rem .75rem; border-radius:12px; }}
    .mt-tile .val {{ font-size:1.3rem; }}
    .mt-tile .sub {{ font-size:.72rem; }}
    .mt-tile:last-child:nth-child(odd) {{ grid-column: span 2; }}
    .mt-tiles.k3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap:6px; }}
    .mt-tiles.k3 .mt-tile {{ grid-column:auto; padding:.45rem .55rem; }}
    .mt-tiles.k3 .mt-tile .lbl {{ font-size:.72rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .mt-tiles.k3 .mt-tile .val {{ font-size:1.2rem; }}
    .mt-tiles.k3 .mt-tile .sub {{ display:none; }}
    /* Home title row: title on its own line, the two buttons side by side under it */
    .st-key-mtbar_home [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; gap:.4rem !important; }}
    .st-key-mtbar_home [data-testid="stColumn"]:nth-child(-n+2) {{ flex:1 1 100% !important; min-width:100% !important; }}
    .st-key-mtbar_home [data-testid="stColumn"]:first-child {{ padding-bottom:.6rem; }}
    .st-key-mtbar_home {{ margin-bottom:0; }}
    .mt-h {{ font-size:1.3rem; display:block; margin-bottom:.15rem; }}
    .mt-h span {{ display:inline; margin-left:.35rem; }}
    .st-key-mtbar_home [data-testid="stColumn"]:nth-child(n+3) {{ flex:1 1 0 !important; min-width:0 !important; width:auto !important; }}
    .mt-line {{ padding:.4rem .55rem; gap:.4rem; }}
    .mt-line .cnt {{ display:none; }}
    button[data-variant="pills"] {{ padding:.35rem .8rem !important; min-height:2.1rem; font-size:.9rem; }}
    [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{ max-width:100%; overflow-x:auto; }}
    button[data-variant="segmented_control"] {{ padding:.4rem .75rem !important; white-space:nowrap; }}
    .mt-cust {{ padding:.6rem .7rem; }}
    .mt-chip {{ font-size:.78rem; }}
    [class*="st-key-mtdesk"] {{ display:none !important; }}
    [class*="st-key-mtmob"] {{ display:block !important; }}
    [data-testid="stTabs"] button[role="tab"] {{ padding:.4rem .5rem; font-size:.9rem; }}
  }}
</style>
"""


# 27 Nov (user): the GitHub / Fork buttons Streamlit shows on top are for Creators only.
_NO_GITHUB = ("<style>[data-testid='stToolbarActions'], [data-testid='stToolbarActionButton'], "
              ".stToolbarActions, .stAppToolbar a[href*='github.com'] {display: none !important;}</style>")
_GITHUB_OK = ("<style>[data-testid='stToolbarActions'], .stToolbarActions {display: flex !important;} "
              "[data-testid='stToolbarActionButton'], .stAppToolbar a[href*='github.com'] "
              "{display: inline-flex !important;}</style>")


def inject_css() -> None:
    st.markdown(_CSS + _NO_GITHUB, unsafe_allow_html=True)


def numbered(df):
    """An item number (#) as the first column (core.production_calc.numbered)."""
    from core.production_calc import numbered as _n
    return _n(df)


def num_label(n: int, text: str) -> str:
    """Small muted item number before a name: '1  Apple'."""
    from html import escape
    return f"<span class='mt-num'>{n}</span>{escape(str(text))}"


def hide_nav_links(paths: list[str]) -> None:
    """Hide the sidebar entries of the redirect-only pages (old addresses, /signin)."""
    if not paths:
        return
    sel = ", ".join(f'[data-testid="stSidebarNav"] li:has(a[href$="/{p}"])' for p in paths)
    st.html(f"<style>{sel} {{display: none !important;}}</style>")


def connection_banner() -> None:
    """Loud warning on every page when the app is not using the Google Sheet."""
    if get_backend().mode == "gsheets":
        return
    from core.sheets import CONNECT_ERROR

    reason = CONNECT_ERROR["reason"] or config.google_status()[1]
    names = config.secret_names()
    found = ("Secrets the app can see: " + ", ".join(f"`{n}`" for n in names) + "."
             if names else "The app sees **no secrets at all** (the Secrets box is empty or not saved).")
    st.error("**Not connected to the Google Sheet.** The app is showing built-in test data and "
             "nothing is saved to your sheet. " + (reason or "")
             + " Fix it in Streamlit Cloud → Manage app → Settings → Secrets, then Reboot app.\n\n"
             + found, icon="⚠️")


def badge(status: str) -> str:
    cls = {"Frozen": "frz", "Locked": "frz", "Cancelled": "cnl"}.get(status, "sub")
    return f'<span class="mt-badge {cls}">{status}</span>'


# ---------------------------------------------------------------- flash

def flash(kind: str, text: str) -> None:
    """Queue a message shown at the top of the next page render."""
    st.session_state.setdefault("_flash", []).append((kind, text))


def day_input(box, key: str, label: str = "Date"):
    """Date picker of the Pre-production pages: the date chosen on one page is the date the next page opens
    on (Pre-Production Actual -> Production Detail Process -> Production Summary), so back-dated entry does not
    fall back to today. A new sign-in starts on today."""
    from core import config
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get("o2_day") or config.now_ist().date()
    day = box.date_input(label, key=key, format="DD/MM/YYYY")
    st.session_state["o2_day"] = day
    return day


ALL_DATES = "All dates"


def day_pills(key: str, days: list, default=None, fmt=None, label: str = "Delivery date", *, bar: bool = False,
              every: bool = True, keep: bool = False, marks: dict | None = None) -> str:
    """22 Dec (user): the near dates as pills, and the **All dates** pill opens a calendar right under it: any other
    day, or "Show all dates". The day chosen there is written on that pill (a near day lights its own pill).
    bar = the dark date bar (Production / Batching sheet); every = False: no all-dates view, the pill reads "Pick a
    date" (Hourly tracker); keep = clicking the lit day keeps it; marks = {day: indents} for the calendar's dots.
    Returns the ISO date chosen, or ALL_DATES."""
    from datetime import date as _date
    from core import config
    from pages_src import datepill
    pk, dk, lk = f"{key}_p", f"{key}_far", f"{key}_last"     # near pill chosen / ALL_DATES or a calendar day / last near
    near = [d.isoformat() if isinstance(d, _date) else str(d) for d in days]
    s = st.session_state
    if pk not in s or (s[pk] and s[pk] not in near):         # first time, back from another page, or past midnight
        s[pk] = default if default in near else (near[0] if near else None)
        s[dk] = None if near else ALL_DATES
    s[lk] = s[pk]

    def _on_pill():
        if s.get(pk):
            s[dk] = None
        elif not s.get(dk):                 # the lit pill clicked again: stays, or (Upload PO, All indents) every date
            if keep:
                s[pk] = s.get(lk)
            else:
                s[dk] = ALL_DATES

    def _on_far():
        got = datepill.picked(s.get(f"{key}_cal"))
        if not got or (got == ALL_DATES and not every):
            return
        s[pk] = got if got in near else None
        s[dk] = None if got in near else got

    if bar:
        st.markdown(f"<div class='mt-lbl'>{label}</div>", unsafe_allow_html=True)
    with st.container(horizontal=True, vertical_alignment="center" if bar else "bottom", gap="xsmall",
                      width="content" if bar else "stretch", key=f"{key}_{'datebar' if bar else 'row'}"):
        if near:
            (st.segmented_control if bar else st.pills)(
                label, near, key=pk, on_change=_on_pill, format_func=fmt or str, width="content",
                label_visibility="collapsed" if bar else "visible")
        far = s.get(dk)
        datepill.render(f"{key}_cal", far, s.get(pk) or "", config.now_ist().date().isoformat(), _on_far, bar=bar,
                        every=every, marks=marks)
    return far or s.get(pk) or ALL_DATES


def show_flash() -> None:
    for kind, text in st.session_state.pop("_flash", []):
        getattr(st, kind, st.info)(text)


# ---------------------------------------------------------------- user

COOKIE = "mt_indent_session"


LS_KEY = "mt_indent_session"
QP = "s"   # one-time query parameter used to hand the stored sign-in to the server


def _set_cookie(value: str, max_age: int) -> None:
    """Remember (or forget, with max_age=0) the sign-in in this browser: a
    cookie, plus localStorage because some hosts (Streamlit Cloud) do not pass
    browser cookies through to the app."""
    import json
    st.html(
        "<script>(function(){"
        f"const v={json.dumps(value)}, age={int(max_age)};"
        f"document.cookie={json.dumps(COOKIE + '=')}+v+'; path=/; max-age='+age+'; SameSite=Lax'"
        "+(location.protocol==='https:'?'; Secure':'');"
        f"try{{ if(v && age>0) localStorage.setItem({json.dumps(LS_KEY)}, JSON.stringify({{t:v, exp:Date.now()+age*1000}}));"
        f" else localStorage.removeItem({json.dumps(LS_KEY)}); }}catch(e){{}}"
        "})();</script>",
        unsafe_allow_javascript=True, width=1)


# 15 Dec (2nd try): on a refresh Streamlit Cloud does not pass the sign-in cookie, so the app used to draw
# the sign-in form and the browser then reloaded the whole page with the stored sign-in (form flash + a
# white page). Now a tiny component (pages_src/signin) hands the stored sign-in to the app in the same
# page: no reload. Until it answers, the page is plain white with "Signing in…" in the centre.
WAITING = "waiting"
def _logo_uri() -> str:
    """The company logo (pages_src/signin/logo.png, 192 px; shown at 67 px) as a data address, read once."""
    global _LOGO
    if _LOGO is None:
        import base64
        from pathlib import Path
        try:
            raw = (Path(__file__).parent / "signin" / "logo.png").read_bytes()
            _LOGO = "data:image/png;base64," + base64.b64encode(raw).decode()
        except OSError:
            _LOGO = ""
    return _LOGO


_LOGO = None


def _signing_in_html() -> str:
    logo = _logo_uri()
    return (
        "<style>"
        ".mt-signing{position:fixed;inset:0;z-index:1000001;background:#fff;display:flex;flex-direction:column;"
        "align-items:center;justify-content:center;gap:18px;font-family:'Source Sans Pro',sans-serif;"
        "font-size:1.15rem;color:#31333f}"
        ".mt-signing img{width:67px;height:67px}"
        # the dots hang outside the text, so the logo sits over the middle of "Signing in" itself
        ".mt-sign-txt{position:relative}.mt-sign-txt span{position:absolute;left:100%}"
        ".mt-signing a{font-size:.9rem;color:#31333f;opacity:0;pointer-events:none;"
        "animation:mtSignSlow 0s linear 8s forwards}"
        "@keyframes mtSignSlow{to{opacity:.7;pointer-events:auto}}"   # safety net: never stuck on this screen
        "</style><div class='mt-signing'>"
        + (f"<img src='{logo}' alt=''>" if logo else "") +
        "<div class='mt-sign-txt'>Signing in<span>…</span></div>"
        "<a href='?pin=1' target='_self'>Taking long? Sign in with your PIN</a></div>")


_SIGNIN = None


def _signin_component():
    global _SIGNIN
    if _SIGNIN is None:
        import streamlit.components.v1 as components
        from pathlib import Path
        _SIGNIN = components.declare_component("mt_signin", path=str(Path(__file__).parent / "signin"))
    return _SIGNIN


def browser_sign_in():
    """Signed out on this run: ask the browser for its stored sign-in (once per session).
    Returns WAITING while the browser has not answered, else None (show the sign-in form);
    a valid stored sign-in signs the user in and reruns the app."""
    s = st.session_state
    if s.get("_cookie_rejected") or s.get("_flash") or s.get("_browser_asked") or st.query_params.get("pin"):
        return None
    token = _signin_component()(key="mt_signin_restore", default=None)
    if token is None:
        st.html(_signing_in_html())
        return WAITING
    s["_browser_asked"] = True
    if token and _sign_in_with(str(token)) is not None:
        st.html(_signing_in_html())   # keep the white screen up until the user's page is drawn (no form in between)
        st.rerun()
    return None


def remember_login(user: auth.User) -> None:
    """Called once after sign-in: keep the browser signed in."""
    st.session_state["_set_cookie"] = True


def flush_cookie() -> None:
    """Write / clear the stored sign-in on this run if asked (needs a rendered page)."""
    s = st.session_state
    if s.pop("_clear_cookie", False):
        _set_cookie("", 0)
    if s.pop("_set_cookie", False) and s.get("user"):
        try:
            if str(s["user"].get("role", "")).lower() == "avo":     # Avo Monitoring-only sign-in
                from core import avo
                token = avo.make_token(s["user"]["email"])
            else:
                token = auth.make_session_token(masters.load_masters().access, s["user"]["email"])
        except Exception:  # noqa: BLE001
            return
        _set_cookie(token, max(1, auth.session_token_expiry(token) - int(__import__("time").time())))


def _query_token() -> str | None:
    try:
        tok = st.query_params.get(QP)
        if tok:
            del st.query_params[QP]   # never leave the token in the address bar
        return tok or None
    except Exception:
        return None


def _cookie_token() -> str | None:
    try:
        return st.context.cookies.get(COOKIE)
    except Exception:
        return None


def _from_cookie() -> auth.User | None:
    qtok = _query_token()
    token = qtok or _cookie_token()
    if not token or (st.session_state.get("_cookie_rejected") and not qtok):
        return None
    return _sign_in_with(token)


def _sign_in_with(token: str) -> auth.User | None:
    """Sign in with a stored sign-in token (cookie, URL or the browser's storage); a bad one is forgotten."""
    try:
        user = auth.user_from_session_token(masters.load_masters().access, token)
    except SheetError:
        return None
    if user is None:     # 11 Dec: an Avo Monitoring-only sign-in
        try:
            from core import avo
            user = avo.user_from_token(token)
        except Exception:  # noqa: BLE001
            user = None
    if user is None:
        st.session_state["_cookie_rejected"] = True
        st.session_state["_clear_cookie"] = True
        return None
    from pages_src import state
    sign_in(user)
    # the stored sign-in keeps its original expiry: the PIN is asked again after session_hours
    state.restore_later(user.email)   # the draft is back on Create indent (fetched there)
    return user


def current_user() -> auth.User | None:
    """The signed-in user, re-checked against the (cached) Access tab so a
    revoked user is signed out within a few minutes. After a refresh or a
    closed tab the browser's sign-in cookie signs the user back in."""
    u = st.session_state.get("user")
    if not u:
        restored = _from_cookie()
        if restored is None:
            return None
        u = st.session_state["user"]
    if str(u.get("role", "")).lower() == "avo":     # 11 Dec: Avo Monitoring-only sign-in (own list)
        from core import avo
        try:
            user = avo.avo_user(u["email"])
        except Exception:  # noqa: BLE001
            return auth.User.from_dict(u)
        if user is None:
            sign_out(message=f"Avo Monitoring access for {u['email']} has been removed.")
        return user
    try:
        m = masters.load_masters()
    except SheetError:
        return auth.User.from_dict(u)  # sheet briefly unavailable: keep the session
    user = auth.resolve_user(m.access, u["email"])
    if user is None:
        sign_out(message=f"Access for {u['email']} has been removed.")
        return None
    return user


def sign_in(user: auth.User) -> None:
    st.session_state.user = user.to_dict()


def sign_out(message: str | None = None) -> None:
    from pages_src import state

    try:
        state.autosave(force=True)
    except Exception:
        pass
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.session_state["_clear_cookie"] = True       # forget this browser
    st.session_state["_cookie_rejected"] = True    # don't sign straight back in
    if message:
        flash("warning", message)


def refresh_data() -> None:
    masters.clear_cache()
    indents.refresh_all()


def sheet_error(e: Exception, what: str = "") -> None:
    st.error((what + " " if what else "") + str(e))


# ---------------------------------------------------------------- sidebar

SB_CSS = """<style>
.st-key-sb_menu,.st-key-sb_in{gap:2px !important}
.st-key-sb_menu .stButton button,.st-key-sb_menu .stLinkButton a,.st-key-sb_menu summary{width:100%;min-height:36px;justify-content:flex-start;border:0 !important;
  border-radius:8px;background:transparent !important;box-shadow:none;padding:0 8px !important;color:#24302A !important;font-weight:400;text-decoration:none}
.st-key-sb_menu .stButton button>div,.st-key-sb_menu .stLinkButton a>div{justify-content:flex-start;width:100%}
.st-key-sb_menu .stButton button:hover,.st-key-sb_menu .stLinkButton a:hover,.st-key-sb_menu summary:hover{background:#E3ECE7 !important}
.st-key-sb_menu .stButton button:focus-visible,.st-key-sb_menu .stLinkButton a:focus-visible,.st-key-sb_menu summary:focus-visible{outline:2px solid #1F6B4A;outline-offset:-2px}
.st-key-sb_menu [data-testid="stExpander"] details{border:0;background:transparent}
.st-key-sb_menu [data-testid="stExpanderDetails"]{padding:0 0 4px 16px !important;border:0}
.st-key-sb_in [data-testid="stExpanderDetails"]{padding:4px 8px 10px !important}
.st-key-sb_menu [data-testid="stForm"]{border:0;padding:0}
.st-key-sb_menu [data-testid="stIconMaterial"]{color:#5F6B65 !important}
.st-key-sb_menu summary>span>span:first-child:not(:last-child){display:none}
.st-key-sb_menu summary p>span{color:#5F6B65 !important;margin-right:6px}
.st-key-sb_menu>div>.stExpander>details>summary:after{content:"";flex:0 0 7px;height:7px;margin:-3px 4px 0 auto;border:solid #5F6B65;border-width:0 1.5px 1.5px 0;transform:rotate(45deg)}
.st-key-sb_menu>div>.stExpander>details[open]>summary:after{transform:rotate(225deg);margin-top:4px}
.sb-role{color:#5F6B65;font-size:.82rem;padding:2px 8px 6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>"""


def _my_name(user: auth.User) -> str:
    """The person's name; an e-mail typed as the name (or no name) is shown as a name made from it."""
    from core import who
    n = str(user.name or "").strip()
    return n if n and "@" not in n else who.name_of(user.email)


def sidebar(user: auth.User) -> None:
    """31 Dec (user: simple): two rows, Refresh data and the person's name; the rest opens under the name."""
    if user.is_full_owner:
        st.markdown(_GITHUB_OK, unsafe_allow_html=True)
    must = bool(st.session_state.get("must_change_pin"))
    alerts_too = user.is_owner or user.is_warehouse
    if alerts_too:
        from pages_src import push_ui
    with st.sidebar:
        html(SB_CSS)
        if must:
            st.warning("You signed in with the initial PIN. Please set your own PIN below.")
        with st.container(key="sb_menu"):
            if st.button("Refresh data", icon=":material/sync:", width="stretch", key="sb_ref",
                         help=f"The data also updates by itself every {config.master_cache_seconds() // 60} min"):
                refresh_data()
                st.toast("Data refreshed from the sheet")
            with st.expander(f":material/account_circle: {_my_name(user)}", expanded=must), st.container(key="sb_in"):
                html(f"<div class='sb-role' title='{esc(user.email)}'>{esc(role_name(user.role))}</div>")
                backend = get_backend()
                if backend.mode == "gsheets" and user.is_owner:
                    st.link_button("Google Sheet", backend.sheet_url(), width="stretch")
                if alerts_too:
                    push_ui.sidebar_box(user)
                with st.expander("Change my PIN", expanded=must):
                    with st.form("change_pin", clear_on_submit=True):
                        cur = st.text_input("Current PIN", type="password", max_chars=6)
                        new = st.text_input("New PIN (4–6 digits)", type="password", max_chars=6)
                        new2 = st.text_input("Repeat new PIN", type="password", max_chars=6)
                        if st.form_submit_button("Save PIN", width="stretch"):
                            _change_pin(user, cur, new, new2)
                if st.button("Sign out", width="stretch", key="sb_out"):
                    sign_out()
                    st.rerun()
        err = st.session_state.get("draft_error")
        if err:
            st.caption(f"⚠️ Draft not saved to the sheet yet: {err}")
        if alerts_too:
            push_ui.check(user)         # invisible, so last: it leaves no gap in the menu


def _change_pin(user: auth.User, cur: str, new: str, new2: str) -> None:
    m = masters.load_masters()
    res = auth.authenticate(m.access, user.email, cur)
    if res.user is None:
        st.error("Current PIN is not correct.")
        return
    if not auth.valid_pin(new):
        st.error("New PIN must be 4 to 6 digits.")
        return
    if new != new2:
        st.error("The new PINs do not match.")
        return
    try:
        auth.upsert_access(user.email, by=user.email, pin=new,
                           **({"role": user.role, "status": auth.ACCESS_ACTIVE, "name": user.name}
                              if auth.access_row(m.access, user.email) is None else {}))
    except SheetError as e:
        sheet_error(e, "PIN not saved.")
        return
    masters.clear_cache()
    st.session_state.pop("must_change_pin", None)
    st.session_state["_set_cookie"] = True  # old sign-in tokens end with the old PIN
    st.success("PIN updated.")


def esc(x) -> str:
    from html import escape
    return escape(str(x if x is not None else ""))


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)
