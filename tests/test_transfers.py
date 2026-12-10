import pandas as pd

from core import config, production_calc as pc, transfers as tr
from core.models import IndentHeader


def _lines():
    return pd.DataFrame([
        {"indent_id": "IN-200", "delivery_date": "2026-12-07", "city": "PTP Mumbai", "customer": "Zepto",
         "store": "Zepto - Ahmedabad", "customer_city": "PTP Ahmedabad", "parent_sku": "Apple",
         "customer_sku_name": "4PC - Apple Royal Gala", "variety": "Gala", "lot": "Pcs", "qty": 400},
        {"indent_id": "IN-200", "delivery_date": "2026-12-07", "city": "PTP Mumbai", "customer": "Zepto",
         "store": "Zepto - Ahmedabad", "customer_city": "PTP Ahmedabad", "parent_sku": "Mandarin",
         "customer_sku_name": "3PC - Baby Orange Imported", "variety": "", "lot": "Pcs", "qty": 250},
        {"indent_id": "IN-201", "delivery_date": "2026-12-07", "city": "PTP Mumbai", "customer": "Zepto",
         "store": "Zepto MH1", "customer_city": "", "parent_sku": "Avocado",
         "customer_sku_name": "1PC - Hass Avocado Imported", "variety": "", "lot": "Pcs", "qty": 300},
    ])


def test_config_defaults():
    assert config.stock_facilities("PTP Mumbai") == ["R Cold", "Unit 5", "Hiravati"]
    assert config.stock_facilities("PTP Bangalore") == []
    assert config.customer_cities("PTP Mumbai") == ["PTP Mumbai", "PTP Ahmedabad", "PTP Pune"]
    assert config.customer_cities("PTP Bangalore") == []
    assert config.customer_city_of("PTP Mumbai", "") == "PTP Mumbai"
    assert config.customer_city_of("PTP Mumbai", float("nan")) == "PTP Mumbai"
    assert config.customer_city_of("PTP Mumbai", " PTP  Ahmedabad ") == "PTP Ahmedabad"


def test_header_carries_customer_city():
    h = IndentHeader.from_dict({"city": "PTP Mumbai", "customer_city": "PTP Ahmedabad"})
    assert h.to_dict()["customer_city"] == "PTP Ahmedabad"
    assert IndentHeader.from_dict({"city": "x"}).customer_city == ""


def test_intercity_lines_and_source():
    rows = tr.intercity_lines(_lines(), "PTP Mumbai")
    assert list(rows["indent_id"]) == ["IN-200", "IN-200"]
    take = {tr.tf_key("2026-12-07", "PTP Mumbai", "Zepto", "Zepto - Ahmedabad → PTP Ahmedabad",
                      "4PC - Apple Royal Gala", "Gala"): "Unit 5"}
    s = tr.with_source(rows, take)
    assert list(s["take_from"]) == ["Unit 5", ""]
    assert len(tr.missing(s)) == 1
    s.loc[s.index[1], "take_from"] = "Hiravati"
    g = tr.groups(s, tr.ONE_PER_FACILITY, "R Cold")
    assert [f for f, _ in g] == ["Unit 5", "Hiravati"]                 # facility order of the city
    g = tr.groups(s, tr.TO_HUB, "R Cold")
    assert [f for f, _ in g] == ["R Cold"] and len(g[0][1]) == 2


def test_take_from_rows_clear_choose():
    rows = tr.take_from_rows([{"delivery_date": "2026-12-07", "city": "PTP Mumbai", "customer": "Zepto",
                               "store": "Zepto MH1", "customer_sku_name": "x", "variety": "",
                               "take_from": tr.CHOOSE}], "u@x", "2026-12-05T10:00")
    assert rows[0]["take_from"] == ""


def test_usual_take_from_by_fruit():
    take = {tr.tf_key("2026-12-07", "PTP Mumbai", "Zepto", "Zepto - Ahmedabad → PTP Ahmedabad", "4PC - Apple Royal Gala",
                      "Gala"): "Unit 5",
            tr.tf_key("2026-12-07", "PTP Mumbai", "Zepto", "Zepto MH1", "1PC - Hass Avocado Imported", ""): "R Cold"}
    lines = _lines()
    assert tr.usual_take_from(take, ["2026-12-07"], "PTP Mumbai", "Apple", lines) == "Unit 5"
    assert tr.usual_take_from(take, ["2026-12-07"], "PTP Mumbai", "Avocado", lines) == "R Cold"
    assert tr.usual_take_from(take, ["2026-12-08"], "PTP Mumbai", "Apple", lines) == ""


