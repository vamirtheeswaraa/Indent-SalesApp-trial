"""17 Dec (user): how long each page takes for the people using it, kept where a reboot cannot wipe it.

app.py times every full run of a page (a click in the menu, a button, a refresh): from the top of app.py to the
end of the page. While the page runs, the time spent on Google Sheets requests (and on the waits before a retry
after "too many requests") is added up for that run only (a thread-local: background jobs are not counted).

Nothing is written per click. The numbers are added up in memory and every 10 minutes the Traffic_Log writer
(core/traffic_log.py) appends one row per page to the tab `Page_Timing` of the same "MT Indent - Traffic Log"
sheet, in ONE append with the Traffic_Log row's own writer thread. A reboot loses at most those 10 minutes.

17 Dec: each row also counts the different people who opened the page (Users) and the opens and average time
per role (By role); the Traffic_Log row counts the people on the app at all (Active users). Only counts are
written, never a name or an e-mail.

18 Dec (user): the sign-in is timed too (it stops before a page runs, so it was never measured). Each step of it
is a row whose Page starts "Sign-in ·": "waiting for the browser" (the white "Signing in…" screen asks the
browser for its saved sign-in), "saved sign-in checked" (checking it against Access and restoring the draft),
"form shown", "PIN checked"; and two totals per person: "saved sign-in, until first page" (from the first run
to the end of the first page) and "after PIN, until first page". A step within 3 minutes of an app restart
ends in "(just after restart)", so a slow cold start shows apart from a slow Google.
Not measured: Streamlit Cloud waking a sleeping app before app.py runs at all, and

Not measured: a fragment rerunning on its own (a filter inside a fragment), and the time the browser takes to
draw the page after the server has sent it. Measurement only: no page behaves differently.
"""
from __future__ import annotations

import threading
import time

TAB = "Page_Timing"
HEAD = ["Window start (IST)", "Window end (IST)", "App", "Page", "Opens", "Avg seconds", "Slowest seconds",
        "Avg waiting for Google (s)", "Avg app work (s)", "Google requests per open", "Slowest at (IST)",
        "Cut short (switched page / rerun)",
        # 17 Dec (user): added at the END so rows already in the sheet keep their columns (blank here)
        "Users", "By role (opens · avg s)"]


def _state() -> dict:
    """Kept on gspread's module like the traffic log, so a redeploy's re-import does not lose the window."""
    try:
        import gspread.http_client as home
    except Exception:  # noqa: BLE001
        import sys
        home = sys.modules[__name__]
    st = getattr(home, "_mt_pages", None)
    if st is None:
        st = {"lock": threading.Lock(), "local": threading.local(), "start": None, "pages": {}}
        home._mt_pages = st
    st.setdefault("proc_start", time.time())   # 18 Dec: when this server process started (cold start label)
    st.setdefault("active", set())         # 17 Dec: people who opened any page since the last Traffic_Log row
    return st


def _who(user) -> tuple[str, str]:
    """(a key for counting the person, their role as shown on screen). The key never leaves this process."""
    email = str(getattr(user, "email", "") or "").strip().lower()
    role = str(getattr(user, "role", "") or "").strip().lower()
    try:
        from core.schema import role_name
        shown = role_name(role) if role else ""
    except Exception:  # noqa: BLE001
        shown = role
    return email, ("Avo only" if role == "avo" else shown) or "Unknown"


def _now():
    from core.traffic_log import _now as now
    return now()


# ------------------------------------------------------------------ one page run

def begin() -> None:
    """Top of app.py: a new page run on this thread."""
    loc = _state()["local"]
    loc.t0, loc.google, loc.calls = time.perf_counter(), 0.0, 0


def add_google(seconds: float, call: bool = True) -> None:
    """Called by core/sheets.py around each Google request (call=True) and each wait before a retry (False)."""
    loc = _state()["local"]
    if getattr(loc, "t0", None) is None:
        return                                   # not inside a page run (a background thread)
    loc.google += max(0.0, seconds)
    if call:
        loc.calls += 1


def end(page: str, cut: bool = False, user=None) -> tuple[float, float, int] | None:
    """End of the page run: add it to this window's numbers. Returns (seconds, Google seconds, requests).
    Never raises."""
    try:
        st = _state()
        loc = st["local"]
        t0 = getattr(loc, "t0", None)
        if t0 is None or not page:
            return None
        total = time.perf_counter() - t0
        g, n = loc.google, loc.calls
        loc.t0 = None
        record(page, total, g, n, cut, user)
        return total, g, n
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ 18 Dec: the sign-in

COLD_SECONDS = 180


def _cold() -> str:
    try:
        return " (just after restart)" if time.time() - _state()["proc_start"] < COLD_SECONDS else ""
    except Exception:  # noqa: BLE001
        return ""


