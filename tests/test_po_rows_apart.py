"""2 Dec: items that are on a PO but not on the indent are one row per PO (never clubbed, even with the
same name), with the PO number and time in the app, and their Parent SKU / lot from the master."""
import json

import pandas as pd

from core import dispatch_sync as ds
from core import indents, production_calc as pc


def _po(rows):
    return pd.DataFrame([{"indent_id": "IN-1", "version": 1, "po_customer": "Swiggy", "kind": "po",
                          "po_number": n, "confirmed_at": at, "po_qty_json": json.dumps(q)} for n, at, q in rows])


def test_po_parts_one_per_po_for_multi_po_customers():
    po = _po([("MBF-1", "2026-12-02T10:42:00+05:30", {"1Kg - Gala": 100}),
              ("MBF-2", "2026-12-02T13:15:00+05:30", {"1Kg - Gala": 50})])
    parts = indents.po_parts(po, "IN-1")
    assert [(p["number"], p["qty"]) for p in parts] == [("MBF-1", {"1Kg - Gala": 100.0}),
                                                        ("MBF-2", {"1Kg - Gala": 50.0})]


def test_with_po_keeps_each_po_row_apart_with_its_details():
    bat = pc.batching(pd.DataFrame(), None)
    extras = [{"City": "PTP Bangalore", "Customer": "Swiggy", "Delivery point": "Swiggy WH2",
               "Customer SKU Name": "1Kg - Gala", "PO qty": q, "Parent SKU": "Apple", "Lot": "Kg",
               "Lot Size": "1 Kg", "PO no": n, "PO time": t} for n, t, q in
              (("MBF-1", "02 Dec, 10:42 AM", 100), ("MBF-2", "02 Dec, 01:15 PM", 50))]
    v = pc.with_po(bat, {}, set(), extras)
    assert len(v) == 2 and list(v["PO qty"]) == [100, 50]
    assert list(v["PO no"]) == ["MBF-1", "MBF-2"] and set(v["Parent SKU"]) == {"Apple"}
    assert set(v["Lot Size"]) == {"1 Kg"} and set(v["Status"]) == {pc.NOT_ON_INDENT}
    assert list(v.columns)[-1] == "Remarks"


def test_dispatch_sheet_keeps_same_name_rows_apart():
    d = ds.serial("2026-12-02")
    vals = lambda q: ["2026-12-02", "PTP Bangalore", "PTP_Cheemchandra", "Swiggy", "Swiggy WH2", "Apple",  # noqa: E731
                      "1Kg - Gala", "", "Kg", "1 Kg", "", 0, q, q]
    new = [{"key": ds.key("2026-12-02", "Swiggy", "Swiggy WH2", "1Kg - Gala", ""), "values": vals(q),
            "status": "Not on indent"} for q in (100, 50)]
    p = ds.plan([], new, {d}, {"ptp bangalore"})
    assert [a[0][12] for a in p["append"]] == [100, 50]          # two rows, not one clubbed 150
    old = [[d] + vals(100)[1:]]                                  # sheet already has the first PO's row
    p = ds.plan(old, new, {d}, {"ptp bangalore"})
    assert not p["update"] and [a[0][12] for a in p["append"]] == [50]


def test_po_quantities_one_row_per_po_for_items_not_on_the_indent(monkeypatch):
    from core import reports
    po = _po([("MBF-1", "2026-12-02T10:42:00+05:30", {"1Kg - Gala": 100, "1PC - Kiwi": 5}),
              ("MBF-2", "2026-12-02T13:15:00+05:30", {"1Kg - Gala": 50, "1PC - Kiwi": 3})])
    monkeypatch.setattr(indents, "read_po_freeze", lambda: po)
    monkeypatch.setattr(indents, "po_item_links", lambda: {})
    lines = pd.DataFrame([{"indent_id": "IN-1", "customer": "Swiggy", "store": "Swiggy WH2", "city": "PTP Bangalore",
                           "delivery_date": "2026-12-02", "parent_sku": "Kiwi", "customer_sku_name": "1PC - Kiwi",
                           "variety": "", "lot": "Pcs", "qty": 10}])
    qty, ids, extras = reports.po_quantities(lines)
    assert qty[("IN-1", "1pc - kiwi")] == 8 and ids == {"IN-1"}          # on the indent: POs added up, as before
    assert [(e["PO no"], e["PO qty"], e["PO time"]) for e in extras] == [
        ("MBF-1", 100.0, "02 Dec, 10:42 AM"), ("MBF-2", 50.0, "02 Dec, 01:15 PM")]
