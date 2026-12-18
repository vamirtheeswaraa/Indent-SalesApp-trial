"""2 Dec: an uploaded PO can be corrected in place (qty per item, items added / cleared, PO number); every
change goes to Change_Log as po_corrected."""
import json

import pandas as pd
import pytest

from core import indents
from core.sheets import SheetError


class _Backend:
    def __init__(self, po):
        self.po, self.updates, self.logs = po, [], []

    def read(self, tab):
        return self.po

    def update_cells(self, tab, row, values):
        self.updates.append((tab, row, values))

    def append_dicts(self, tab, dicts):
        self.logs += dicts


def _po():
    return pd.DataFrame([
        {"indent_id": "IN-1", "version": 2, "kind": "po", "po_number": "BLR-1", "confirmed_at": "2026-12-02T10:41:00",
         "po_qty_json": json.dumps({"1Box - Blueberry": 150, "1PC - Avocado": 158}), "_row": 7},
        {"indent_id": "IN-1", "version": 2, "kind": "end", "po_number": "", "confirmed_at": "2026-12-02T11:00:00",
         "po_qty_json": "", "_row": 8}])


def test_edit_po_saves_changes_and_logs_them(monkeypatch):
    b = _Backend(_po())
    monkeypatch.setattr(indents, "get_backend", lambda: b)
    monkeypatch.setattr(indents, "clear_cache", lambda: None)
    n = indents.edit_po("IN-1", "2026-12-02T10:41:00", {"1Box - Blueberry": 160, "1Kg - Gala": 180}, "BLR-1A",
                        "x@n.com", "qty typed wrong")
    tab, row, vals = b.updates[0]
    assert row == 7 and json.loads(vals["po_qty_json"]) == {"1Box - Blueberry": 160.0, "1Kg - Gala": 180.0}
    assert vals["po_number"] == "BLR-1A" and vals["po_total_qty"] == 340
    got = {(r["customer_sku_name"], r["old_value"], r["new_value"]) for r in b.logs}
    assert ("1Box - Blueberry", "150", "160") in got and ("1PC - Avocado", "158", "") in got
    assert ("1Kg - Gala", "", "180") in got and ("", "PO no BLR-1", "PO no BLR-1A") in got
    assert n == 4 and all(r["change_type"] == "po_corrected" and "qty typed wrong" in r["field"] for r in b.logs)


def test_edit_po_nothing_changed_and_missing_po(monkeypatch):
    b = _Backend(_po())
    monkeypatch.setattr(indents, "get_backend", lambda: b)
    monkeypatch.setattr(indents, "clear_cache", lambda: None)
    assert indents.edit_po("IN-1", "2026-12-02T10:41:00", {"1Box - Blueberry": 150, "1PC - Avocado": 158},
                           "BLR-1", "x@n.com") == 0 and not b.updates
    with pytest.raises(SheetError):
        indents.edit_po("IN-1", "2026-12-02T11:00:00", {"a": 1}, "", "x@n.com")    # End of POs row is not a PO
