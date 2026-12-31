"""16 Dec (user): a traffic log that survives reboots and covers the whole day.

The hourly result line only reports 8 AM-2 PM, and its counts live in the app's memory, so every reboot wiped
them (7-8 reboots on 16 Dec evening). Now every request the app sends to Google Sheets is also noted here, and
every 10 minutes a background thread adds ONE row to the tab `Traffic_Log` of a separate Google Sheet
("MT Indent - Traffic Log", secret `traffic_log_sheet_id`; register name `traffic`). A reboot loses at most the
last 10 minutes, and the row after a reboot shows the new "App started" time, so reboots are visible.

Cost: one append a minute-in-ten (~144 a day) on the same service account, i.e. ~0.1 of the 60 a minute.
Users never wait for it (own thread); if Google refuses the write, the counts are carried to the next row.
Rows older than `KEEP_DAYS` are trimmed once a day. Measurement only: nothing the app reads or writes changes.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_SHEET = "19vcCfjjKEFCRKfPsS8rDWHZVJabVjkLz2Tl3EpTxRC8"
TAB = "Traffic_Log"
EVERY_MIN = 10
KEEP_DAYS = 30
# The first columns are the Run log of the "Google Sheets traffic log" doc, so rows compare one to one
# (same counters as the hourly line: quota_calls, quota_calls_dispatch, ...); the rest are new (16 Dec).
HEAD = ["Window start (IST)", "Window end (IST)", "App", "App started",
        "Main requests", "Dispatch requests", "Mapping requests", "Total", "429 retries", "429 gave up",
        "Mapping fallback", "Outage retry / gave up", "Network retry / gave up",
        "All reads", "All writes", "Refused by Google (429)", "Peak minute", "Requests in peak minute",
        "Peak reads/min", "Peak writes/min", "Per sheet", "Per tab",
        "Active users",     # 17 Dec (user): added at the END, so rows already written keep their columns
        "Memory (MB)", "Peak memory (MB)"]   # 17 Dec (user): why did the app restart? (also at the END)



def _now() -> datetime:
    return datetime.now(IST)


def _new(start: datetime | None = None) -> dict:
    return {"start": start or _now(), "r": 0, "w": 0, "refused": 0, "sheets": {}, "tabs": {}, "minutes": {}}


def _state() -> dict:
    """One state per server process, kept on gspread's module: app.py re-imports core/ after a redeploy, and the
    counts, the start time and the writer thread must survive that (only a reboot starts them again)."""
    try:
        import gspread.http_client as home
    except Exception:  # noqa: BLE001
        import sys
        home = sys.modules[__name__]
    st = getattr(home, "_mt_traffic", None)
    if st is None:
        st = {"lock": threading.Lock(), "w": _new(), "started": _now(), "thread": False,
              "qbase": {}, "qcarry": {}}
        home._mt_traffic = st
    return st


# ------------------------------------------------------------------ noting each request (called by core/sheets.py)

def tab_of(url: str, params=None, body=None) -> str:
    """The tab a Sheets request touches, from its address / ranges; '(sheet info)' / '(changes)' otherwise."""
    u = str(url or "")
    rng = ""
    if "/values/" in u:
        rng = u.split("/values/", 1)[1].split("?")[0]
        rng = rng.rsplit(":", 1)[0] if rng.rsplit(":", 1)[-1] in {"append", "clear"} else rng
    elif "/values:" in u:
        p = dict(params or {}) if not isinstance(params, (list, tuple)) else dict(params)
        rs = p.get("ranges") or [d.get("range") for d in (dict(body or {}).get("data") or []) if isinstance(d, dict)]
        rs = [rs] if isinstance(rs, str) else list(rs or [])
        rng = str(rs[0]) if rs else ""
    elif u.rstrip("/").split("/spreadsheets/")[-1].count("/") == 0 and ":" not in u.split("/spreadsheets/")[-1]:
        return "(sheet info)"
    else:
        return "(changes)"
    name = unquote(rng).split("!")[0].strip()
    if len(name) > 1 and name[0] == name[-1] == "'":
        name = name[1:-1].replace("''", "'")
    return name or "(changes)"


def note(sheet: str, method: str, url: str, params=None, body=None, status: int = 200) -> None:
    """One request: read (GET) or write, per sheet, per tab, per minute; a 429 counts as refused. Never raises."""
    try:
        k = 0 if str(method).upper() == "GET" else 1
        tab = f"{sheet}:{tab_of(url, params, body)}"
        minute = _now().strftime("%H:%M")
        st = _state()
        with st["lock"]:
            w = st["w"]
            w["r" if k == 0 else "w"] += 1
            if status == 429:
                w["refused"] += 1
            w["sheets"].setdefault(sheet, [0, 0])[k] += 1
            w["tabs"].setdefault(tab, [0, 0])[k] += 1
            w["minutes"].setdefault(minute, [0, 0])[k] += 1
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ the hourly line's counters, per window
# core/sheets.QUOTA_STATS is set back to 0 by every hourly report; what was counted before that is kept here.

def absorb_reset(current: dict) -> None:
    """Called by sheets.quota_report just before it zeroes QUOTA_STATS."""
    try:
        st = _state()
        with st["lock"]:
            for k, v in current.items():
                b = st["qbase"].get(k, 0)
                st["qcarry"][k] = st["qcarry"].get(k, 0) + (v - b if v >= b else v)
            st["qbase"] = {}
    except Exception:  # noqa: BLE001
        pass


def _quota_delta() -> dict:
    """The hourly-line counters for this window (also across an hourly reset / a re-import after a redeploy)."""
    try:
        from core.sheets import QUOTA_STATS
        cur = dict(QUOTA_STATS)
    except Exception:  # noqa: BLE001
        cur = {}
    st = _state()
    d = {}
    for k in set(cur) | set(st["qcarry"]):
        v, b = cur.get(k, 0), st["qbase"].get(k, 0)
        d[k] = st["qcarry"].get(k, 0) + (v - b if v >= b else v)
    st["qbase"], st["qcarry"] = cur, {}
    return d


# ------------------------------------------------------------------ the row

def _pairs(d: dict) -> str:
    items = sorted(d.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0]))
    return "; ".join(f"{k} {r}r/{w}w" for k, (r, w) in items) or "-"


def _tabs(d: dict) -> str:
    """'Indent_Lines · main 66r/0w; …' (tab, then its sheet, as the doc's per-tab table)."""
    items = sorted(d.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0]))
    return "; ".join(f"{k.split(':', 1)[1]} · {k.split(':', 1)[0]} {r}r/{w}w" for k, (r, w) in items) or "-"


