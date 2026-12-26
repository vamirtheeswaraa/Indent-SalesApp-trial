"""24 Dec: which specs are highlighted, and where a missed count goes in the mapping's Parent tab."""
import pandas as pd
import pytest

from core import mapping_sheet as ms
from core import spec_read as sr


def _tab():
    return pd.DataFrame([["Avocado", "Hass", "Kenya", "12c, 14c", "4 kg"], ["Avocado", "Hass", "Kenya", "60c, 65c", "10 kg"]],
                        columns=["Parent SKU", "Variety", "Origin", "Spec", "Origin Lot"])


def test_row_needs_the_same_box_weight():
    assert ms.spec_row(_tab(), "avocado", "Hass", "kenya", 10.0) == 1
    assert ms.spec_row(_tab(), "Avocado", "Hass", "Kenya", 6.0) is None
    assert ms.spec_row(_tab(), "Avocado", "Hass", "Tanzania", 4.0) is None


@pytest.mark.parametrize("now,label,after", [("72c, 80c, 88c", "105C", "72c, 80c, 88c, 105c"), ("90c, 100c", "88C", "88c, 90c, 100c"),
                                              ("72C, 80c", "72C", "72C, 80c"), ("20c, 22c", "21C, 23C", "20c, 21c, 22c, 23c"), ("", "65mm", "65mm")])
def test_with_spec(now, label, after):
    assert ms.with_spec(now, label) == after


def test_to_check(monkeypatch):
    monkeypatch.setattr(sr, "mapped_counts", lambda p: {"20", "22"} if p == "Avocado" else set())
    assert sr.to_check("22C / semi ripe", "Avocado") == ("", [])
    assert sr.to_check("200-250 gms", "Avocado") == ("Only grams typed, no spec", [])
    assert sr.to_check("21", "Avocado")[1] == ["21C"]
    assert sr.to_check("double gold", "Longan") == ("", [])
    monkeypatch.setattr(sr, "mapped_counts", lambda p: {"20", "22"})
    assert sr.to_check("Green grapes", "Grapes") == ("", [])


def test_trial_never_writes_to_the_mapping_sheet(monkeypatch):
    """The trial keeps its added specs in its own tab and shows them on top of the team's Parent tab."""
    from core import config, sheets, store_settings
    monkeypatch.setattr(config, "trial_copy", lambda: True)
    monkeypatch.setattr(ms, "_read", lambda tab: _tab())
    monkeypatch.setattr(sheets, "get_backend", lambda: None)
    monkeypatch.setattr(store_settings, "_read", lambda b, t: pd.DataFrame([
        {"Parent SKU": "Avocado", "Variety": "Hass", "Origin": "Kenya", "Spec": "21C", "Origin Lot": "4 kg"},
        {"Parent SKU": "Avocado", "Variety": "Hass", "Origin": "Peru", "Spec": "30C", "Origin Lot": "4 kg"}]))
    df = ms.raw_parent()
    assert list(df["Spec"]) == ["12c, 14c, 21c", "60c, 65c", "30c"] and df["Origin"].iloc[2] == "Peru"
    ms.add_spec("Avocado", "21C", [{"variety": "Hass", "origin": "Kenya", "kg": 4.0}])     # no Google call at all
