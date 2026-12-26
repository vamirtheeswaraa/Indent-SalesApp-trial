"""The All dates pill with its calendar (Upload PO, All indents; 22 Dec)."""
from pages_src import datepill


def test_picked_takes_only_a_day_or_all_dates():
    assert datepill.picked({"pick": "2026-12-19"}) == "2026-12-19"
    assert datepill.picked({"pick": datepill.ALL}) == datepill.ALL
    for bad in (None, {}, {"pick": None}, {"pick": "19-12-2026"}, {"pick": "<b>"}):
        assert datepill.picked(bad) == ""


def test_all_dates_is_one_word_everywhere():
    from pages_src import common
    assert common.ALL_DATES == datepill.ALL and f'send("{datepill.ALL}")' in datepill._JS


def _app(every):
    import streamlit as st
    from pages_src import common
    got = common.day_pills("t", ["2026-12-21", "2026-12-22"], default="2026-12-22", bar=every, every=every, keep=True,
                           marks={"2026-12-18": 3})
    st.text(f"day={got}")


def test_date_bar_and_tracker_pill_start_on_the_default_and_follow_a_calendar_day():
    from streamlit.testing.v1 import AppTest
    for every in (True, False):
        at = AppTest.from_function(_app, args=(every,)).run(timeout=20)
        assert not at.exception and at.text[0].value == "day=2026-12-22"
        at.session_state["t_p"], at.session_state["t_far"] = None, "2026-12-18"
        at.run()
        assert not at.exception and at.text[0].value == "day=2026-12-18"