def memory_mb(path: str = "/proc/self/status") -> tuple:
    """17 Dec (user: why did the app restart?): (memory in use now, the most this server process has used since
    it started), in MB, read from Linux itself (no Google request). If the most used climbs towards Streamlit
    Cloud's limit before a new "App started", the app ran out of memory; if not, it was rebooted. ("", "") when
    the system does not say (e.g. not Linux)."""
    got = {}
    try:
        with open(path) as f:
            for ln in f:
                k, _, v = ln.partition(":")
                if k in ("VmRSS", "VmHWM"):
                    got[k] = round(int(v.split()[0]) / 1024)          # the file gives kB
    except (OSError, ValueError, IndexError):
        pass
    return got.get("VmRSS", ""), got.get("VmHWM", "")


def row(w: dict, end: datetime, app: str, active: int = 0) -> list:
    mins = w["minutes"]
    peak = max(mins.items(), key=lambda kv: (kv[1][0] + kv[1][1], kv[0]), default=("-", [0, 0]))
    q = w.get("q", {})
    main, disp, mapp = q.get("calls", 0), q.get("calls_dispatch", 0), q.get("calls_mapping", 0)
    return [w["start"].strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M"), app,
            _state()["started"].strftime("%Y-%m-%d %H:%M"),
            main, disp, mapp, main + disp + mapp, q.get("retry", 0), q.get("gaveup", 0),
            q.get("mapping_fallback", 0), f"{q.get('down_retry', 0)} / {q.get('down_gaveup', 0)}",
            f"{q.get('net_retry', 0)} / {q.get('net_gaveup', 0)}",
            w["r"], w["w"], w["refused"], peak[0], peak[1][0] + peak[1][1],
            max((v[0] for v in mins.values()), default=0), max((v[1] for v in mins.values()), default=0),
            _pairs(w["sheets"]), _tabs(w["tabs"]), active, *memory_mb()]


