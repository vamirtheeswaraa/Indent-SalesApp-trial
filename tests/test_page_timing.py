"""17 Dec: page timings, added up in memory and written every 10 minutes to the Page_Timing tab."""
from __future__ import annotations

import threading
from datetime import datetime

import pytest

from core import page_timing as pt
from core import traffic_log as tl


@pytest.fixture(autouse=True)
def _clean():
    pt.take()
    pt._state()["local"].t0 = None
    yield
    pt.take()
    pt._state()["local"].t0 = None


def test_a_page_run_counts_only_its_own_google_time():
    pt.begin()
    pt.add_google(0.3)                    # a request
    pt.add_google(2.0, call=False)        # a wait before a retry ("too many requests")
    seen = []

    def background():                     # e.g. the views rebuild: not part of anyone's page
        pt.add_google(5.0)
        seen.append(getattr(pt._state()["local"], "t0", None))
    t = threading.Thread(target=background)
    t.start()
    t.join()
    pt.end("All indents · /indents")
    p = pt.take()["pages"]["All indents · /indents"]
    assert seen == [None]                 # the background thread is not inside a page run
    assert p["n"] == 1 and p["calls"] == 1
    assert p["g"] == pytest.approx(p["t"])  # 2.3 s noted, capped at the (tiny) real run time: the 5 s never counted


def test_google_time_is_never_more_than_the_run():
    pt.record("Home", 1.0, 7.0, 3)
    assert pt.take()["pages"]["Home"]["g"] == 1.0


def test_outside_a_page_run_nothing_is_counted():
    pt.add_google(1.0)
    pt.end("Home")                         # no begin(): ignored
    assert pt.take()["pages"] == {}


def test_rows_one_per_page_slowest_first():
    pt.record("Home · /home", 1.0, 0.2, 1)
    pt.record("Home · /home", 3.0, 2.0, 3, cut=True)
    pt.record("Dashboard · /dashboard", 4.0, 0.5, 2)
    w = pt.take()
    end = datetime(2026, 12, 17, 9, 10, tzinfo=tl.IST)
    rows = pt.rows(w, end, "live")
    assert [r[3] for r in rows] == ["Dashboard · /dashboard", "Home · /home"]
    home = rows[1]
    d = dict(zip(pt.HEAD, home))
    assert d["Opens"] == 2 and d["Avg seconds"] == 2.0 and d["Slowest seconds"] == 3.0
    assert d["Avg waiting for Google (s)"] == 1.1 and d["Avg app work (s)"] == 0.9
    assert d["Google requests per open"] == 2.0 and d["Cut short (switched page / rerun)"] == 1
    assert d["Window end (IST)"] == "2026-12-17 09:10" and d["App"] == "live"
    assert pt.rows(pt.take(), end, "live") == []          # nothing opened: no rows


def test_rows_not_written_are_kept_for_the_next_window():
    pt.record("Home", 1.0, 0.0, 0)
    w = pt.take()
    pt.record("Home", 3.0, 1.0, 2)
    pt.give_back(w)
    p = pt.take()["pages"]["Home"]
    assert p["n"] == 2 and p["t"] == 4.0 and p["max"] == 3.0 and p["calls"] == 2


def test_the_ten_minute_writer_appends_page_rows_once(monkeypatch):
    appended = {}

    class WS:
        def __init__(self, name):
            self.name = name

        def append_row(self, r, **k):
            appended.setdefault(self.name, []).append(r)

        def append_rows(self, rs, **k):
            appended.setdefault(self.name, []).extend(rs)

        def col_values(self, i):
            return []

        def freeze(self, **k):
            pass

    class SS:
        def worksheet(self, name):
            return WS(name)

    class Client:
        def open_by_key(self, sid):
            return SS()
    monkeypatch.setattr(tl, "app_name", lambda: "live")
    pt.record("Home", 1.5, 0.5, 1)
    pt.record("Dashboard", 2.5, 0.5, 1)
    w = tl._Writer(Client(), "X")
    assert w.flush() == "written; 2 page rows"
    assert len(appended["Traffic_Log"]) == 1 and [r[3] for r in appended["Page_Timing"]] == ["Dashboard", "Home"]
    assert w.flush() == "written"              # no page opened since: no page rows


def test_a_failed_page_write_keeps_the_rows(monkeypatch):
    class WS:
        def append_row(self, r, **k):
            pass

        def append_rows(self, rs, **k):
            raise RuntimeError("429")

        def col_values(self, i):
            return []

    class Client:
        def open_by_key(self, sid):
            class SS:
                def worksheet(self, name):
                    return WS()
            return SS()
    monkeypatch.setattr(tl, "app_name", lambda: "live")
    pt.record("Home", 1.0, 0.0, 0)
    assert tl._Writer(Client(), "X").flush() == "written; pages not written (RuntimeError)"
    assert pt.take()["pages"]["Home"]["n"] == 1


def test_google_requests_and_retry_waits_reach_the_page(monkeypatch):
    from core import sheets
    monkeypatch.setattr(sheets.time, "sleep", lambda s: None)
    pt.begin()
    sheets._wait(4)
    sheets._page_google(0.25, True)
    pt.end("Home")
    p = pt.take()["pages"]["Home"]
    assert p["calls"] == 1 and p["g"] == pytest.approx(min(4.25, p["t"]))
