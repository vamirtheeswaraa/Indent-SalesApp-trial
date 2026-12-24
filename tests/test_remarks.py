"""30 Nov: a remark per indent line, kept through save, change log and the batching table."""
import pandas as pd

from core import changelog
from core.indents import build_rows, prepare, snapshot
from core.models import IndentHeader, IndentLine, clean_remark
from core.production_calc import batching, join_remarks, with_po
from core.schema import INDENT_LINES, TABS


def test_clean_remark():
    assert clean_remark(None) == "" and clean_remark(float("nan")) == ""
    assert clean_remark("  semi ripe\n only ") == "semi ripe only"
    assert len(clean_remark("x" * 500)) == 200


def test_line_round_trip_and_sheet_column():
    assert TABS[INDENT_LINES][-10:-8] == ["remarks", "customer_city"]   # 5 Dec: customer_city after remarks; 24 Dec who / when after
    line = IndentLine.from_dict({"parent_sku": "Avocado", "customer_sku_name": "1Pc - Avocado", "lot": "Pcs",
                                 "qty": 5, "price": 1, "remarks": " green colour "})
    assert line.remarks == "green colour" and line.to_dict()["remarks"] == "green colour"
    assert IndentLine.from_dict({"customer_sku_name": "x"}).remarks == ""          # older drafts
    hdr = IndentHeader(delivery_date="2026-11-30", city="PTP Bangalore", customer="Zepto", store="S1",
                       expected_time="10:00")
    rows = build_rows("IN-001", 1, "Submitted", "t", "u", hdr, [line])
    assert rows[0]["remarks"] == "green colour"
    df = prepare(pd.DataFrame(rows).assign(_row=1))
    assert snapshot(df, "IN-001").lines[0].remarks == "green colour"
    old = prepare(pd.DataFrame(rows).drop(columns=["remarks"]).assign(_row=1))    # rows saved before the column
    assert snapshot(old, "IN-001").lines[0].remarks == ""


def test_remark_change_is_logged():
    h = IndentHeader()
    a = IndentLine(parent_sku="Apple", customer_sku_name="A", lot="Pcs", qty=1, price=1)
    b = IndentLine(parent_sku="Apple", customer_sku_name="A", lot="Pcs", qty=1, price=1, remarks="sticker")
    ch = changelog.diff(h, [a], h, [b])
    assert [(c["field"], c["old_value"], c["new_value"]) for c in ch] == [("remarks", "", "sticker")]


def test_batching_carries_remarks():
    assert join_remarks(["a", "", None, "a", "b"]) == "a | b"
    base = dict(version=1, status="Submitted", delivery_date="2026-11-30", city="PTP Bangalore",
                customer="Zepto", store="S1", parent_sku="Avocado", variety="", lot="Pcs", price=1)
    df = pd.DataFrame([dict(base, indent_id="IN-1", customer_sku_name="1Pc - Avocado", qty=5, remarks="green"),
                       dict(base, indent_id="IN-1", customer_sku_name="2Pc - Avocado", qty=3, remarks="")])
    bat = batching(df, None)
    assert list(bat.columns)[-1] == "Remarks"
    assert dict(zip(bat["Customer SKU Name"], bat["Remarks"])) == {"1Pc - Avocado": "green", "2Pc - Avocado": ""}
    v = with_po(bat, {}, set(), [{"City": "PTP Bangalore", "Customer": "Zepto", "Delivery point": "S1",
                                  "Customer SKU Name": "1Kg - Plum", "PO qty": 3}])
    assert list(v.columns)[-1] == "Remarks" and list(v["Remarks"]).count("green") == 1
    assert batching(df.drop(columns=["remarks"]), None)["Remarks"].eq("").all()


def test_bangalore_remark_rule():
    """7 Dec night (user): Bangalore works like Mumbai — a typed remark is the spec; not a must there (9 Dec)."""
    from core import preprod
    assert preprod.typed_city("PTP Bangalore") and preprod.typed_city("PTP Mumbai")
    assert preprod.remark_must("PTP Mumbai", "2026-12-08")
    assert not preprod.remark_must("PTP Bangalore", "2026-12-08")
    assert not preprod.remark_must("PTP Bangalore", "2026-12-09")      # 9 Dec (user): not a must in Bangalore
    assert not preprod.remark_must("PTP Bangalore", "2026-12-15") and preprod.remark_must("PTP Mumbai", "2026-12-15")
    assert preprod.typed_counts("Apple Royal Gala 125 Counts . 240 Box") == ["125"]
    assert preprod.typed_counts("120/125") == ["120", "125"] and preprod.typed_counts("Apple 150 Counts") == ["150"]
    opts = {"Turkey": {"spec": ["110", "125", "135"]}}
    assert preprod.with_remark(opts, "125 counts", "kg", preprod.typed_city("PTP Bangalore")) == {"Turkey": {"spec": ["125"]}}
    assert preprod.with_remark(opts, "", "kg", True) == opts          # nothing typed: the mapped spec stays


def test_spec_first_then_remark():
    """10 Dec (user, Bangalore): '30 count / remark' — the spec is read from the start of the remark."""
    from core import lots, preprod
    assert preprod.spec_text("30 count / shiny, 240 box") == "30C" and preprod.spec_text("30/ ripe in 2 days") == "30"
    assert preprod.spec_text("24 C /26C - 160grm ++") == "24C, 26C" and preprod.spec_text("18 MM") == "18mm"
    assert preprod.spec_text("125 Counts . 240 Box") == "125C" and preprod.spec_text("Apple 150 Counts") == ""
    assert preprod.typed_counts("30 count / pack 240 and 120", True) == ["30"]
    assert preprod.typed_counts("24 C /26C - 160grm ++", True) == ["24", "26"]
    assert preprod.typed_counts("Pls check & before dispatch ,30 C", True) == ["30"]      # no spec first: as before
    assert preprod.typed_counts("120/125") == ["120", "125"]
    assert preprod.spec_first_city("PTP Bangalore") and not preprod.spec_first_city("PTP Mumbai")
    assert lots.detect_lot("1Punnet - Imported Blueberry") == "Pack"
    assert lots.lot_size("1Punnet - Imported Blueberry") == "1 Punnet"
    assert preprod.need_unit("1Punnet - Imported Blueberry", "Pack", "Blueberry") == ("punnets", 1.0)
