"""24 Dec (user): who created / last edited an indent, who uploaded its PO and who last changed a PO, kept on the
indent's own rows. An edit is only a real change to the indent; a PO action is never an edit."""
import pandas as pd

from core import who

NAMES = {"a@n.com": "Akash", "m@n.com": "Murari", "s@n.com": "Santhosh"}


def _lines():
    rows = []
    for v, at, by, note in [(1, "2026-12-23T23:23:00+05:30", "a@n.com", "Created by a@n.com on …"),
                            (2, "2026-12-24T09:00:00+05:30", "s@n.com", "Edited by s@n.com (other user) …"),
                            (3, "2026-12-24T10:01:00+05:30", "m@n.com", "End of POs by m@n.com …"),
                            (4, "2026-12-24T10:02:00+05:30", "m@n.com", "PO removed by m@n.com …")]:
        for sku in ("2Pc - Apple", "3Pc - Kiwi"):
            rows.append({"indent_id": "IN-1", "version": v, "submitted_at": at, "submitted_by": by,
                         "change_note": note, "customer_sku_name": sku, "delivery_date": "2026-12-24"})
    rows.append({"indent_id": "IN-2", "version": 1, "submitted_at": "2026-12-10T08:00:00+05:30",
                 "submitted_by": "s@n.com", "change_note": "Created by s@n.com …", "customer_sku_name": "x",
                 "delivery_date": "2026-12-10"})
    df = pd.DataFrame(rows)
    df["_row"] = range(2, 2 + len(df))
    return df


PO = pd.DataFrame([
    {"indent_id": "IN-1", "kind": "removed", "confirmed_at": "2026-12-24T09:50:00+05:30", "confirmed_by": "m@n.com"},
    {"indent_id": "IN-1", "kind": "po", "confirmed_at": "2026-12-24T10:01:00+05:30", "confirmed_by": "m@n.com"},
    {"indent_id": "IN-1", "kind": "end", "confirmed_at": "2026-12-24T10:01:30+05:30", "confirmed_by": "m@n.com"}])
CL = pd.DataFrame([
    {"indent_id": "IN-1", "change_type": "qty", "changed_at": "2026-12-24T09:00:00+05:30", "changed_by": "s@n.com"},
    {"indent_id": "IN-1", "change_type": "po_removed", "changed_at": "2026-12-24T10:02:00+05:30",
     "changed_by": "m@n.com"}])


def test_current_values_edits_are_only_real_changes():
    cur = who.current(_lines(), PO, CL, names=NAMES)
    d = cur["IN-1"]
    assert (d["created_by"], d["created_at"]) == ("Akash", "2026-12-23 23:23")
    assert (d["edited_by"], d["edited_at"]) == ("Santhosh", "2026-12-24 09:00")     # PO steps are not edits
    assert (d["po_by"], d["po_at"]) == ("Murari", "2026-12-24 10:01")               # End of POs is not a PO
    assert (d["po_edited_by"], d["po_edited_at"]) == ("Murari", "2026-12-24 10:02")
    assert d["pos"] == 1                                                          # the removed PO no longer counts
    assert cur["IN-2"]["edited_by"] == "" and cur["IN-2"]["po_by"] == ""


def test_each_version_keeps_what_was_true_then():
    lines = _lines()
    vals = who.for_rows(lines, PO, CL, names=NAMES)
    v1 = vals[(lines["indent_id"] == "IN-1") & (lines["version"] == 1)].iloc[0]
    assert v1["edited_by"] == "" and v1["po_by"] == ""
    v2 = vals[(lines["indent_id"] == "IN-1") & (lines["version"] == 2)].iloc[0]
    assert v2["edited_by"] == "Santhosh" and v2["po_by"] == ""            # the PO came after this version
    v3 = vals[(lines["indent_id"] == "IN-1") & (lines["version"] == 3)].iloc[0]
    assert v3["po_by"] == "Murari" and v3["po_at"] == "2026-12-24 10:01" and v3["po_edited_by"] == ""
    v4 = vals[(lines["indent_id"] == "IN-1") & (lines["version"] == 4)]
    assert len(v4) == 2 and set(v4["po_edited_by"]) == {"Murari"}


def test_names_and_times():
    assert who.name_of("x.y_z@n.com", names={}) == "X Y Z"
    assert who.name_of("Murari") == "Murari"
    assert who.stamp("2026-12-24T10:01:33+05:30") == "2026-12-24 10:01"
    assert who.nice("2026-12-24 10:01") == "24 Dec, 10:01 AM" and who.nice("2026-12-24 21:05") == "24 Dec, 9:05 PM"


def test_new_indent_and_edit_values(monkeypatch):
    monkeypatch.setattr(who, "_access_names", lambda: NAMES)
    d = who.for_version(_lines(), "IN-9", "a@n.com", "2026-12-24T12:00:00+05:30", created=True)
    assert d["created_by"] == "Akash" and d["edited_by"] == "" and d["po_by"] == ""
    d = who.for_version(_lines(), "IN-1", "a@n.com", "2026-12-24T12:00:00+05:30", edited=True, po=PO, cl=CL)
    assert (d["created_by"], d["edited_by"], d["edited_at"], d["po_by"]) == \
        ("Akash", "Akash", "2026-12-24 12:00", "Murari")


class _Backend:
    def __init__(self, lines):
        self.lines, self.blocks, self.updates = lines, [], []

    def read(self, tab):
        return {"Indent_Lines": self.lines, "PO_Freeze": PO, "Change_Log": CL}[tab]

    def write_block(self, tab, first, cols, values):
        self.blocks.append((tab, first, cols, values))

    def update_rows(self, tab, rows, values):
        self.updates.append((tab, rows, values))


def test_backfill_writes_one_block_for_the_chosen_days(monkeypatch):
    monkeypatch.setattr(who, "_access_names", lambda: NAMES)
    b = _Backend(_lines())
    out = who.backfill(b, since="2026-12-17")
    assert out["indents"] == 1 and out["rows"] == 8
    tab, first, cols, values = b.blocks[0]
    assert tab == "Indent_Lines" and first == 2 and cols == who.COLS and len(values) == 8
    assert values[-1][who.COLS.index("po_edited_by")] == "Murari"


def test_touch_puts_current_values_on_latest_rows(monkeypatch):
    monkeypatch.setattr(who, "_access_names", lambda: NAMES)
    b = _Backend(_lines())
    who.touch(b, "IN-1")
    tab, rows, values = b.updates[0]
    assert tab == "Indent_Lines" and rows == [8, 9] and values["po_edited_by"] == "Murari"