def test_batching_view_gets_city_and_source():
    view = pd.DataFrame([{"Delivery date": "2026-12-07", "City": "PTP Mumbai", "Customer": "Zepto",
                          "Delivery point": "Zepto - Ahmedabad → PTP Ahmedabad", "Parent SKU": "Apple",
                          "Customer SKU Name": "4PC - Apple Royal Gala", "Variety": "Gala"},
                         {"Delivery date": "2026-12-07", "City": "PTP Mumbai", "Customer": "Zepto",
                          "Delivery point": "Zepto MH1", "Parent SKU": "Avocado",
                          "Customer SKU Name": "1PC - Hass Avocado Imported", "Variety": ""}])
    take = {tr.tf_key("2026-12-07", "PTP Mumbai", "Zepto", "Zepto - Ahmedabad → PTP Ahmedabad",
                      "4PC - Apple Royal Gala", "Gala"): "Unit 5"}
    out = tr.add_city_and_source(view, _lines(), take)
    cols = list(out.columns)
    assert cols[cols.index("Delivery point") + 1: cols.index("Delivery point") + 3] == ["Customer city", "Take from"]
    assert list(out["Customer city"]) == ["PTP Ahmedabad", "PTP Mumbai"]
    assert list(out["Take from"]) == ["Unit 5", ""]
    blr = view.assign(City="PTP Bangalore")
    assert "Take from" not in tr.add_city_and_source(blr, _lines(), take).columns     # only Mumbai
    no_day = view.drop(columns=["Delivery date"])                                      # hourly mail: one day
    assert list(tr.add_city_and_source(no_day, _lines(), take, day="2026-12-07")["Take from"]) == ["Unit 5", ""]


def test_sheet_rows_end_with_new_columns():
    view = pd.DataFrame([{"City": "PTP Mumbai", "Customer": "Zepto", "Delivery point": "Zepto - Ahmedabad",
                          "Customer city": "PTP Ahmedabad", "Take from": "Unit 5", "Parent SKU": "Apple",
                          "Customer SKU Name": "x", "Variety": "", "Lot": "Pcs", "Lot Size": "4 Pcs", "Spec": "",
                          "Indent qty": 1, "PO qty": None, "Difference": None, "Status": "No PO yet"}])
    r = pc.sheet_rows(view, "2026-12-07", "stamp")[0]
    assert len(r) == len(pc.SHEET_COLUMNS) and r[-2:] == ["PTP Ahmedabad", "Unit 5"]
    old = [pc.SHEET_COLUMNS[:15], ["2026-12-01", "PTP Bangalore"] + [""] * 13]
    merged = pc.merge_sheet(old, [r], "2026-12-07", {"PTP Mumbai"})
    assert len(merged) == 3 and merged[0] == pc.SHEET_COLUMNS                         # older rows kept


def test_transfer_numbers_status_and_receipts():
    empty = pd.DataFrame(columns=["transfer_no"])
    assert tr.next_no(empty, "PTP Mumbai") == "TR-MUM-001"
    t = pd.DataFrame({"transfer_no": ["TR-MUM-001", "TR-MUM-002", "TR-PUN-001"]})
    assert tr.next_no(t, "PTP Mumbai") == "TR-MUM-003"
    rows = tr.transfer_rows("TR-MUM-001", "u@x", "s", day="2026-12-07", from_city="PTP Mumbai", facility="Unit 5",
                            to_city="PTP Ahmedabad", mode=tr.ONE_PER_FACILITY, vehicle="MH 01", driver="", leaves_at="",
                            items=[{"indent_id": "IN-200", "customer_sku_name": "4PC - Apple Royal Gala",
                                    "indent_qty": 400, "send_qty": 400}])
    df = pd.DataFrame(rows)
    assert tr.sent_keys(df) == {("IN-200", "4pc - apple royal gala")}
    assert tr.sent_keys(df.assign(status=tr.CANCELLED)) == set()
    assert tr.receipt_status(400, 400, 0) == "Match"
    assert tr.receipt_status(400, 400, 10) == "Short 10"
    assert tr.receipt_status(400, 405, 0) == "Extra 5"


def test_point_and_duplicates_by_customer_city():
    assert tr.point("PTP Mumbai", "PTP_Nishigandha", "") == "PTP_Nishigandha"
    assert tr.point("PTP Mumbai", "PTP_Nishigandha", "PTP Mumbai") == "PTP_Nishigandha"
    assert tr.point("PTP Mumbai", "PTP_Nishigandha", "PTP Ahmedabad") == "PTP_Nishigandha → PTP Ahmedabad"
    from core import indents
    df = _lines().assign(version=1, status="Submitted", store="PTP_Nishigandha")
    h = IndentHeader("2026-12-07", "PTP Mumbai", "Zepto", "PTP_Nishigandha", "10:00", "", "PTP Ahmedabad")
    assert indents.find_duplicate(df, h) == "IN-200"
    h2 = IndentHeader("2026-12-07", "PTP Mumbai", "Zepto", "PTP_Nishigandha", "10:00", "", "PTP Pune")
    assert indents.find_duplicate(df, h2) is None
    h3 = IndentHeader("2026-12-07", "PTP Mumbai", "Zepto", "PTP_Nishigandha", "10:00", "", "")
    assert indents.find_duplicate(df, h3) == "IN-201"