def _take() -> dict:
    st = _state()
    with st["lock"]:
        w, st["w"] = st["w"], _new()
        w["q"] = _quota_delta()
    return w


def _give_back(w: dict) -> None:
    """A row that could not be written: its counts join the next window (which then starts earlier)."""
    st = _state()
    with st["lock"]:
        cur = st["w"]
        cur["start"] = min(cur["start"], w["start"])
        for k, v in w.get("q", {}).items():
            st["qcarry"][k] = st["qcarry"].get(k, 0) + v
        for k in ("r", "w", "refused"):
            cur[k] += w[k]
        for part in ("sheets", "tabs", "minutes"):
            for name, (r, wr) in w[part].items():
                v = cur[part].setdefault(name, [0, 0])
                v[0] += r
                v[1] += wr


# ------------------------------------------------------------------ settings + writer

def sheet_id() -> str:
    """Secret `traffic_log_sheet_id`; the live app defaults to the team's log sheet, the trial copy to none."""
    from core import config
    v = config.get("traffic_log_sheet_id", None)
    if v is None:
        return "" if config.trial_copy() else DEFAULT_SHEET
    return str(v or "").strip()


def app_name() -> str:
    from core import config
    return "trial" if config.trial_copy() else "live"


def ensure_head(ws, head: list[str]) -> str:
    """17 Dec: a tab made before new columns were added gets the new headings at its END, once.

    Only when the tab's first row is the start of `head` (so nothing someone changed by hand is touched): the
    missing headings go in the next empty cells of row 1, the tab is widened first if it is too narrow. Rows
    already written stay as they are (blank under the new headings). Returns what was done."""
    have = [str(h).strip() for h in ws.row_values(1)]
    if have == head[:len(have)] and len(have) >= len(head):
        return "ok"
    if not have or have != head[:len(have)]:
        return "left as it is"                     # changed by hand: do not guess
    if getattr(ws, "col_count", len(head)) < len(head):
        ws.add_cols(len(head) - ws.col_count)
    first = len(have) + 1
    ws.update([head[len(have):]], f"{_col(first)}1:{_col(len(head))}1", value_input_option="RAW")
    return f"added {', '.join(head[len(have):])}"


def _col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


