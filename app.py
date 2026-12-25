"""MT Indent: entry point. Sign-in gate and sidebar navigation."""
import os
import sys
import time
import types

import streamlit as st


def _drop_stale_modules() -> None:
    """After a redeploy, Streamlit Cloud re-runs this file but may keep older
    copies of core/* and pages_src/* in memory (e.g. an old User class).
    If any app module's file changed since it was loaded, forget them all so
    they are imported fresh, together, on this run."""
    root = os.path.dirname(os.path.abspath(__file__))
    reg = sys.modules.get("_mt_loaded")
    first = reg is None              # first run of this version of app.py in this process
    if first:
        reg = types.ModuleType("_mt_loaded")
        reg.times = {}
        sys.modules["_mt_loaded"] = reg
    # list(...) copies the keys: other sessions may import modules at the same moment
    names = [n for n in list(sys.modules) if n.split(".")[0] in ("core", "pages_src")]
    now = time.time()
    stale = first and bool(names)
    for name in names:
        path = getattr(sys.modules.get(name), "__file__", "") or ""
        if name not in reg.times:    # imported later in a run (inside a function)
            reg.times[name] = now
            continue
        try:
            stale = stale or not path.startswith(root) or os.path.getmtime(path) > reg.times[name]
        except OSError:
            stale = True
    if stale:
        for name in names:
            sys.modules.pop(name, None)
        reg.times = {}


def _remember_modules() -> None:
    reg = sys.modules["_mt_loaded"]
    now = time.time()
    for name in list(sys.modules):
        if name.split(".")[0] in ("core", "pages_src"):
            reg.times.setdefault(name, now)


_drop_stale_modules()

from core import page_timing as _pt  # noqa: E402   (17 Dec: how long each page takes, logged every 10 minutes)

_pt.begin()


def _run_timed(nav_, who=None) -> None:
    """Run the chosen page and note how long this whole run took (core/page_timing.py). A run cut off by a
    page switch or st.rerun counts as "cut short"; st.stop() is a normal end."""
    cut = False
    try:
        nav_.run()
    except BaseException as e:
        cut = type(e).__name__ == "RerunException"
        raise
    finally:
        got = _pt.end(f"{nav_.title} · /{nav_.url_path}" if nav_.url_path else str(nav_.title), cut, who)
        if not cut and ("_pt_t0" in st.session_state or "_pt_pin" in st.session_state):
            g, n = (got[1], got[2]) if got else (0.0, 0)
            _pt.signin_first_page(st.session_state, g, n, who)   # 18 Dec: sign-in total, until this first page


st.set_page_config(page_title="MT Indent", page_icon="🧾", layout="wide")

from core import config as _config  # noqa: E402   (15 Dec: the trial app runs this same code)
if _config.trial_copy():
    if _config.sheet_id() == _config.LIVE_SHEET_ID:
        st.error("Trial copy is pointing at the LIVE Google Sheet. Change sheet_id in the secrets "
                 "to the trial sheet. Nothing runs until then.")
        st.stop()
    st.markdown("<div style='background:#FFF4D6;border:1px solid #E8C25A;border-radius:6px;"
                "padding:4px 10px;font-size:0.85rem'>🧪 <b>TRIAL COPY</b> · live data copied every hour · "
                "no e-mails · no alerts · no ops-sheet sync</div>", unsafe_allow_html=True)

from pages_src import dashboard as dashboard_page  # noqa: E402   (12 Dec: Dashboard first, Home kept)
from pages_src import access, common, home, indent, login, my_indents, po_upload, production, tracker  # noqa: E402
from pages_src import delivery_times  # noqa: E402   (Bulk indents page removed 21 Nov)
from pages_src import indent_actions  # noqa: E402   (10 Dec: PO window cancel on leaving the page)
from pages_src import push_ui  # noqa: E402   (26 Nov: browser push alerts)
from pages_src import prod_actual  # noqa: E402   (30 Nov: Pre-Production Actual, moved from the trial app)
from pages_src import processed2  # noqa: E402   (30 Nov: Production Detail Process + Production Summary)
from pages_src import prod_v3 as prod_v3_page  # noqa: E402   (25 Dec: new trial of the two pre-production pages)
from pages_src import transfers  # noqa: E402   (5 Dec: Inter-city transfer + Receive transfer)
from pages_src import avo as avo_page  # noqa: E402   (11 Dec: Avo Monitoring, from the trial app)
from core import avo as _avo  # noqa: E402
from pages_src import pricing as pricing_page  # noqa: E402   (23 Dec: Pricing, Creators only)
from core import pricing as _pricing  # noqa: E402

_remember_modules()

