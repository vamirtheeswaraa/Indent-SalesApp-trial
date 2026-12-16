"""17 Dec (user): how long each page takes for the people using it, kept where a reboot cannot wipe it.

app.py times every full run of a page (a click in the menu, a button, a refresh): from the top of app.py to the
end of the page. While the page runs, the time spent on Google Sheets requests (and on the waits before a retry
after "too many requests") is added up for that run only (a thread-local: background jobs are not counted).

Nothing is written per click. The numbers are added up in memory and every 10 minutes the Traffic_Log writer
(core/traffic_log.py) appends one row per page to the tab `Page_Timing` of the same "MT Indent - Traffic Log"
sheet, in ONE append with the Traffic_Log row's own writer thread. A reboot loses at most those 10 minutes.

Not measured: a fragment rerunning on its own (a filter inside a fragment), and the time the browser takes to
draw the page after the server has sent it. Measurement only: no page behaves differently.
"""
from __future__ import annotations

import threading
import time

TAB = "Page_Timing"
HEAD = ["Window start (IST)", "Window end (IST)", "App", "Page", "Opens", "Avg seconds", "Slowest seconds",
        "Avg waiting for Google (s)", "Avg app work (s)", "Google requests per open", "Slowest at (IST)",
        "Cut short (switched page / rerun)"]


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
    return st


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


def end(page: str, cut: bool = False) -> None:
    """End of the page run: add it to this window's numbers. Never raises."""
    try:
        st = _state()
        loc = st["local"]
        t0 = getattr(loc, "t0", None)
        if t0 is None or not page:
            return
        total = time.perf_counter() - t0
        g, n = loc.google, loc.calls
        loc.t0 = None
        record(page, total, g, n, cut)
    except Exception:  # noqa: BLE001
        pass


def record(page: str, total: float, google: float, calls: int, cut: bool = False) -> None:
    st = _state()
    with st["lock"]:
        if st["start"] is None:
            st["start"] = _now()
        p = st["pages"].setdefault(page, {"n": 0, "t": 0.0, "max": 0.0, "max_at": "", "g": 0.0, "calls": 0,
                                          "cut": 0})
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
                    round(g, 2), round(max(avg - g, 0.0), 2), round(p["calls"] / n, 1), p["max_at"], p["cut"]])
    return out
