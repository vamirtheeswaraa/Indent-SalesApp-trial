"""24 Dec (user): counts, weights and notes typed in the spec box are told apart by the unit; nothing is guessed."""
import pytest

from core import preprod, spec_read

AVO, APPLE = {"18", "20", "22", "24"}, {"100", "110", "113", "120", "200"}


@pytest.mark.parametrize("text, mapped, parent, counts, weights, unclear", [
    ("100c 150g", APPLE, "Apple", ["100"], ["150 g"], []),
    ("110/113/120", APPLE, "Apple", ["110", "113", "120"], [], []),
    ("110-113-120", APPLE, "Apple", ["110", "113", "120"], [], []),
    ("110/113/120 280-330g", APPLE, "Apple", ["110", "113", "120"], ["280-330 g"], []),
    ("110/113/250g", APPLE, "Apple", ["110", "113"], ["250 g"], []),
    ("200 to 250gms per punnet", APPLE, "Mandarin", [], ["200-250 g"], []),
    ("280 - 330 GRMS", APPLE, "Apple", [], ["280-330 g"], []),
    ("130+ grams", APPLE, "Apple", [], ["130+ g"], []),
    ("55c/240grms CHINA", {"55"}, "Mandarin", ["55"], ["240 g"], []),
    ("22c / semi ripe", AVO, "Avocado", ["22"], [], []),
    ("24TO20COUNTS", AVO, "Avocado", ["24", "20"], [], []),
    ("21", AVO, "Avocado", [], [], ["21"]),                  # no unit, not mapped: not used
    ("12o0", APPLE, "Apple", [], [], ["12o0"]),
    ("125 Counts . 240 Box", {"125"}, "Apple", ["125"], [], []),
    ("55/60/with brix 14+", {"55", "60"}, "Mandarin", ["55", "60"], [], []),
    ("", AVO, "Avocado", [], [], []),
])
def test_read(text, mapped, parent, counts, weights, unclear):
    r = spec_read.read(text, mapped, parent)
    assert (r.counts, r.weights, r.unclear) == (counts, weights, unclear)


def test_typed_with_a_unit_is_used_even_when_not_mapped():
    r = spec_read.read("105C SA ORANGE", {"72", "88"}, "Orange")
    assert r.counts == ["105"] and r.unmapped == ["105C"] and not r.unclear and r.note == "SA ORANGE"


def test_sizes_and_note():
    r = spec_read.read("16mm / premium", {"14", "16"}, "Blueberry")
    assert r.labels == ["16mm"] and r.note == "premium"


def test_a_fruit_without_mapping_takes_every_plain_number():
    assert spec_read.read("30/40", set(), "Plum").counts == ["30", "40"]


def test_estimate_does_not_use_grams(monkeypatch):
    monkeypatch.setattr(spec_read, "mapped_counts", lambda p: AVO)
    opts = {"Tanzania": {"spec": ["18C", "20C"], "box_kg": 4}}
    assert preprod.with_remark(opts, "160 to 200gms per pc", "pcs", True, False, "Avocado") == opts
    assert preprod.typed_counts("21", parent="Avocado") == []
    assert preprod.typed_counts("22", parent="Avocado") == ["22"]
