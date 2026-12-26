"""22 Dec (user): Shine Muscat was counted as Red Globe on the Production estimate (Grapes are not asked for a
variety on the indent, so every grape line took the Parent tab's first grade)."""
import pandas as pd

from core import mapping_sheet as ms

PARENT = pd.DataFrame({"parent": ["Grapes"] * 5 + ["Kiwi", "Kiwi", "Apple"],
                       "grade": ["Red Globe", "Red Globe", "Shine Muscat", "Crimson Red", "Black", "Green", "Gold",
                                 "Gala"]})


def test_grape_grade_from_name_remark_or_new_tab():
    h = lambda name, rem="", nt="": ms.grade_hint(PARENT, "Grapes", name, rem, nt)  # noqa: E731
    assert h("250gm - Shine Muscat Green Grapes") == "Shine Muscat"
    assert h("200gm - Grapes Green") == "Shine Muscat"
    assert h("250gm - Premium Seedless Grapes - 250g pack", "Green grapes") == "Shine Muscat"
    assert h("200gm - Red-Globe Grapes") == "Red Globe" and h("1Kg - Grapes Red (Globe) Imported") == "Red Globe"
    assert h("250gm - x", "", "Shine Muscat") == "Shine Muscat"
    assert h("250gm - x") == ""                       # nothing said: first grade, as before
    assert ms.grade_hint(PARENT, "Apple", "1Pc - Apple", "", "") == ""


def test_options_follow_the_hint():
    pdf = pd.DataFrame({"parent": ["Grapes", "Grapes"], "grade": ["Red Globe", "Shine Muscat"],
                        "country": ["China", "China"], "spec": ["22mm+", "24mm+"], "lot": ["6.5 kg", "5 kg"],
                        "box_kg": [6.5, 5.0]})
    combos = pd.DataFrame(columns=["city", "customer", "sku", "our", "parent", "cust_variety", "cust_spec",
                                   "country", "grade", "spec", "lot", "box_kg"])
    v = ms.grade_hint(pdf, "Grapes", "250gm - Shine Muscat Green Grapes")
    o = ms.options(combos, pdf, "PTP Delhi", "Zomato", "250gm - Shine Muscat Green Grapes", "Grapes", v)
    assert [x["grade"] for x in o.values()] == ["Shine Muscat"] and next(iter(o.values()))["box_kg"] == 5.0