def signin_step(session: dict, label: str, cut: bool = False) -> None:
    """End this run as one sign-in step ("Sign-in · <label>") and add its time to the person's sign-in total."""
    try:
        got = end(f"Sign-in · {label}{_cold()}", cut)
        if got:
            tot = session.setdefault("_pt_signin", [0.0, 0])
            tot[0] += got[1]
            tot[1] += got[2]
    except Exception:  # noqa: BLE001
        pass


def signin_arrived(session: dict) -> None:
    """First signed-out run of this browser session: the clock for "until first page" starts."""
    try:
        session.setdefault("_pt_t0", time.time())
    except Exception:  # noqa: BLE001
        pass


def signin_pin_ok(session: dict) -> None:
    """The PIN was accepted: the total is then counted from here (time spent typing is not the app's)."""
    try:
        session["_pt_pin"] = time.time()
    except Exception:  # noqa: BLE001
        pass


def signin_first_page(session: dict, page_google: float = 0.0, page_calls: int = 0, user=None) -> None:
    """End of the first page after a sign-in: one total row, then the clock is cleared."""
    try:
        t0 = session.pop("_pt_t0", None)
        pin = session.pop("_pt_pin", None)
        g, n = session.pop("_pt_signin", [0.0, 0])
        start, label = (pin, "after PIN, until first page") if pin else (t0, "saved sign-in, until first page")
        if start is None:
            return
        record(f"Sign-in · {label}{_cold()}", max(0.0, time.time() - start), g + page_google, n + page_calls,
               False, user)
    except Exception:  # noqa: BLE001
        pass


def record(page: str, total: float, google: float, calls: int, cut: bool = False, user=None) -> None:
    st = _state()
    who, role = _who(user) if user is not None else ("", "")
    with st["lock"]:
        if st["start"] is None:
            st["start"] = _now()
        p = st["pages"].setdefault(page, {"n": 0, "t": 0.0, "max": 0.0, "max_at": "", "g": 0.0, "calls": 0,
                                          "cut": 0})
        p.setdefault("users", set())
        p.setdefault("roles", {})
        if who:
            p["users"].add(who)
            st["active"].add(who)
        if role:
            r = p["roles"].setdefault(role, [0, 0.0])
            r[0] += 1
            r[1] += total
        p["n"] += 1
        p["t"] += total
        p["g"] += min(google, total)
        p["calls"] += calls
        p["cut"] += 1 if cut else 0
        if total >= p["max"]:
            p["max"], p["max_at"] = total, _now().strftime("%H:%M")


# ------------------------------------------------------------------ the rows (written by core/traffic_log.py)

def take() -> dict:
    st = _state()
    with st["lock"]:
        w = {"start": st["start"], "pages": st["pages"]}
        st["start"], st["pages"] = None, {}
    return w


def give_back(w: dict) -> None:
    """Rows that could not be written: they join the next window."""
    st = _state()
    with st["lock"]:
        if w.get("start") is not None:
            st["start"] = w["start"] if st["start"] is None else min(st["start"], w["start"])
        for page, v in w.get("pages", {}).items():
            p = st["pages"].get(page)
            if p is None:
                st["pages"][page] = dict(v)
                continue
            for k in ("n", "t", "g", "calls", "cut"):
                p[k] += v[k]
            p.setdefault("users", set()).update(v.get("users", set()))
            for role, (n, t) in v.get("roles", {}).items():
                r = p.setdefault("roles", {}).setdefault(role, [0, 0.0])
                r[0] += n
                r[1] += t
            if v["max"] > p["max"]:
                p["max"], p["max_at"] = v["max"], v["max_at"]


def rows(w: dict, end_at, app: str) -> list[list]:
    """One row per page, the slowest on average first; none when no page was opened."""
    start = (w.get("start") or end_at).strftime("%Y-%m-%d %H:%M")
    out = []
    for page, p in sorted(w.get("pages", {}).items(), key=lambda kv: (-kv[1]["t"] / max(kv[1]["n"], 1), kv[0])):
        n = max(p["n"], 1)
        avg, g = p["t"] / n, p["g"] / n
        out.append([start, end_at.strftime("%Y-%m-%d %H:%M"), app, page, p["n"], round(avg, 2), round(p["max"], 2),
                    round(g, 2), round(max(avg - g, 0.0), 2), round(p["calls"] / n, 1), p["max_at"], p["cut"],
                    len(p.get("users", ())), by_role(p.get("roles", {}))])
    return out


def by_role(roles: dict) -> str:
    """'Owner 5 · 3.9 s; Sales 8 · 1.1 s' (slowest role first); '-' when no one is known."""
    items = sorted(roles.items(), key=lambda kv: (-kv[1][1] / max(kv[1][0], 1), kv[0]))
    return "; ".join(f"{role} {n} · {t / max(n, 1):.1f} s" for role, (n, t) in items) or "-"


# ------------------------------------------------------------------ active users (one number on the Traffic_Log row)

def take_active() -> set:
    st = _state()
    with st["lock"]:
        a, st["active"] = st["active"], set()
    return a


def give_back_active(a: set) -> None:
    st = _state()
    with st["lock"]:
        st["active"] |= a
