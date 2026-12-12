import pandas as pd

from core import dashboard


def _summ():
    return pd.DataFrame([
        {"indent_id": "IN-1", "status": "Frozen", "delivery_date": "2026-12-10", "city": "PTP Mumbai",
         "customer": "Zepto", "store": "WH1"},
        {"indent_id": "IN-2", "status": "Submitted", "delivery_date": "2026-12-11", "city": "PTP Bangalore",
         "customer": "Zepto", "store": "WH1"},
        {"indent_id": "IN-3", "status": "Frozen", "delivery_date": "2026-12-11", "city": "PTP Bangalore",
         "customer": "Zepto", "store": "WH2"},
        {"indent_id": "IN-4", "status": "Cancelled", "delivery_date": "2026-12-11", "city": "PTP Bangalore",
         "customer": "Amazon", "store": "Main"},
        {"indent_id": "IN-5", "status": "Frozen", "delivery_date": "2026-12-12", "city": "PTP Bangalore",
         "customer": "Amazon", "store": "Main"},
    ])


def _lines():
    return pd.DataFrame([
        {"indent_id": "IN-1", "parent_sku": "Apple", "qty": 10},
        {"indent_id": "IN-2", "parent_sku": "Apple", "qty": 5},
        {"indent_id": "IN-2", "parent_sku": "Kiwi", "qty": 0},
        {"indent_id": "IN-3", "parent_sku": "Avocado", "qty": 7},
    ])


def _po():
    return pd.DataFrame([{"indent_id": "IN-1", "kind": "po"}, {"indent_id": "IN-1", "kind": "po"},
                         {"indent_id": "IN-1", "kind": "end"}, {"indent_id": "IN-3", "kind": "po"}])


def test_range_leaves_out_cancelled_and_other_days():
    rows = dashboard.in_range(_summ(), "2026-12-05", "2026-12-11")
    assert sorted(rows["indent_id"]) == ["IN-1", "IN-2", "IN-3"]


def test_build_totals_split_and_blocks():
    d = dashboard.build(dashboard.in_range(_summ(), "2026-12-05", "2026-12-11"), _lines(), _po())
    assert (d["indents"], d["pos"], d["waiting"]) == (3, 3, 1)
    assert [(c["short"], c["indents"], c["points"]) for c in d["cities"]] == [("BLR", 2, 2), ("MUM", 1, 1)]
    z = d["blocks"][0]
    assert z["customer"] == "Zepto" and z["waiting"] == 1 and z["pos"] == 3
    assert [(c["short"], c["boxes"], c["categories"]) for c in z["cities"]] == [("BLR", 12, 2), ("MUM", 10, 1)]
    assert z["categories"] == 2


def test_short_names_and_order():
    names = ["PTP Coimbatore", "PTP Ahmedabad", "PTP Bangalore", "PTP Goa", "PTP Mumbai"]
    assert [dashboard.short(c) for c in sorted(names, key=dashboard.rank)] == ["BLR", "MUM", "AMD", "CBE", "GOA"]
