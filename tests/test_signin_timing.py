"""18 Dec: the sign-in is timed in Page_Timing (core/page_timing.py)."""
import time

import pytest

from core import page_timing as pt


@pytest.fixture
def fresh(monkeypatch):
    st = pt._state()
    st["pages"].clear()
    st["proc_start"] = time.time() - 3600          # not just after a restart
    monkeypatch.setattr(pt, "_now", lambda: __import__("datetime").datetime(2026, 12, 18, 9, 0))
    yield st
    st["pages"].clear()


def test_steps_and_saved_sign_in_total(fresh):
    ss = {}
    pt.begin(); pt.signin_arrived(ss); pt.add_google(0.5); pt.signin_step(ss, "waiting for the browser")
    pt.begin(); pt.add_google(2.0); pt.add_google(1.0); pt.signin_step(ss, "saved sign-in checked", cut=True)
    pt.begin(); pt.add_google(0.25)
    got = pt.end("Dashboard · /dashboard")
    pt.signin_first_page(ss, got[1], got[2])
    pages = fresh["pages"]
    assert pages["Sign-in · waiting for the browser"]["n"] == 1
    assert pages["Sign-in · saved sign-in checked"]["cut"] == 1
    tot = pages["Sign-in · saved sign-in, until first page"]
    assert tot["n"] == 1 and tot["calls"] == 4 and abs(tot["g"] - min(3.75, tot["t"])) < 1e-6
    assert "_pt_t0" not in ss and "_pt_signin" not in ss


def test_pin_total_starts_at_the_pin(fresh):
    ss = {}
    pt.begin(); pt.signin_arrived(ss); pt.signin_step(ss, "form shown")
    ss["_pt_t0"] -= 60                                # a minute spent typing the PIN
    pt.begin(); pt.signin_step(ss, "PIN checked", cut=True); pt.signin_pin_ok(ss)
    pt.begin(); got = pt.end("Home · /home"); pt.signin_first_page(ss, got[1], got[2])
    tot = fresh["pages"]["Sign-in · after PIN, until first page"]
    assert tot["t"] < 5                               # typing time is not counted
    assert "Sign-in · saved sign-in, until first page" not in fresh["pages"]


def test_just_after_restart_is_labelled(fresh):
    fresh["proc_start"] = time.time()
    ss = {}
    pt.begin(); pt.signin_arrived(ss); pt.signin_step(ss, "waiting for the browser")
    assert "Sign-in · waiting for the browser (just after restart)" in fresh["pages"]


def test_no_clock_no_total(fresh):
    ss = {}
    pt.begin(); got = pt.end("Home · /home"); pt.signin_first_page(ss, got[1], got[2])
    assert not any(k.startswith("Sign-in") for k in fresh["pages"])
