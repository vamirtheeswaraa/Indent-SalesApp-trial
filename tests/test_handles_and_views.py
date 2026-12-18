"""17 Dec: kept sheet handles (core/handles.py) and the once-a-minute view rebuild (core/sheet_views.py)."""
from __future__ import annotations

import threading
import time

import pandas as pd
import pytest

from core import handles


@pytest.fixture(autouse=True)
def _clean():
    handles.drop()
    yield
    handles.drop()


class Quota(Exception):
    class response:
        status_code = 429


# ------------------------------------------------------------------ handle cache

def test_handle_is_reused():
    opened = []

    def resolve():
        opened.append(1)
        return f"ws{len(opened)}"
    assert [handles.run("k", resolve, lambda ws: ws) for _ in range(5)] == ["ws1"] * 5
    assert len(opened) == 1


def test_error_with_a_kept_handle_resolves_again_and_retries_once():
    opened, calls = [], []

    def resolve():
        opened.append(1)
        return f"ws{len(opened)}"

    def fn(ws):
        calls.append(ws)
        if ws == "ws1" and len(calls) > 1:       # e.g. the tab was renamed after ws1 was kept
            raise RuntimeError("Unable to parse range")
        return ws
    assert handles.run("k", resolve, fn) == "ws1"
    assert handles.run("k", resolve, fn) == "ws2"      # failed with the kept one, opened afresh, done
    assert calls == ["ws1", "ws1", "ws2"] and len(opened) == 2


def test_a_real_failure_still_surfaces():
    """Tab deleted / access lost: opening afresh fails too, and that error is what the caller gets."""
    state = {"gone": False}

    def resolve():
        if state["gone"]:
            raise PermissionError("403: the caller does not have permission")
        return "ws"

    def fn(ws):
        if state["gone"]:
            raise RuntimeError("404")
        return "rows"
    assert handles.run("k", resolve, fn) == "rows"
    state["gone"] = True
    with pytest.raises(PermissionError):
        handles.run("k", resolve, fn)
    with pytest.raises(PermissionError):                 # and stays failing: nothing wrong was kept
        handles.run("k", resolve, fn)


def test_fresh_handle_error_is_not_retried_and_quota_is_not_retried():
    calls = []

    def fn(ws):
        calls.append(ws)
        raise RuntimeError("boom")
    with pytest.raises(RuntimeError):
        handles.run("a", lambda: "ws", fn)
    assert calls == ["ws"]                               # fresh handle: one try only

    handles.run("b", lambda: "ws", lambda ws: ws)        # keep a handle
    calls.clear()

    def busy(ws):
        calls.append(ws)
        raise Quota()
    with pytest.raises(Quota):
        handles.run("b", lambda: "ws2", busy)
    assert calls == ["ws"] and handles.get("b", lambda: "never")[0] == "ws"   # no extra request, handle kept


def test_handle_expires_after_ttl(monkeypatch):
    n = []
    handles.run("k", lambda: n.append(1) or "a", lambda ws: ws)
    monkeypatch.setattr(handles, "TTL", 0)
    handles.run("k", lambda: n.append(1) or "b", lambda ws: ws)
    assert len(n) == 2


def test_new_mapping_opens_the_sheet_once_and_falls_back_on_a_renamed_tab(monkeypatch):
    from core import mapping_sheet, sheets

    class WS:
        def __init__(self, tab):
            self.tab = tab

        def get_all_values(self):
            if state["renamed"]:
                raise RuntimeError("Unable to parse range")
            return [["City", "Customer"], ["PTP Bangalore", "Zepto"]]

    class SS:
        def worksheet(self, tab):
            if state["renamed"]:
                raise LookupError(tab)                   # gspread: WorksheetNotFound
            return WS(tab)

    class Client:
        def open_by_key(self, sid):
            state["opens"] += 1
            return SS()

    class B:
        client = Client()
    state = {"opens": 0, "renamed": False}
    monkeypatch.setattr(sheets, "get_backend", lambda: B())
    for _ in range(4):
        df = mapping_sheet._read("Combination 1")
        assert list(df.iloc[0]) == ["PTP Bangalore", "Zepto"]
    assert state["opens"] == 1                           # was 4 opens + 4 tab lookups
    state["renamed"] = True
    assert mapping_sheet._read("Combination 1").empty   # the old masters' fallback, as before (and logged)


def test_dispatch_sync_keeps_the_tab_handle(monkeypatch):
    from core import dispatch_sync as ds
    opens = []

    class WS:
        row_count = 1000

        def get(self, rng, **kw):
            return [["Date"]] if rng == "A1:N1" else []

    monkeypatch.setattr(ds, "_worksheet", lambda client, tgt: opens.append(1) or WS())
    monkeypatch.setattr(ds, "build", lambda *a, **k: [])
    monkeypatch.setattr(ds, "write", lambda ws, p, fac: 0)
    import datetime as dt
    tgt = {"id": "X", "gid": 1, "tab": "T", "cities": ["PTP Bangalore"], "from": "2026-12-01"}
    client = object()                                    # the app's one Google client (kept per process)
    for _ in range(3):
        assert ds._sync_one(client, tgt, pd.DataFrame(), None, dt.date(2026, 12, 17)) == "up to date"
    assert len(opens) == 1


# ------------------------------------------------------------------ once-a-minute rebuild

class GoogleBackend:            # sheet_views treats a back end of this class name as the real (background) one
    pass


def test_rapid_saves_make_one_rebuild_with_the_final_state(monkeypatch):
    from core import dispatch_sync, indents, sheet_views as sv
    data = {"saved": 0}
    seen, at = [], []
    done = threading.Event()

    def refresh(b):
        seen.append(data["saved"])
        at.append(time.monotonic())
        done.set()
    monkeypatch.setattr(sv, "refresh", refresh)
    monkeypatch.setattr(dispatch_sync, "sync", lambda b: None)
    monkeypatch.setattr(indents, "get_backend", lambda: GoogleBackend())
    monkeypatch.setattr(sv, "SETTLE", 0.1)
    monkeypatch.setattr(sv, "MIN_GAP", 0.6)
    sv._st.update(pending=False, since=0.0, running=False, last=-1e9)

    for _ in range(20):                                  # 20 saves in quick succession
        data["saved"] += 1
        sv.refresh_soon()
    assert done.wait(2)
    time.sleep(0.3)
    assert seen == [20]                                  # one rebuild, and it saw the last save

    done.clear()
    for _ in range(5):                                   # more saves right after: wait for the minute mark
        data["saved"] += 1
        sv.refresh_soon()
    assert done.wait(3)
    time.sleep(0.2)
    assert seen == [20, 25] and at[1] - at[0] >= 0.6     # the last change is in; never sooner than MIN_GAP
    deadline = time.monotonic() + 2
    while sv._st["running"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not sv._st["running"] and not sv._st["pending"]


def test_local_backend_still_rebuilds_at_once(monkeypatch):
    from core import indents, sheet_views as sv
    seen = []
    monkeypatch.setattr(sv, "refresh", lambda b: seen.append(1))
    monkeypatch.setattr(indents, "get_backend", lambda: object())
    sv.refresh_soon()
    sv.refresh_soon()
    assert seen == [1, 1]
