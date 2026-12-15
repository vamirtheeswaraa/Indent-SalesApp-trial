"""15 Dec: the trial's hourly copy of the live data (core/trial_mirror.plan)."""
from core.trial_mirror import SKIP, plan


def test_plan_adds_grows_and_skips():
    data = {"A": [["a", "b"], ["1", "2"]] * 4, "B": [["h"]], "Access": [["x"]]}
    add, grow, fill = plan(["A", "Access", "B", "C"], {"A": (5, 3), "C": (100, 26)}, data)
    assert add == {"B": (21, 3)}              # new tab in the trial sheet
    assert grow == {"A": (8, 3)}              # trial grid too small for the live rows
    assert list(fill) == ["A", "B", "C"]      # an empty live tab empties the trial tab too
    assert "Access" in SKIP and "Access" not in fill