# Hourly e-mail trigger: GitHub Actions opens the app with ?hourly=run every hour
# 8 AM-2 PM. This only sends what the schedule would send anyway (never forced:
# outside the window it does nothing, and each hour goes out once - Mail_Log).
if st.query_params.get("hourly") == "run":
    from core import hourly as _hourly
    try:
        _res = _hourly.run()
        _txt = "; ".join(f"{r['status']} {r['to']} {r.get('detail', '')}".strip() for r in _res)
    except Exception as _e:  # noqa: BLE001 - reported back to the workflow log
        _txt = f"error {type(_e).__name__}: {_e}"
    from core import dispatch_sync as _ds
    from core import sheet_registry as _reg
    from core.sheets import quota_report
    _tabs = _reg.daily_tab_check()     # 16 Dec: once a day (8 AM run): tabs the app needs, still there?
    _txt = ((_txt or "nothing to do") + f" | dispatch sheet: {_ds.sync()}" + (f" | {_tabs}" if _tabs else "")
            + f" | {quota_report()}")
    from core import accounts as _acc            # 17 Dec: which sheets use the second service account
    _txt += f" | {_acc.summary()}"
    st.text(f"HOURLY-RESULT: {_txt}")
    st.stop()

# 15 Dec (user): the trial app copies every live tab into its own sheet every hour; GitHub Actions opens it
# with ?mirror=run (.github/workflows/trial-mirror.yml). Only on the trial copy; the live app ignores it.
# 24 Dec: ?who=fill writes last week's who / when columns onto Indent_Lines (from the sheet's own history;
# only the 8 who / when columns are written, so it can be run again safely).
if st.query_params.get("who") == "fill":
    from core import trial_mirror as _tm
    st.text(f"WHO-RESULT: {_tm.fill_who()}")
    st.stop()

if st.query_params.get("mirror") == "run" and _config.trial_copy():
    from core import trial_mirror as _tm
    st.text(f"MIRROR-RESULT: {_tm.run()}")
    st.stop()

common.inject_css()
common.connection_banner()


@st.cache_resource(show_spinner=False)
def _views_once() -> bool:
    """After a redeploy: rebuild the Indent_vs_PO / Indent_Changes tabs once (background)."""
    from core import sheet_views
    sheet_views.refresh_soon()
    try:                                   # 11 Dec: also the teams' production tabs (old + Mumbai layout)
        from core import auto_sheet
        auto_sheet.publish_soon()
    except Exception:  # noqa: BLE001
        pass
    return True


_views_once()


@st.cache_resource(show_spinner=False)
def _traffic_log_once() -> bool:
    """16 Dec: start the 10-minute Traffic_Log writer once per server process (core/traffic_log.py)."""
    try:
        from core import traffic_log
        from core.sheets import get_backend
        return traffic_log.start(get_backend())
    except Exception:  # noqa: BLE001 - measurement never stops the app
        return False


_traffic_log_once()


@st.cache_resource(show_spinner=False)
def _masters_warm_once() -> bool:
    """18 Dec: read the masters in the background when the process starts, so the first sign-in finds them."""
    try:
        from core import masters as _m
        _m.warm_soon()
    except Exception:  # noqa: BLE001
        pass
    return True


_masters_warm_once()
# every address the app has ever had: signed out they show the sign-in form, signed in an
# address this user has no page for goes to his first page (no "Page not found", 21 Nov)
GATE_PATHS = ("dashboard", "home", "indent", "bulk-indents", "delivery-times", "upload-po", "upload-po-new", "tracker", "indents", "production",
              "batching", "city-sku-report", "access", "preprod-actual", "batching-plan",
              "dispatch", "returns", "dispatch-check", "return-grading", "production-detail", "production-summary",
              "preprod-new", "production-detail-new",
              "transfer", "receive-transfer", "avo-monitoring", "avo-access", "avo-quality", "avo-summary")
user = common.current_user()
common.flush_cookie()

if user is None:
    _pt.signin_arrived(st.session_state)              # 18 Dec: the sign-in is timed (core/page_timing.py)
    try:
        _waiting = common.browser_sign_in() == common.WAITING   # 15 Dec: the stored sign-in, handed over in the page
    except BaseException as _e:
        if type(_e).__name__ == "RerunException":    # the saved sign-in was good: on to the page
            _pt.signin_step(st.session_state, "saved sign-in checked", cut=True)
        raise
    if _waiting:
        _pt.signin_step(st.session_state, "waiting for the browser")
        st.stop()                                     # (no reload); only "Signing in…" until it answers
    # every page address shows the sign-in form (no "Page not found" after a refresh),
    # and once signed in the user lands on the page they were on
    gate = [st.Page(login.render, title="Sign in", icon="🔐", url_path="login", default=True)]
    for path in ("signin",) + GATE_PATHS + pricing_page.PATHS:   # the default page only answers "/", so /signin needs its own
        gate.append(st.Page(lambda: login.render(), title="Sign in", icon="🔐", url_path=path))
    try:
        st.navigation(gate, position="hidden").run()
    except BaseException as _e:
        if type(_e).__name__ == "RerunException" and st.session_state.get("user"):   # PIN accepted
            _pt.signin_step(st.session_state, "PIN checked", cut=True)
            _pt.signin_pin_ok(st.session_state)
        raise
    _pt.signin_step(st.session_state, "form shown")
    st.stop()

