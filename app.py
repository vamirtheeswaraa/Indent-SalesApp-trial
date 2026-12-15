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

st.set_page_config(page_title="MT Indent", page_icon="🧾", layout="wide")

from core import config as _config  # noqa: E402
if _config.trial_copy():
    if _config.sheet_id() == _config.LIVE_SHEET_ID:
        st.error("Trial copy is pointing at the LIVE Google Sheet. Change sheet_id in the secrets "
                 "to the trial sheet. Nothing runs until then.")
        st.stop()
    st.markdown("<div style='background:#FFF4D6;border:1px solid #E8C25A;border-radius:6px;"
                "padding:4px 10px;font-size:0.85rem'>🧪 <b>TRIAL COPY</b> · separate sheet · "
                "no e-mails · no dispatch-sheet sync</div>", unsafe_allow_html=True)

from pages_src import dashboard as dashboard_page  # noqa: E402   (12 Dec: Dashboard, Home out of the menu)
from pages_src import access, common, home, indent, login, my_indents, po_upload, production, tracker  # noqa: E402
from pages_src import prod_actual  # noqa: E402   (25 Nov: Pre-Production Actual, trial)
from pages_src import day_dispatch  # noqa: E402   (27 Nov: Dispatch + Returns at the end of the day, trial)
from pages_src import processed2  # noqa: E402   (26 Nov: option 2, accounted table by table, trial)
from pages_src import delivery_times  # noqa: E402   (Bulk indents page removed 21 Nov)
from pages_src import indent_actions  # noqa: E402   (10 Dec: PO window cancel on leaving the page)
from pages_src import push_ui  # noqa: E402   (26 Nov: browser push alerts)
from pages_src import avo as avo_page  # noqa: E402   (10 Dec: Avo Monitoring, own sheet, Creators only)
from core import avo as _avo  # noqa: E402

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
    _txt = (_txt or "nothing to do") + f" | dispatch sheet: {_ds.sync()}"
    st.text(f"HOURLY-RESULT: {_txt}")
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
# every address the app has ever had: signed out they show the sign-in form, signed in an
# address this user has no page for goes to his first page (no "Page not found", 21 Nov)
GATE_PATHS = ("dashboard", "home", "indent", "bulk-indents", "delivery-times", "upload-po", "upload-po-new", "tracker", "indents", "production",
              "batching", "city-sku-report", "access", "preprod-actual", "batching-plan",
              "dispatch", "returns", "dispatch-check", "return-grading", "processed", "production-tracking",
              "preprod-actual-2", "processed-2", "production-tracking-2", "dispatch-2", "returns-2", "production-detail", "production-summary",
              "transfer", "receive-transfer", "avo-monitoring", "avo-access", "avo-quality", "avo-summary")
user = common.current_user()
common.flush_cookie()

if user is None:
    common.restore_login_script()
    # every page address shows the sign-in form (no "Page not found" after a refresh),
    # and once signed in the user lands on the page they were on
    gate = [st.Page(login.render, title="Sign in", icon="🔐", url_path="login", default=True)]
    for path in ("signin",) + GATE_PATHS:   # the default page only answers "/", so /signin needs its own
        gate.append(st.Page(lambda: login.render(), title="Sign in", icon="🔐", url_path=path))
    st.navigation(gate, position="hidden").run()
    st.stop()

# 10 Dec: an Avo Monitoring-only sign-in sees Avo Monitoring and nothing else
if _avo.is_avo_only(user):
    _avo_pages = avo_page.avo_pages(user)    # 10 Dec night: Log inputs · Quality view (· Summary · Access)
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
    _nav.run()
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
    # 30 Nov: only the table-by-table pages (the older Processed / Production Tracking are out of the menu)
    "preprod2": st.Page(lambda: prod_actual.render(user, "processed2"), title="Pre-Production Actual", icon="📥",
                        url_path="preprod-actual-2"),
    "processed2": st.Page(lambda: processed2.render(user), title="Production Detail Process", icon="✅",
                          url_path="processed-2"),
    "tracking2": st.Page(lambda: processed2.render_tracking(user), title="Production Summary", icon="📊",
                         url_path="production-tracking-2"),
    "dispatch2": st.Page(lambda: day_dispatch.render(user), title="Dispatch", icon="🚚", url_path="dispatch-2"),
    "returns2": st.Page(lambda: day_dispatch.render_returns(user), title="Returns", icon="↩️",
                        url_path="returns-2"),
}
if user.opens_access:
    pages["access"] = st.Page(lambda: access.render(user), title="Access", icon="🔑", url_path="access")
