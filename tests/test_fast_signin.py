"""18 Dec: sign-in never waits on Google for the masters or the draft."""
import time

import pytest

from core import masters


@pytest.fixture
def counted(monkeypatch):
    calls = {"n": 0}

    def fake_build():
        calls["n"] += 1
        return ({"x": calls["n"]}, "src", None, None)
    monkeypatch.setattr(masters, "_build", fake_build)
    masters.clear_cache()
    yield calls
    masters.clear_cache()


def _wait_idle():
    for _ in range(200):
        if not masters._STORE["busy"]:
            return
        time.sleep(0.01)


def test_first_load_reads_once_then_serves_from_memory(counted):
    a = masters._bundle()
    b = masters._bundle()
    assert counted["n"] == 1 and a is b


def test_old_copy_is_served_at_once_and_refreshed_in_background(counted, monkeypatch):
    old = masters._bundle()
    masters._STORE["at"] -= masters.config.master_cache_seconds() + 1      # now older than the refresh time
    got = masters._bundle()
    assert got is old                                      # nobody waits
    _wait_idle()
    assert counted["n"] == 2 and masters._bundle() is not old


def test_very_old_copy_is_read_while_waiting(counted):
    masters._bundle()
    masters._STORE["at"] -= masters.STALE_LIMIT * masters.config.master_cache_seconds() + 1
    masters._bundle()
    assert counted["n"] == 2 and not masters._STORE["busy"]


def test_clear_cache_makes_the_next_read_fresh(counted):
    masters._bundle()
    masters.clear_cache()
    masters._bundle()
    assert counted["n"] == 2


def test_background_failure_keeps_the_old_copy(counted, monkeypatch):
    old = masters._bundle()

    def boom():
        raise RuntimeError("429")
    monkeypatch.setattr(masters, "_build", boom)
    masters._STORE["at"] -= masters.config.master_cache_seconds() + 1
    assert masters._bundle() is old
    _wait_idle()
    assert masters._bundle() is old and masters._STORE["failed"] > 0


def test_clear_cache_during_refresh_drops_the_late_result(counted):
    gen = masters._STORE["gen"]
    masters.clear_cache()
    masters._refresh(gen)                                  # an old refresh finishing late
    assert masters._STORE["data"] is None


def test_draft_is_restored_on_first_use_not_at_sign_in(monkeypatch):
    import streamlit as st
    from pages_src import state
    seen = []
    monkeypatch.setattr(state, "restore_from_sheet", lambda e: seen.append(e))
    st.session_state.clear()
    state.restore_later("a@x.com")
    assert seen == []
    state.get()
    state.get()
    assert seen == ["a@x.com"]


def test_start_new_drops_a_pending_draft(monkeypatch):
    import streamlit as st
    from pages_src import state
    seen = []
    monkeypatch.setattr(state, "restore_from_sheet", lambda e: seen.append(e))
    st.session_state.clear()
    state.restore_later("a@x.com")
    state.start_new()
    state.get()
    assert seen == []
