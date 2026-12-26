"""26 Dec (user): from 8 PM a new indent opens on tomorrow; today can still be picked until 11 PM."""
from datetime import datetime

from core import config, indents


def _at(monkeypatch, h, m=0):
    now = config.now_ist().replace(year=2026, month=12, day=26, hour=h, minute=m, second=0)
    assert isinstance(now, datetime)
    monkeypatch.setattr(config, "now_ist", lambda: now)


def test_default_day_by_the_clock(monkeypatch):
    days = ["2026-12-26", "2026-12-27", "2026-12-28"]
    for h, m, want in ((9, 0, 0), (19, 59, 0), (20, 0, 1), (22, 59, 1)):
        _at(monkeypatch, h, m)
        assert indents.default_day(days) == days[want]
        assert indents.date_allowed(days[0])          # today still open
    _at(monkeypatch, 23, 5)
    assert not indents.date_allowed(days[0]) and indents.default_day(days[1:]) == days[1]
    _at(monkeypatch, 0, 30)                           # after midnight: the new day itself
    assert indents.default_day(days) == days[0]


def _page():
    import streamlit as st

    from core import masters
    from pages_src import delivery, state
    delivery.render(masters.load_masters())
    st.text("DAY=" + state.header().delivery_date)


def _day(at):
    return next(t.value for t in at.text if t.value.startswith("DAY="))[4:]


def test_the_page_opens_on_tomorrow_and_today_can_be_picked(monkeypatch):
    from streamlit.testing.v1 import AppTest
    _at(monkeypatch, 19, 50)
    at = AppTest.from_function(_page, default_timeout=60).run()
    assert not at.exception and _day(at) == "2026-12-26"
    _at(monkeypatch, 20, 5)                           # left open over 8 PM, nothing chosen yet
    at.run()
    assert not at.exception and _day(at) == "2026-12-27"
    box = next(b for b in at.button_group if any("26 Dec" in str(o) for o in b.options))
    box.set_value("2026-12-26").run()               # the user wants today: it stays, with a clear note
    assert not at.exception and _day(at) == "2026-12-26"
    assert any("today" in w.value for w in at.warning)
    at.run()
    assert _day(at) == "2026-12-26"


def test_a_draft_from_the_day_opens_on_tomorrow_in_the_evening(monkeypatch):
    from streamlit.testing.v1 import AppTest

    def page():
        import streamlit as st

        from core import masters
        from pages_src import delivery, state
        if "seeded" not in st.session_state:          # a saved draft: a day, no store yet
            st.session_state["seeded"] = True
            state.set_header_field("delivery_date", "2026-12-26")
        delivery.render(masters.load_masters())
        st.text("DAY=" + state.header().delivery_date)
    _at(monkeypatch, 20, 30)
    at = AppTest.from_function(page, default_timeout=60).run()
    assert not at.exception and _day(at) == "2026-12-27"