class _Writer:
    def __init__(self, client, sid: str):
        self.client, self.sid, self.ws, self.trimmed = client, sid, None, None
        self.pws = None
        self.mws = None

    def _tab(self):
        if self.ws is None:
            ss = self.client.open_by_key(self.sid)
            try:
                ws = ss.worksheet(TAB)
            except Exception:  # noqa: BLE001 - not there yet
                ws = None
            if ws is not None:
                ensure_head(ws, HEAD)          # an error here: nothing kept, tried again next time
                self.ws = ws
                return ws
            self.ws = ss.add_worksheet(TAB, rows=200, cols=len(HEAD))     # first run: make it
            self.ws.append_row(HEAD, value_input_option="RAW")
            self.ws.freeze(rows=1)
        return self.ws

    def flush(self) -> str:
        w = _take()
        try:
            from core import page_timing as pt
            active = pt.take_active()
        except Exception:  # noqa: BLE001
            pt, active = None, set()
        try:
            self._tab().append_row(row(w, _now(), app_name(), len(active)), value_input_option="RAW")
        except Exception as e:  # noqa: BLE001
            _give_back(w)
            if pt is not None:
                pt.give_back_active(active)
            self.ws = None
            return f"not written ({type(e).__name__}); carried to the next row"
        self._trim()
        return "written" + self._pages() + self._memory()

    def _memory(self) -> str:
        """22 Dec: one row on what holds the app's memory (core/memory_probe.py), tab Memory_Detail; made on first
        use. A row that cannot be written is dropped (the next one is measured afresh in 10 minutes)."""
        try:
            from core import memory_probe as mp
            r = mp.row(_now(), app_name(), _state()["started"].strftime("%Y-%m-%d %H:%M"))
            if getattr(self, "mws", None) is None:
                ss = self.client.open_by_key(self.sid)
                try:
                    ws = ss.worksheet(mp.TAB)
                except Exception:  # noqa: BLE001 - not there yet
                    ws = ss.add_worksheet(mp.TAB, rows=200, cols=len(mp.HEAD))
                    ws.append_row(mp.HEAD, value_input_option="RAW")
                    ws.freeze(rows=1)
                else:
                    ensure_head(ws, mp.HEAD)
                self.mws = ws
            self.mws.append_row(r, value_input_option="RAW")
        except Exception as e:  # noqa: BLE001 - measurement never stops the log
            self.mws = None
            return f"; memory not written ({type(e).__name__})"
        return ""

    def _page_tab(self):
        """17 Dec: the Page_Timing tab of the same sheet (core/page_timing.py); made on first use."""
        from core import page_timing as pt
        if self.pws is None:
            ss = self.client.open_by_key(self.sid)
            try:
                ws = ss.worksheet(pt.TAB)
            except Exception:  # noqa: BLE001 - not there yet
                ws = None
            if ws is not None:
                ensure_head(ws, pt.HEAD)          # an error here: nothing kept, tried again next time
                self.pws = ws
                return ws
            self.pws = ss.add_worksheet(pt.TAB, rows=500, cols=len(pt.HEAD))     # first run: make it
            self.pws.append_row(pt.HEAD, value_input_option="RAW")
            self.pws.freeze(rows=1)
        return self.pws

    def _pages(self) -> str:
        """One row per page opened in these 10 minutes, all in ONE append; kept for the next row on an error."""
        try:
            from core import page_timing as pt
        except Exception:  # noqa: BLE001
            return ""
        w = pt.take()
        out = pt.rows(w, _now(), app_name())
        if not out:
            return ""
        try:
            self._page_tab().append_rows(out, value_input_option="RAW")
        except Exception as e:  # noqa: BLE001
            pt.give_back(w)
            self.pws = None
            return f"; pages not written ({type(e).__name__})"
        return f"; {len(out)} page rows"

    def _trim(self) -> None:
        today = _now().date()
        if self.trimmed == today:
            return
        self.trimmed = today
        try:
            col = self.ws.col_values(1)[1:]
            cut = (_now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
            old = sum(1 for v in col if str(v)[:10] < cut)
            if old:
                self.ws.delete_rows(2, old + 1)
        except Exception:  # noqa: BLE001
            pass


def seconds_to_next(now: datetime | None = None) -> float:
    now = now or _now()
    nxt = now.replace(second=0, microsecond=0) + timedelta(minutes=EVERY_MIN - now.minute % EVERY_MIN)
    return max(1.0, (nxt - now).total_seconds())


def start(backend) -> bool:
    """Once per server process: the 10-minute writer thread (Google back end + a log sheet set only)."""
    st = _state()
    if st["thread"]:
        return True
    client = getattr(backend, "client", None)
    sid = sheet_id()
    if client is None or not sid:
        return False
    st["thread"] = True
    wr = _Writer(client, sid)

    def loop():
        while True:
            time.sleep(seconds_to_next())
            try:
                from core import traffic_log as tl      # the current code, also after a redeploy
                tl._Writer.flush(wr)
            except Exception:  # noqa: BLE001
                pass

    threading.Thread(target=loop, name="traffic-log", daemon=True).start()
    return True
