"""16 Dec: the 10-minute Traffic_Log (core/traffic_log.py)."""
from __future__ import annotations

from datetime import datetime

from core import sheet_registry as reg
from core import sheets
from core import traffic_log as tl

MAIN = reg.SHEETS["main"][0]
BASE = f"https://sheets.googleapis.com/v4/spreadsheets/{MAIN}"


def _fresh():
    st = tl._state()
    st["w"] = tl._new(datetime(2026, 12, 16, 19, 40, tzinfo=tl.IST))
    return st


def test_tab_of_reads_the_tab_from_each_kind_of_request():
    assert tl.tab_of(f"{BASE}/values/%27Indent_Lines%27%21A1%3AZ") == "Indent_Lines"
    assert tl.tab_of(f"{BASE}/values/Access!A:H:append") == "Access"
    assert tl.tab_of(f"{BASE}/values:batchGet", {"ranges": ["'All Cux City'!A:E"]}) == "All Cux City"
    assert tl.tab_of(f"{BASE}/values:batchUpdate", None, {"data": [{"range": "PO_Freeze!A2"}]}) == "PO_Freeze"
    assert tl.tab_of(BASE) == "(sheet info)"
    assert tl.tab_of(f"{BASE}:batchUpdate") == "(changes)"


def test_note_and_row():
    _fresh()
    tl.note("main", "GET", f"{BASE}/values/Indent_Lines!A:Z")
    tl.note("main", "GET", f"{BASE}/values/Indent_Lines!A:Z", status=429)
    tl.note("main", "POST", f"{BASE}/values/Access!A1:append")
    tl.note("ops_blr", "PUT", "https://x/spreadsheets/abc/values/Auto!A1")
    r = tl.row(tl._take(), datetime(2026, 12, 16, 19, 50, tzinfo=tl.IST), "live")
    head = dict(zip(tl.HEAD, r))
    assert head["Window start (IST)"] == "2026-12-16 19:40" and head["Window end (IST)"] == "2026-12-16 19:50"
    assert (head["All reads"], head["All writes"], head["Refused by Google (429)"]) == (2, 2, 1)
    assert head["Requests in peak minute"] == 4 and head["Peak reads/min"] == 2 and head["Peak writes/min"] == 2
    assert head["Per sheet"] == "main 2r/1w; ops_blr 0r/1w"
    assert head["Per tab"].startswith("Indent_Lines · main 2r/0w")
    assert len(r) == len(tl.HEAD)


def test_a_failed_write_is_carried_to_the_next_row():
    _fresh()["w"]["start"] = datetime(2020, 1, 1, 19, 40, tzinfo=tl.IST)
    tl.note("main", "GET", f"{BASE}/values/New!A:Z")

    class Bad:
        def open_by_key(self, sid):
            raise RuntimeError("429")
    w = tl._Writer(Bad(), "x")
    assert w.flush().startswith("not written")
    tl.note("main", "GET", f"{BASE}/values/New!A:Z")
    took = tl._take()
    assert took["r"] == 2 and took["start"].year == 2020          # the window starts where the lost row began


def test_writer_makes_the_tab_once_then_appends_rows():
    _fresh()

    class WS:
        def __init__(self):
            self.rows = []

        def append_row(self, r, value_input_option=None):
            self.rows.append(r)

        def freeze(self, rows):
            pass

        def col_values(self, n):
            return [x[0] for x in self.rows]

        def delete_rows(self, a, b):
            pass

    class SS:
        def __init__(self):
            self.tabs = {}

        def worksheet(self, name):
            return self.tabs[name]

        def add_worksheet(self, name, rows, cols):
            assert name not in self.tabs
            self.tabs[name] = WS()
            return self.tabs[name]

    ss = SS()

    class C:
        def open_by_key(self, sid):
            return ss
    w = tl._Writer(C(), "x")
    tl.note("main", "GET", f"{BASE}/values/New!A:Z")
    assert w.flush() == "written" and w.flush() == "written"
    rows = ss.tabs[tl.TAB].rows
    assert rows[0] == tl.HEAD and len(rows) == 3 and rows[1][tl.HEAD.index("All reads")] == 1
    from core import memory_probe as mp
    mem = ss.tabs[mp.TAB].rows                 # 22 Dec: its own tab, one row per run
    assert mem[0] == mp.HEAD and len(mem) == 3 and all(len(r) == len(mp.HEAD) for r in mem)


def test_requests_through_gspread_reach_the_log_with_their_answer_code():
    _fresh()
    from gspread.exceptions import APIError
    from gspread.http_client import HTTPClient

    class R:
        def __init__(self, code):
            self.status_code, self.ok = code, code < 400
            self.text = "{}"

        def json(self):
            return {"error": {"code": self.status_code, "message": "x", "status": "x"}}

    class S:
        def __init__(self, code):
            self.code = code

        def request(self, **kw):
            return R(self.code)
    c = HTTPClient.__new__(HTTPClient)
    c.session, c.timeout = S(200), None
    c.request("get", f"{BASE}/values/Access!A:H")
    c.session = S(429)
    try:
        c.request("get", f"{BASE}/values/Access!A:H")
    except APIError:
        pass
    took = tl._take()
    assert took["r"] == 2 and took["refused"] == 1 and took["tabs"]["main:Access"] == [2, 0]
    sheets.SHEET_STATS.clear()


def test_next_flush_is_on_the_ten_minute_mark():
    assert tl.seconds_to_next(datetime(2026, 12, 16, 19, 43, 30, tzinfo=tl.IST)) == 390
    assert tl.seconds_to_next(datetime(2026, 12, 16, 19, 50, 0, tzinfo=tl.IST)) == 600


def test_trial_writes_nothing_unless_told(monkeypatch):
    from core import config
    monkeypatch.setattr(config, "get", lambda k, d=None: d)
    monkeypatch.setattr(config, "trial_copy", lambda: True)
    assert tl.sheet_id() == ""
    monkeypatch.setattr(config, "trial_copy", lambda: False)
    assert tl.sheet_id() == tl.DEFAULT_SHEET


def test_run_log_columns_survive_the_hourly_reset(monkeypatch):
    """The doc's Run-log columns per window, though the hourly report sets the counters back to 0."""
    _fresh()
    st = tl._state()
    st["qbase"], st["qcarry"] = dict(sheets.QUOTA_STATS), {}
    for k in sheets.QUOTA_STATS:
        sheets.QUOTA_STATS[k] = 0
    st["qbase"] = dict(sheets.QUOTA_STATS)
    sheets.QUOTA_STATS.update(calls=30, calls_dispatch=5, gaveup=2)
    sheets.quota_report()                                  # the hourly line: back to 0, counts kept here
    sheets.QUOTA_STATS.update(calls=10, calls_mapping=4, retry=3, down_retry=1)
    head = dict(zip(tl.HEAD, tl.row(tl._take(), datetime(2026, 12, 16, 19, 50, tzinfo=tl.IST), "live")))
    assert (head["Main requests"], head["Dispatch requests"], head["Mapping requests"], head["Total"]) == (40, 5, 4, 49)
    assert (head["429 retries"], head["429 gave up"], head["Outage retry / gave up"]) == (3, 2, "1 / 0")
    sheets.QUOTA_STATS.update(calls=12)                     # the next window: only what came after
    head = dict(zip(tl.HEAD, tl.row(tl._take(), datetime(2026, 12, 16, 20, 0, tzinfo=tl.IST), "live")))
    assert head["Main requests"] == 2 and head["Total"] == 2
    for k in sheets.QUOTA_STATS:
        sheets.QUOTA_STATS[k] = 0