if user.is_owner:
    pages["times"] = st.Page(lambda: delivery_times.render(user), title="Delivery times", icon="🕒",
                             url_path="delivery-times")
# 11 Dec (user): Inter-city transfer / Receive transfer are out of the menu for now (code and tabs kept)
# 10 Dec (user): Avo Monitoring is its own segment with its own access list; Creators only for now
try:
    _sees_avo = _avo.can_open(user)
except Exception:  # noqa: BLE001  (Avo sheet not reachable: the rest of the app is untouched)
    _sees_avo = _avo.is_owner_level(user)
if _sees_avo:
    _ap = avo_page.avo_pages(user)
    pages["avo"] = _ap[0]
    for _i, _p in enumerate(_ap[1:], start=1):
        pages[f"avo_{_i}"] = _p
common.PAGES.clear()
common.PAGES.update(pages)

# Sales: indents + PO.  Warehouse: production, batching, hourly tracker.  Owner: everything.
sections = {}
if makes_indents:
    # 12 Dec (user): Dashboard first; Home out of the menu (its address goes to the landing page)
    sections["Indents"] = [pages["dashboard"], pages["indent"], pages["my_indents"], pages["po"]]
if sees_production:   # owner and warehouse; sales do not get production or the hourly tracker
    # 15 Dec (user): the Dashboard for every user but Avo-only ones; warehouse sees it first (read only)
    sections["Production"] = ([] if makes_indents else [pages["dashboard"]]) + [pages["production"],
                                                                                pages["batching"], pages["tracker"]]
    sections["Pre Production"] = [pages["preprod2"], pages["processed2"], pages["tracking2"],
                                  pages["dispatch2"], pages["returns2"]]
if "avo" in pages:
    sections["Avo Monitoring"] = [p_ for k_, p_ in pages.items() if k_ == "avo" or k_.startswith("avo_")]
if user.is_owner:
    sections["Admin"] = ([pages["access"]] if "access" in pages else []) + [pages["times"]]
landing = pages["dashboard"] if (makes_indents or sees_production) else pages.get("avo", pages["dashboard"])
URLS = {"dashboard": "dashboard", "home": "home", "indent": "indent", "my_indents": "indents", "po": "upload-po",
        "tracker": "tracker", "production": "production", "batching": "batching", "access": "access",
        "times": "delivery-times",
        "preprod2": "preprod-actual-2", "processed2": "processed-2", "tracking2": "production-tracking-2",
        "dispatch2": "dispatch-2", "returns2": "returns-2", "transfer": "transfer", "receive": "receive-transfer",
        "avo": "avo-monitoring"}
in_menu = [pg for group in sections.values() for pg in group]
shown = {URLS.get(k) or pg.url_path for k, pg in pages.items() if any(pg is q for q in in_menu)}   # addresses the menu already uses
_away = [x for x in ("signin", "login") + GATE_PATHS if x not in shown]
last = list(sections)[-1]
# 11 Dec (user): Avo Monitoring is in the menu only with Avo access; its addresses say "no access" to others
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
if st.session_state.pop("_go_avo", False) and "avo" in pages:   # signed in to Avo Monitoring
    st.switch_page(pages["avo"])
indent_actions.left_page(nav.url_path)   # 10 Dec: leaving the page (phone back) cancels an open PO window
common.sidebar(user)
push_ui.prompt(user)   # 26 Nov: ask warehouse / owners to allow PO alerts (browser push)
nav.run()