# 11 Dec: someone only on Avo Access sees Avo Monitoring and nothing else
if _avo.is_avo_only(user):
    _avo_pages = avo_page.avo_pages(user)
    _avo_pg = _avo_pages[0]
    _own = {p_.url_path for p_ in _avo_pages}
    _gone = [x for x in ("signin", "login") + GATE_PATHS if x not in _own]
    _other = [st.Page(lambda: st.switch_page(_avo_pg), title=f"go {x}", url_path=x) for x in _gone]
    # the default page only answers "/", so it is a hidden start page and Log inputs keeps /avo-monitoring
    _other.append(st.Page(lambda: st.switch_page(_avo_pg), title="Start", url_path="start", default=True))
    common.hide_nav_links(_gone + ["start", ""])
    st.session_state.pop("_go_avo", None)
    _nav = st.navigation({"Avo Monitoring": _avo_pages + _other}, expanded=True)
    avo_page.sidebar(user)
    _run_timed(_nav, user)
    st.stop()

# from the plain role text, so the menu never depends on newer User properties
_role = str(getattr(user, "role", "") or "").lower()
makes_indents = _role != "warehouse"
sees_production = _role in ("owner", "owner_full", "warehouse")

pages = {
    "dashboard": st.Page(lambda: dashboard_page.render(user), title="Dashboard", icon="📊", url_path="dashboard"),
    "home": st.Page(lambda: home.render(user), title="Home", icon="🏠", url_path="home"),
    "indent": st.Page(lambda: indent.render(user), title="Create indent", icon="📝", url_path="indent"),
    "my_indents": st.Page(lambda: my_indents.render(user), title="All indents" if user.is_owner else "My indents",
                          icon="📋", url_path="indents"),
    "po": st.Page(lambda: po_upload.render(user), title="Upload PO", icon="📤", url_path="upload-po"),
    "tracker": st.Page(lambda: tracker.render(user), title="Hourly tracker", icon="⏱️", url_path="tracker"),
    "production": st.Page(lambda: production.render(user), title="Production sheet", icon="🏭",
                          url_path="production"),
    "batching": st.Page(lambda: production.render_batching(user), title="Batching sheet", icon="📦",
                        url_path="batching"),
}
if user.opens_access:
    pages["access"] = st.Page(lambda: access.render(user), title="Access", icon="🔑", url_path="access")
if user.is_owner:
    pages["times"] = st.Page(lambda: delivery_times.render(user), title="Delivery times", icon="🕒",
                             url_path="delivery-times")
# 30 Nov (user): the three pre-production pages tried on the trial app are live for owners + warehouse; the older
# trial pages (Pre-production actual, Batching plan, Actual dispatch, Returns, Return grading, Dispatch check)
# are out of the menu (their code and sheet tabs stay; their addresses go to the landing page).
if sees_production:
    pages["preprod2"] = st.Page(lambda: prod_actual.render(user, "processed2"), title="Pre-Production Actual",
                                icon="📥", url_path="preprod-actual")
    pages["processed2"] = st.Page(lambda: processed2.render(user), title="Production Detail Process", icon="✅",
                                  url_path="production-detail")
    pages["tracking2"] = st.Page(lambda: processed2.render_tracking(user), title="Production Summary", icon="📊",
                                 url_path="production-summary")
    # 25 Dec (user): the v3 test page as a NEW trial beside the pages in use (own tabs; old pages untouched)
    if str(_config.get("prod_v3_on", _config.trial_copy())).strip().lower() in {"1", "true", "yes", "on"}:
        pages["v3_entry"] = st.Page(lambda: prod_v3_page.render_entry(user), title="Inventory Taken (Pre Prod)",
                                    icon="📥", url_path="preprod-new")
        pages["v3_process"] = st.Page(lambda: prod_v3_page.render_process(user),
                                      title="Production Detail", icon="✅",
                                      url_path="production-detail-new")
    # 5 Dec (user): inter-city indents (Zepto Ahmedabad supplied from Mumbai)
    pages["transfer"] = st.Page(lambda: transfers.render_send(user), title="Inter-city transfer", icon="🚚",
                                url_path="transfer")
    pages["receive"] = st.Page(lambda: transfers.render_receive(user), title="Receive transfer", icon="📬",
                               url_path="receive-transfer")
