"""15 Dec (user): the same PO number / PO file cannot be added twice."""
import pandas as pd

from core import indents


def _po(rows):
    cols = ["indent_id", "po_file_name", "po_number", "confirmed_by", "confirmed_at", "kind"]
    return pd.DataFrame([dict(zip(cols, r)) for r in rows])


PO = _po([
    ("IN-345", "No PO file (typed in the app)", "P6611922", "avalamurari@x.com", "2026-12-15T13:21:00+05:30", "po"),
    ("IN-345", "P6614886.pdf", "P6614886", "avalamurari@x.com", "2026-12-15T15:29:58+05:30", "po"),
    ("IN-345", "", "", "avalamurari@x.com", "2026-12-15T15:30:00+05:30", "end"),
    ("IN-353", "BLN.pdf", "BLNPO08236", "a@x.com", "2026-12-15T14:38:58+05:30", "removed"),
])


def test_same_number_same_indent_blocked():
    msg = indents.po_duplicate(PO, "IN-345", " p6611922 ")
    assert "already added on this indent" in msg and "avalamurari" in msg and "15 Dec 1:21 PM" in msg


def test_same_file_blocked_and_other_indent_named():
    assert "IN-345" in indents.po_duplicate(PO, "IN-400", "", "P6614886.pdf")


def test_new_number_removed_po_and_typed_label_are_fine():
    assert indents.po_duplicate(PO, "IN-345", "P9999999") == ""
    assert indents.po_duplicate(PO, "IN-353", "BLNPO08236") == ""            # removed POs do not count
    assert indents.po_duplicate(PO, "IN-345", "", "No PO file (typed in the app)") == ""


def test_replace_skips_the_po_being_replaced():
    assert indents.po_duplicate(PO, "IN-345", "P6611922", skip_at="2026-12-15T13:21:00+05:30") == ""
    assert indents.po_duplicate(PO, "IN-345", "P6611922", same_indent=False) == ""
