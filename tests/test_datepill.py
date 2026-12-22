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