# 11 Dec (user): Avo Monitoring only with Avo access (Avo Access row, or Owner / Creator)
try:
    _sees_avo = _avo.can_open(user)
except Exception:  # noqa: BLE001  (Avo sheet not reachable: the rest of the app is untouched)
    _sees_avo = _avo.is_owner_level(user)
if _sees_avo:
    _ap = avo_page.avo_pages(user)
    pages["avo"] = _ap[0]
    for _i, _p in enumerate(_ap[1:], start=1):
        pages[f"avo_{_i}"] = _p
# 23 Dec (user): Pricing for Creators only; nobody else gets the pages, the menu section or their addresses
_sees_pricing = _pricing.can_see(user)
if _sees_pricing:
    pages.update(pricing_page.pages(user))
common.PAGES.clear()
common.PAGES.update(pages)

# Sales: indents + PO.  Warehouse: production, batching, hourly tracker.  Owner: everything.
sections = {}
if makes_indents:
    # 12 Dec (user): Dashboard first and the landing page; Home stays in the menu for now
    sections["Indents"] = [pages["dashboard"], pages["home"], pages["indent"], pages["my_indents"], pages["po"]]
if sees_production:   # owner and warehouse; sales do not get production or the hourly tracker
    # 15 Dec (user): the Dashboard for every user but Avo-only ones; warehouse sees it first (read only)
    sections["Production"] = ([] if makes_indents else [pages["dashboard"]]) + [pages["production"],
                                                                                pages["batching"], pages["tracker"]]
    if "v3_entry" in pages:
        # 25 Dec (user, trial): the new two replace Pre-Production Actual / Production Detail Process in the menu;
        # the old pages' code and their sheet tabs are untouched (their addresses go to the landing page)
        sections["Pre-production"] = [pages["v3_entry"], pages["v3_process"], pages["tracking2"]]
        pages.pop("preprod2", None)
        pages.pop("processed2", None)
    else:
        sections["Pre-production"] = [pages["preprod2"], pages["processed2"], pages["tracking2"]]
    # 8 Dec (user): Inter-city transfer / Receive transfer are out of the menu (code and tabs kept)
if "avo" in pages:
    sections["Avo Monitoring"] = [p_ for k_, p_ in pages.items() if k_ == "avo" or k_.startswith("avo_")]
if _sees_pricing:
    sections["Pricing"] = [pages["pr_track"], pages["pr_demand"], pages["pr_pos"]]
if user.is_owner:
    sections["Admin"] = ([pages["access"]] if "access" in pages else []) + [pages["times"]]
landing = pages["dashboard"] if (makes_indents or sees_production) else pages.get("avo", pages["home"])
URLS = {"dashboard": "dashboard", "home": "home", "indent": "indent", "my_indents": "indents", "po": "upload-po",
        "tracker": "tracker", "production": "production", "batching": "batching", "access": "access",
        "times": "delivery-times", "preprod2": "preprod-actual", "processed2": "production-detail",
        "tracking2": "production-summary", "transfer": "transfer", "receive": "receive-transfer",
        "avo": "avo-monitoring"}
in_menu = [pg for group in sections.values() for pg in group]
shown = {URLS.get(k) or pg.url_path for k, pg in pages.items() if any(pg is q for q in in_menu)}   # addresses the menu already uses
_away = [x for x in ("signin", "login") + GATE_PATHS if x not in shown]
last = list(sections)[-1]
# 11 Dec (user): Avo addresses say "no access" to people without Avo access
_no_avo = [x for x in avo_page.AVO_PATHS if x in _away and not _sees_avo]
_away = [x for x in _away if x not in _no_avo]
sections[last] = sections[last] + [st.Page(avo_page.render_no_access, title=f"no {x}", url_path=x) for x in _no_avo]
sections[last] = sections[last] + [st.Page(lambda: st.switch_page(landing), title=f"go {x}", url_path=x)
                                   for x in _away]
# 1 Dec (user: "Page not found" on /home): Streamlit's default page answers only "/", never its own address.
# So the default is a hidden start page that goes to the landing page; Home keeps /home, Production /production.
sections[last] = sections[last] + [st.Page(lambda: st.switch_page(landing), title="Start", url_path="start",
                                           default=True)]
common.hide_nav_links(_away + _no_avo + [""])       # "" = the start page's link (its address is the bare "/")
nav = st.navigation(sections, expanded=True)
if st.session_state.pop("_go_avo", False) and "avo" in pages:   # signed in with the Avo PIN
    st.switch_page(pages["avo"])
indent_actions.left_page(nav.url_path)   # 10 Dec: leaving the page (phone back) cancels an open PO window
common.sidebar(user)
push_ui.prompt(user)   # 26 Nov: ask warehouse / owners to allow PO alerts (browser push)
_run_timed(nav, user)
