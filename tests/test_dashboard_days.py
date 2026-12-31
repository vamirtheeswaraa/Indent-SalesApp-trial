"""15 Dec (user): Dashboard day buttons T-3 ... Tomorrow, opens on Today, PTP Bangalore first."""
from datetime import date

from pages_src import dashboard as d

T = date(2026, 12, 15)


def test_day_buttons():
    assert [d.day_of(k, T) for k in d.DAYS] == [date(2026, 12, n) for n in (12, 13, 14, 15, 16)]
    assert d.day_of(None, T) is None


def test_label_follows_dates():
    assert d.label_of(T, T, T) == "Today"
    assert d.label_of(date(2026, 12, 12), date(2026, 12, 12), T) == "T-3"
    assert d.label_of(date(2026, 12, 12), date(2026, 12, 14), T) is None      # a range: no button
    assert d.label_of(date(2026, 12, 1), date(2026, 12, 1), T) is None        # outside the buttons


def test_default_city():
    assert d.default_city(["PTP Mumbai", "PTP Bangalore"]) == "PTP Bangalore"
    assert d.default_city(["PTP Mumbai", "PTP Chennai"]) == "PTP Mumbai"
    assert d.default_city([]) is None
