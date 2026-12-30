"""25 Dec: new trial of Pre-Production Actual + Production Detail Process (core/prod_v3.py)."""
from core import prod_v3 as v3


def test_pack_info():
    assert v3.pack_info("2PC") == ("pcs", 2.0)
    assert v3.pack_info("5Pc") == ("pcs", 5.0)
    assert v3.pack_info("1Kg") == ("kg", 1.0)
    assert v3.pack_info("250gm") == ("kg", 0.25)
    assert v3.pack_info("1Box")[0] == "box"
    assert v3.pack_info("1 Punnet") == ("punnet", 1.0)
    assert v3.sort_packs(["1Kg", "2PC", "1Box", "1PC", "250gm"]) == ["1PC", "2PC", "250gm", "1Kg", "1Box"]


def test_line_base_packs_and_vendor_lots():
    assert v3.line_base({"cux_pack": "2PC", "cux_packs": 50}) == (100.0, "pcs")
    assert v3.line_base({"cux_pack": "1Kg", "cux_packs": 20}) == (20.0, "kg")
    assert v3.line_base({"cux_pack": "1Kg", "count_by": "vendor_lots", "boxes_moved": 3, "box_kg": 10}) == (30.0, "kg")


def test_return_same_pack_is_typed_25_dec():
    line = {"stock_type": v3.RETURNS, "cux_pack": "5PC", "cux_packs": 40}            # 200 pcs came back
    d = {"conv": [{"pack": "2PC", "n": 20}, {"pack": "1Box", "n": 1, "per": 30}], "gt": 10, "dump": 5}
    c = v3.calc_pack(line, d)
    assert c["base"] == 200 and c["conv"] == 70 and c["same_packs"] == 0      # nothing fills itself
    d["same"] = 23
    c = v3.calc_pack(line, d)
    assert c["same"] == 115 and c["out"] == 200 and v3.state(c) == "ok"
    assert abs(c["eff"] - 185 / 200) < 1e-9


def test_leftover_has_no_conversion_and_typed_same():
    line = {"stock_type": v3.LEFTOVER, "cux_pack": "2PC", "cux_packs": 30}           # 60 pcs
    c = v3.calc_pack(line, {"same": 25, "conv": [{"pack": "1PC", "n": 10}], "gt": 4})
    assert c["conv"] == 0 and c["same"] == 50 and c["out"] == 54
    assert v3.state(c) == "low"
    assert "95%" in v3.submit_block(c, "")
    assert v3.state(v3.calc_pack(line, {"same": 35})) == "over"


def test_empty_pack_line():
    c = v3.calc_pack({"stock_type": v3.RETURNS, "cux_pack": "2PC", "cux_packs": 10}, {})
    assert v3.state(c) == "empty" and c["sum"] is None


def test_vendor_lot_net_boxes_and_back_to_lot():
    line = {"stock_type": v3.VENDOR, "box_kg": 10, "pcs_per_box": 50, "boxes_moved": 10, "returned_boxes": 3}
    assert v3.net_boxes(line) == 7
    d = {"rows": [{"pack": "2PC", "n": 200}, {"pack": "1Box", "n": 1}], "left_box": 1, "left_kg": 2,
         "gt_kg": 3, "dump_pcs": 25}
    c = v3.calc_vendor(line, d)
    assert c["used"] == 70 and c["left"] == 12 and c["base"] == 58
    assert c["mt"] == 200 * 2 * 0.2 + 10                       # 90 kg
    assert c["dump"] == 5 and c["gt"] == 3
    assert c["out"] == 98 and v3.state(c) == "over"


def test_vendor_all_boxes_returned_can_submit():
    line = {"stock_type": v3.VENDOR, "box_kg": 10, "boxes_moved": 4, "returned_boxes": 4}
    c = v3.calc_vendor(line, {})
    assert c["used"] == 0 and v3.submit_block(c, "", line) == ""


def test_submit_rules():
    line = {"stock_type": v3.RETURNS, "cux_pack": "1PC", "cux_packs": 100}
    assert v3.submit_block(v3.calc_pack(line, {"same": 98}), "") .startswith("Below 100%")
    assert v3.submit_block(v3.calc_pack(line, {"same": 98}), "two soft") == ""
    assert v3.submit_block(v3.calc_pack(line, {"same": 100}), "") == ""


def test_errors():
    e = {"stock_type": v3.RETURNS, "parent_sku": "Mandarin", "cux_pack": "1Kg", "count_by": "vendor_lots"}
    assert v3.errors(e, ["PTP_Spar"]) == ["Dispatch Facility", "Customer name", "No. of vendor lots", "Vendor lot kg",
                                         "Executive name", "Table number"]
    v = {"stock_type": v3.VENDOR, "parent_sku": "Apple", "facility": "X", "boxes_moved": 2, "origin": "NZ",
         "size": "90C", "box_kg": 18, "executive": "A", "table_no": "1"}
    assert v3.errors(v, ["X"]) == []


def test_mt_kg_needs_pieces():
    assert v3.mt_kg({"box_kg": 10}, "2PC", 5) is None
    assert v3.mt_kg({"box_kg": 10}, "500gm", 4) == 2.0


def test_weight_range_is_not_a_customer_lot_25_dec():
    import pandas as pd
    sku = pd.DataFrame({"City": ["PTP Bangalore"] * 3, "Parent SKU": ["Mandarin"] * 3,
                        "Customer SKU Name": ["200-250gm - BH-Mini Orange", "3PC - Baby Orange", "1Kg - Mandarin"]})
    packs = v3.customer_packs(sku, "PTP Bangalore", "Mandarin")
    assert not any("-" in p for p in packs) and "3PC" in [p.upper() for p in packs]


def test_blueberry_only_punnet_and_tray_25_dec():
    import pandas as pd
    sku = pd.DataFrame({"City": ["PTP Bangalore"] * 2, "Parent SKU": ["Blueberry"] * 2,
                        "Customer SKU Name": ["125gm - Blueberry", "1PC - Blueberry"]})
    assert v3.customer_packs(sku, "PTP Bangalore", "Blueberry") == ["1 Punnet", "1 Tray"]
    assert v3.pack_info("1 Tray") == ("punnet", 12.0) and v3.pack_info("1Tray")[0] == "box"
    assert v3.box_pack("Avocado") == "1Tray" and v3.box_pack("Apple") == "1Box"
    line = {"stock_type": v3.RETURNS, "cux_pack": "1 Tray", "cux_packs": 3}
    assert v3.line_base(line) == (36.0, "punnet")


def test_customer_lots_from_production_sheets_25_dec():
    import pandas as pd
    sku = pd.DataFrame({"City": ["PTP Bangalore"], "Parent SKU": ["Apple"], "Customer SKU Name": ["7PC - Odd Apple"]})
    packs = v3.customer_packs(sku, "PTP Bangalore", "Apple")
    assert "7PC" not in packs and "2PC" in packs and "1Kg" in packs
    assert v3.customer_packs(sku, "PTP Bangalore", "Kiwi") == ["1PC", "2PC", "3PC", "6PC"]


def test_avocado_2pc_and_mandarin_1pc_26_dec():
    assert v3.customer_packs(None, "PTP Bangalore", "Avocado") == ["1PC", "2PC", "5PC", "4Kg"]
    assert v3.customer_packs(None, "PTP Bangalore", "Mandarin") == ["1PC", "2PC", "3PC", "250gm", "500gm"]
    for fruit, pack, pcs in (("Avocado", "2PC", 20), ("Mandarin", "1PC", 10)):
        line = {"stock_type": v3.RETURNS, "parent_sku": fruit, "cux_pack": pack, "cux_packs": 10}
        assert v3.line_base(line) == (float(pcs), "pcs")


def test_any_pack_in_vendor_lots_25_dec():
    line = {"stock_type": v3.RETURNS, "parent_sku": "Apple", "cux_pack": "2PC", "count_by": "vendor_lots",
            "boxes_moved": 3, "pcs_per_box": 90, "executive": "A", "table_no": "1", "facility": "F",
            "customer": "Swiggy"}
    assert v3.line_base(line) == (270.0, "pcs")
    assert v3.errors(line, ["F"]) == []
    assert v3.TYPES == [v3.VENDOR, v3.LEFTOVER, v3.RETURNS]


def test_box_or_tray_as_customer_pack_25_dec():
    box = {"stock_type": v3.RETURNS, "parent_sku": "Apple", "cux_pack": "1Box", "cux_packs": 2, "box_kg": 18}
    assert v3.line_base(box) == (36.0, "kg")
    tray = {"stock_type": v3.RETURNS, "parent_sku": "Avocado", "cux_pack": "1Tray", "cux_packs": 3, "pcs_per_box": 20}
    assert v3.line_base(tray) == (60.0, "pcs")
    c = v3.calc_pack(tray, {"same": 2, "gt": 20})
    assert c["same"] == 40 and c["out"] == 60


def test_new_pages_feed_summary_and_returns_tab_25_dec(tmp_path, monkeypatch):
    from core import indents, sheets
    from core import processed2 as p2
    backend = sheets.LocalBackend(tmp_path)
    backend.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: backend)
    monkeypatch.setattr(sheets, "get_backend", lambda: backend)
    monkeypatch.setattr(p2, "publish_soon", lambda b=None, cities=None: None)
    day = "2026-12-25"
    v = v3.add_line(backend, {"production_date": day, "city": "PTP Bangalore", "facility": "PTP_Cheemchandra",
                              "stock_type": v3.VENDOR, "parent_sku": "Apple", "origin": "China", "variety": "Fuji",
                              "brand": "Fruitceo", "size": "80C", "box_kg": 6.5, "pcs_per_box": 80,
                              "boxes_moved": 10, "returned_boxes": 0, "executive": "Gokul", "table_no": "2"}, "x")
    v3.save_process(backend, v, {"rows": [{"pack": "2PC", "n": 300}], "gt_kg": 5, "dump_kg": 2},
                    "", "submitted", "x")
    r = v3.add_line(backend, {"production_date": day, "city": "PTP Bangalore", "facility": "PTP_Cheemchandra",
                              "stock_type": v3.RETURNS, "parent_sku": "Apple", "cux_pack": "2PC", "cux_packs": 20,
                              "executive": "Gokul", "table_no": "2"}, "x")
    v3.save_process(backend, r, {"same": 15, "gt": 10}, "", "draft", "x")
    lots, saved = v3.as_old(backend)
    assert (lots["stock_type"] == v3.VENDOR).any() and not (lots["stock_type"] == v3.RETURNS).any()
    rows = p2.track_rows(lots, saved)
    assert any("Fuji" in [str(c) for c in row] for row in rows)
    ret = v3.returns_rows(backend, "Bangalore")
    assert len(ret) == 1 and ret[0][3] == v3.RETURNS and ret[0][v3.R_BASE] == 40 and ret[0][v3.R_SAME] == 30


def test_earlier_pages_entries_show_on_the_new_pages():
    """26 Dec (user): lots saved on the old pages (Production_Actual / Processed_Table) are listed, read only, on
    Inventory Taken and Production Detail for their day + city."""
    import pandas as pd
    from pages_src import prod_v3 as page
    lots = pd.DataFrame([
        {"entry_id": "a1", "saved_at": "2026-12-25T11:09:41+05:30", "saved_by": "x@y", "production_date": "2026-12-25",
         "city": "PTP Bangalore", "parent_sku": "Apple", "origin": "Poland", "variety": "Gala", "brand": "",
         "size": "110C", "box_kg": "18", "pcs_per_box": "110", "table_no": "1", "boxes_moved": "5",
         "stock_type": "Unused Vendor Lot", "executive": "Sainath"},
        {"entry_id": "a2", "saved_at": "2026-12-24T11:00:00+05:30", "saved_by": "x@y", "production_date": "2026-12-24",
         "city": "PTP Bangalore", "parent_sku": "Kiwi", "origin": "Iran", "variety": "", "brand": "",
         "size": "36mm", "box_kg": "10", "pcs_per_box": "100", "table_no": "2", "boxes_moved": "3",
         "stock_type": "Unused Vendor Lot", "executive": "Nandhu"},
        {"entry_id": "a3", "saved_at": "2026-12-25T12:00:00+05:30", "saved_by": "x@y", "production_date": "2026-12-25",
         "city": "PTP Mumbai", "parent_sku": "Apple", "origin": "Poland", "variety": "Gala", "brand": "",
         "size": "110C", "box_kg": "18", "pcs_per_box": "110", "table_no": "1", "boxes_moved": "9",
         "stock_type": "Unused Vendor Lot", "executive": "A"}])
    taken = page.earlier_taken(lots, "2026-12-25", "PTP Bangalore")
    assert len(taken) == 1 and taken.iloc[0]["Fruit" if "Fruit" in taken.columns else taken.columns[0]] is not None
    done = page.earlier_process(lots, pd.DataFrame(), "2026-12-25", "PTP Bangalore")
    assert list(done["Fruit"]) == ["Apple"] and done.iloc[0]["Status"] == "Not started"
    assert done.iloc[0]["Table"] == "Table 1" and float(done.iloc[0]["Boxes"]) == 5
    assert page.earlier_process(lots, pd.DataFrame(), "2026-12-26", "PTP Bangalore").empty
    assert page.earlier_process(None, None, "2026-12-25", "PTP Bangalore").empty


def test_mandarin_in_mm_needs_the_pieces_per_box_26_dec():
    """A 9 kg box of 65mm Mandarin saved without Pcs/box could not be packed as 2PC ('Needs Pcs/box')."""
    line = {"stock_type": v3.VENDOR, "parent_sku": "Mandarin", "box_kg": 9, "boxes_moved": 4}
    assert v3.mt_kg(line, "2PC", 140) is None
    assert abs(v3.mt_kg({**line, "pcs_per_box": 90}, "2PC", 140) - 28) < 1e-9
    assert v3.sold_in_pieces("Mandarin") and v3.sold_in_pieces("Apple")
    assert not v3.sold_in_pieces("Grapes") and not v3.sold_in_pieces("Longan")


def test_china_mandarin_box_is_100_pieces_26_dec(monkeypatch):
    """User: China Mandarin = 100 pcs a box at any mm size; other origins stay typed until he gives them."""
    import pandas as pd
    from core import store_settings
    assert v3.origin_pcs("Mandarin", "China") == 100 and v3.origin_pcs("mandarin", " china ") == 100
    assert v3.origin_pcs("Mandarin", "South Africa") is None and v3.origin_pcs("Orange", "China") is None
    base = {"stock_type": v3.VENDOR, "parent_sku": "Mandarin", "origin": "China", "pcs_per_box": "", "deleted": ""}
    rows = [{**base, "entry_id": "a"}, {**base, "entry_id": "b", "pcs_per_box": "90"},
            {**base, "entry_id": "c", "origin": "Turkey"}, {**base, "entry_id": "d", "stock_type": v3.RETURNS}]
    monkeypatch.setattr(store_settings, "_read", lambda b, t: pd.DataFrame(rows))
    got = v3.read_lines(None).set_index("entry_id")["pcs_per_box"].to_dict()
    assert got == {"a": "100", "b": "90", "c": "", "d": ""}


def test_apple_750gm_pack_27_dec():
    packs = v3.customer_packs(None, "PTP Bangalore", "Apple")
    assert packs[packs.index("500gm"):] == ["500gm", "750gm", "1Kg"]
    kind, size = v3.pack_info("750gm")[:2]
    assert kind == v3.pack_info("500gm")[0] and abs(size - 0.75) < 1e-9 and abs(v3.pack_info("500gm")[1] - 0.5) < 1e-9


def test_a_return_needs_its_customer_and_it_reaches_the_sheet_28_dec(tmp_path, monkeypatch):
    from core import indents, sheets
    line = {"production_date": "2026-12-28", "city": "PTP Bangalore", "facility": "F", "parent_sku": "Kiwi", "cux_pack": "3PC",
            "cux_packs": 40, "count_by": "packs", "executive": "A", "table_no": "1"}
    assert v3.errors({**line, "stock_type": v3.RETURNS}, ["F"]) == ["Customer name"]
    assert v3.errors({**line, "stock_type": v3.LEFTOVER}, ["F"]) == []          # only a return has a customer
    backend = sheets.LocalBackend(tmp_path)
    backend.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: backend)
    v3.add_line(backend, {**line, "stock_type": v3.RETURNS, "customer": "Swiggy"}, "a@x.com")
    v3.add_line(backend, {**line, "stock_type": v3.LEFTOVER}, "a@x.com")
    rows = [dict(zip(v3.RETURNS_HEAD, r)) for r in v3.returns_rows(backend, "Bangalore")]
    assert sorted(r["Customer Name"] for r in rows) == ["", "Swiggy"]
    assert v3.RETURNS_HEAD[3:7] == ["Production prod Classification", "Customer Name", "Customer Delivery Point", "Parent SKU Name"]


def test_box_kg_pcs_for_back_to_lot_and_gt_28_dec():
    line = {"stock_type": v3.VENDOR, "box_kg": 17.5, "pcs_per_box": 110, "boxes_moved": 3}
    c = v3.calc(line, {"left_box": 1, "left_pcs": 11, "gt_box": 1, "gt_kg": 2, "gt_pcs": 22})
    assert abs(c["left"] - 19.25) < 1e-9 and abs(c["gt"] - 23) < 1e-9 and c["back"] == ""


def test_the_whole_lot_can_go_back_28_dec():
    line = {"stock_type": v3.VENDOR, "box_kg": 17.5, "pcs_per_box": 110, "boxes_moved": 1}
    for d in ({"left_box": 1}, {"left_kg": 17.5}, {"left_pcs": 110}):
        c = v3.calc(line, d)
        assert c["back"] == "all" and c["sum"] is None and v3.submit_block(c, "", line) == ""
    c = v3.calc(line, {"left_box": 1, "gt_pcs": 5})
    assert "must be 0" in v3.submit_block(c, "", line)
    c = v3.calc(line, {"left_box": 2})
    assert c["back"] == "over" and "more than" in v3.submit_block(c, "", line)
    c = v3.calc(line, {"gt_box": 1})                 # a full box to GT: all accounted for, nothing for MT
    assert c["sum"] == 1 and c["eff"] == 0 and v3.submit_block(c, "", line) == ""


def test_boxes_reach_the_city_sheet_and_no_div0_28_dec():
    from core import auto_sheet
    import pandas as pd
    base = {"stock_type": v3.VENDOR, "production_date": "2026-12-28", "city": "PTP Bangalore", "parent_sku": "Apple",
            "origin": "NZ", "variety": "Queen", "size": "110C", "box_kg": 17.5, "pcs_per_box": 110, "saved_at": "2026-12-28T10:00"}
    a, b = dict(base, entry_id="a", table_no="1", boxes_moved=1), dict(base, entry_id="b", table_no="2", boxes_moved=2)
    saved = [r for x, d in ((a, {"left_box": 1}), (b, {"left_pcs": 11, "gt_box": 1, "gt_pcs": 4}))
             for r in v3._process_as_old(x, {"detail": d, "status": "submitted"})]
    r1, r2 = auto_sheet.new_rows(pd.DataFrame([v3._vendor_as_old(a), v3._vendor_as_old(b)]), pd.DataFrame(saved), "Bangalore")
    assert r1[22] == 1 and r1[38:42] == [""] * 4
    assert r2[24] == 11 and r2[25] == 1 and r2[27] == 4 and r2[38] == "=AI3/AH3"


def test_production_detail_table_row_28_dec():
    from pages_src import prod_v3 as page
    line = {"stock_type": v3.VENDOR, "parent_sku": "Apple", "box_kg": 17.5, "pcs_per_box": 110, "boxes_moved": 2}
    x = page.table_row(line, {"detail": {"rows": [{"pack": "2PC", "n": 50}], "gt_box": 1}, "status": "submitted"})
    assert x["mt"] == ["2PC × 50"] and x["gt_box"] == "1" and x["left_box"] == "" and x["status"] == "Submitted"
    x = page.table_row({"stock_type": v3.RETURNS, "parent_sku": "Apple", "customer": "Swiggy", "cux_pack": "2PC", "cux_packs": 10}, {})
    assert "Swiggy" in x["item"] and x["status"] == "Not started" and x["sum"] == ""


def test_who_entered_each_page_28_dec():
    import pandas as pd
    assert v3.stamp_text("2026-12-28T10:05:00+05:30", "vinay.kn@x.com")[1] == "28 Dec, 10:05 AM"
    assert v3.stamp_text("", "a@x.com") == ("", "") and v3.stamp_text("nan", "") == ("", "")
    df = pd.DataFrame([{"entry_id": "a", "saved_at": "2026-12-28T14:00", "saved_by": "two@x.com"},
                       {"entry_id": "a", "saved_at": "2026-12-28T12:00", "saved_by": "one@x.com"}])
    assert [b for _, b in v3.process_who(df)["a"]] == ["one@x.com", "two@x.com"] and v3.process_who(pd.DataFrame()) == {}


def test_summary_table_look_28_dec():
    import pandas as pd
    from pages_src import processed2 as page
    df = pd.DataFrame([{"#": "1", "Fruit": "Apple", "MT kg (K)": "", "Eff": "50%"}])
    h = page._sheet_html(df, {"Fruit": "fruit"}, {"Eff": page._pct_band}, freeze={"#": 34})
    assert "class=\"chip\"" in h and "class=\"pill\"" in h and "MT kg<small>K</small>" in h and "fz fe" in h


def test_a_return_has_its_delivery_point_28_dec(tmp_path, monkeypatch):
    from core import indents, sheets
    line = {"production_date": "2026-12-28", "city": "PTP Bangalore", "facility": "F", "parent_sku": "Kiwi", "cux_pack": "3PC",
            "cux_packs": 40, "count_by": "packs", "executive": "A", "table_no": "1", "stock_type": v3.RETURNS, "customer": "Swiggy"}
    assert v3.errors(line, ["F"], ["Swiggy WH1", "Swiggy WH2"]) == ["Customer delivery point"]
    assert v3.errors(line, ["F"], []) == []                      # a customer without a saved delivery point is not stuck
    assert v3.errors({**line, "customer_point": "Swiggy WH1"}, ["F"], ["Swiggy WH1"]) == []
    assert v3.cust_label({"customer": "Swiggy", "customer_point": "Swiggy WH1"}) == "Swiggy WH1"
    assert v3.cust_label({"customer": "Zomato", "customer_point": "Hyperpure HYD3"}) == "Zomato · Hyperpure HYD3"
    assert v3.cust_label({"customer": "Zepto"}) == "Zepto"       # lines saved before have none
    backend = sheets.LocalBackend(tmp_path)
    backend.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: backend)
    v3.add_line(backend, {**line, "customer_point": "Swiggy WH1"}, "a@x.com")
    row = dict(zip(v3.RETURNS_HEAD, v3.returns_rows(backend, "Bangalore")[0]))
    assert (row["Customer Name"], row["Customer Delivery Point"]) == ("Swiggy", "Swiggy WH1") and row["Entered by"]


def test_delivery_points_offered_for_a_return_28_dec():
    from pages_src import prod_v3 as page

    class M:
        def stores_for(self, city, customer):
            return {"Swiggy": ["Swiggy_WH_Dahisar", "swiggy_WH_Dahisar", "Swiggy - Mumbai"], "SL Veggies": ["More"], "KPN": ["KPN - Mumbai"]}.get(customer, [])
    assert page._points("PTP Mumbai", "", "Swiggy", M()) == ["Swiggy_WH_Dahisar"]      # once, and no stand-in name
    assert page._points("PTP Mumbai", "", "KPN", M()) == ["KPN - Mumbai"]              # the only one it has
    assert page._points("PTP Hyderabad", "SL Veggies", "SL Veggies", M()) == ["More", "Ratnadeep", "SL Veggies"]


def _fill(r, *v):
    for i, x in zip((v3.R_FRUIT, v3.R_PACK, v3.R_QTY, v3.R_UNIT, v3.R_BASE, v3.R_SAME, v3.R_CONV, v3.R_GT, v3.R_DUMP), v):
        r[i] = x


def test_the_new_returns_columns_29_dec(tmp_path, monkeypatch):
    from core import indents, sheets
    backend = sheets.LocalBackend(tmp_path)
    backend.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: backend)
    base = {"production_date": "2026-12-28", "city": "PTP Pune", "facility": "Waykar", "executive": "A", "table_no": "1",
            "stock_type": v3.RETURNS, "customer": "Zepto"}
    for x, d in (({"parent_sku": "Apple", "cux_pack": "5PC", "cux_packs": 40, "count_by": "packs"},
                  {"same": 20, "conv": [{"pack": "2PC", "n": 30}, {"pack": "", "n": None}], "gt": 30, "dump": 10}),
                 ({"parent_sku": "Grapes", "cux_pack": "250gm", "boxes_moved": 3, "box_kg": 5, "count_by": "vendor_lots"}, None),
                 ({"parent_sku": "Mandarin", "cux_pack": "1Box", "cux_packs": 12, "box_kg": 9, "count_by": "packs"}, {"same": 12})):
        line = v3.add_line(backend, {**base, **x}, "a@x.com")
        if d:
            v3.save_process(backend, line, d, "", "submitted", "a@x.com")
    rows = {r[v3.R_FRUIT]: dict(zip([h.replace("\n", " ") for h in v3.RETURNS_HEAD], r)) for r in v3.returns_rows(backend, "Pune")}
    a, g, m = rows["Apple"], rows["Grapes"], rows["Mandarin"]
    assert (a["Kg / Pcs per Box or Lot"], a["Qty (Cux lots)"], a["Qty (Vendor Lots)"]) == ("", 40, "")
    assert (a["MT Ready (Cux Lots)"], a["Back to MT (same pack)"], a["Converted into (pack x qty)"]) == (20, 100, "2PC x 30")
    assert (a["GT %"], a["Dump %"], a["MT Efficiency %"]) == (0.15, 0.05, 0.8)
    assert (g["Kg / Pcs per Box or Lot"], g["Qty (Cux lots)"], g["Qty (Vendor Lots)"], g["Came back / left over"]) == ("5 kg", "", 3, 15)
    assert g["MT Ready (Cux Lots)"] == "" and g["GT %"] == ""            # not processed yet
    assert (m["Kg / Pcs per Box or Lot"], m["MT Ready (Cux Lots)"], m["Back to MT (same pack)"]) == ("9 kg", 12, 108)
    assert all(len(r) == len(v3.RETURNS_HEAD) == 31 for r in rows.values())


def test_overall_returns_table_28_dec():
    def row(fruit, pack, n, unit, base, same, gt, st="Submitted", cust="Swiggy"):
        r = [""] * len(v3.RETURNS_HEAD)
        _fill(r, fruit, pack, n, unit, base, same, 0, gt, 0)
        r[v3.R_SUM], r[v3.R_STATUS], r[v3.R_CUST] = (same + gt) / base if st == "Submitted" else "", st, cust
        return r
    rows = [row("Avocados", "2PC", 100, "Pcs", 200, 196, 4), row("Avocados", "1PC", 50, "Pcs", 50, 0, 0, "Not started", "Zepto"),
            row("Grapes", "250gm", 40, "KG", 10, 5, 5)]
    a, g = v3.pack_category(rows)
    assert (a["Fruit"], a["Packs clubbed"], a["Customers"], a["Quantity"]) == ("Avocado", "1PC, 2PC", "Swiggy, Zepto", "250 pcs")
    assert (a["eff"], a["gt"], a["Status"]) == (0.98, 0.02, "1 submitted · 1 not started")      # a line not started is not in the %
    assert (g["Quantity"], g["eff"], g["dump"]) == ("10 kg", 0.5, 0)
    assert v3.pack_category([]) == []


def test_returns_by_customer_28_dec():
    def row(cust, point, fruit, pack, n, unit, base, same, conv, gt, dump, st="Submitted"):
        r = [""] * len(v3.RETURNS_HEAD)
        _fill(r, fruit, pack, n, unit, base, same, conv, gt, dump)
        r[v3.R_STATUS], r[v3.R_CUST], r[v3.R_POINT] = st, cust, point
        return r
    rows = [row("Zepto", "Z1", "Kiwi", "3PC", 10, "Pcs", 30, 0, 0, 0, 0, "Not started"), row("", "", "Apple", "1PC", 5, "Pcs", 5, 5, 0, 0, 0),
            row("Swiggy", "WH1", "Avocados", "2PC", 60, "Pcs", 120, 100, 10, 6, 4), row("Swiggy", "WH1", "Avocados", "2PC", 40, "Pcs", 80, 0, 0, 0, 0, "Not started"),
            row("Swiggy", "WH1", "Longan", "100gm", 100, "KG", 10, 9, 0, 1, 0)]
    out = v3.customer_returns(rows)
    assert [c["customer"] for c in out] == ["Swiggy", "Zepto", "Customer not entered"]
    avo = out[0]["items"][0]
    assert (avo["fruit"], avo["packs"], avo["back"], avo["mt"], avo["graded"], avo["pct"], avo["status"]) == \
        ("Avocado", 100, 200, 110, 120, 0.6, "In process")
    assert out[0]["tot"]["pcs"]["back"] == 200 and out[0]["tot"]["kg"]["graded"] == 10          # never pieces + kilos
    assert out[1]["items"][0]["graded"] == 0


def test_the_only_delivery_point_is_filled_in_28_dec():
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        from pages_src import prod_v3 as page

        class M:
            def customers(self, city):
                return ["KPN", "Swiggy"]

            def stores_for(self, city, customer):
                return {"Swiggy": ["Swiggy WH1", "Swiggy WH2"], "KPN": ["KPN store"]}.get(customer, [])
        st.session_state["out"] = page._customer_box("PTP Bangalore", "", M())
    at = AppTest.from_function(app).run()
    assert at.session_state["out"] == ("", "", [])
    at.selectbox[0].set_value("KPN").run()
    assert at.session_state["out"][:2] == ("KPN", "KPN store") and at.selectbox[1].disabled
    at.selectbox[0].set_value("Swiggy").run()
    assert at.session_state["out"][:2] == ("Swiggy", "") and not at.selectbox[1].disabled      # several = the person picks
    assert not at.exception


def test_gt_stock_in_boxes_29_dec():
    import pandas as pd
    day, city = "2026-12-28", "PTP Bangalore"
    base = {"production_date": day, "city": city, "saved_at": "2026-12-28T10:00:00", "saved_by": "a@b.c", "executive": "Vinay",
            "table_no": "3", "brand": "", "cux_pack": "", "cux_packs": "", "count_by": "", "boxes_moved": "", "returned_boxes": ""}
    apple = {**base, "stock_type": v3.VENDOR, "parent_sku": "Apple", "variety": "Gala", "origin": "Poland", "size": "113C",
             "box_kg": "18", "pcs_per_box": "113", "boxes_moved": "9"}
    pack = {**base, "stock_type": v3.RETURNS, "parent_sku": "Apple", "variety": "", "origin": "", "size": "", "box_kg": "", "pcs_per_box": ""}
    lines = [{**apple, "entry_id": "a"}, {**apple, "entry_id": "b"},
             {**pack, "entry_id": "c", "cux_pack": "1Box", "cux_packs": "2", "box_kg": "18"},
             {**pack, "entry_id": "d", "cux_pack": "2PC", "cux_packs": "10"},
             {**apple, "entry_id": "e", "production_date": "2026-12-27"}, {**apple, "entry_id": "f", "city": "PTP Mumbai"}]
    det = {"a": {"gt_kg": 66}, "b": {"gt_box": 1, "gt_kg": 6}, "c": {"gt": 36}, "d": {"gt": 5}, "e": {"gt_kg": 50}, "f": {"gt_kg": 50}}
    proc = {k: {"entry_id": k, "detail": v, "status": "draft", "comment": "", "saved_at": base["saved_at"], "saved_by": "a@b.c",
                "save_id": k} for k, v in det.items()}
    old = {**apple, "entry_id": "g", "production_date": "2026-12-20"}         # a lot saved on the earlier pages
    lots = pd.DataFrame([v3._vendor_as_old(old)])
    saved = pd.DataFrame(v3._process_as_old(old, {**proc["a"], "entry_id": "g"}))
    got = v3.gt_boxes({day}, city, lots, saved, pd.DataFrame(lines), proc)
    assert [(g["count"], g["per"], g["gt"], g["boxes"], g["loose"]) for g in got] == [
        ("113C", 18.0, 90.0, 5, 0.0),            # the same item twice on one table: both count, 66 + 24 kg = 5 boxes
        ("", 18.0, 36.0, 2, 0.0),                # returned in boxes: box size known, count not
        ("", 0.0, 5.0, None, 5.0)]               # 2PC packs: no count, no box size, so loose pieces
    assert v3.gt_boxes({"2026-12-01"}, city, lots, saved, pd.DataFrame(lines), proc) == []
    assert [(g["count"], g["gt"], g["boxes"]) for g in v3.gt_boxes({"2026-12-20"}, city, lots, saved, pd.DataFrame(lines), proc)] == [
        ("113C", 66.0, 3)]


def test_gt_from_returns_in_kg_and_mt_ready_30_dec():
    import pandas as pd
    day, city = "2026-12-29", "PTP Chennai"
    lot = {"production_date": day, "city": city, "stock_type": v3.VENDOR, "parent_sku": "Apple", "box_kg": "18", "pcs_per_box": "100", "boxes_moved": "3"}
    lots = pd.DataFrame([lot, {**lot, "pcs_per_box": "200", "boxes_moved": "1"}, {**lot, "pcs_per_box": "2"},      # "2C" = a slip
                         {**lot, "production_date": "2026-12-22", "pcs_per_box": "20"},                           # older than 7 days
                         {**lot, "city": "PTP Mumbai", "pcs_per_box": "50"},                                      # Chennai has its own
                         {**lot, "city": "PTP Mumbai", "parent_sku": "Kiwi", "box_kg": "10"},
                         {**lot, "parent_sku": "Blueberry", "box_kg": "1.5", "pcs_per_box": ""}])
    one = v3.piece_kg(lots, city, day)
    assert {k: round(v, 4) for k, v in one.items()} == {("Apple", "pcs"): 0.144, ("Kiwi", "pcs"): 0.1, ("Blueberry", "punnet"): 0.125}
    rows = [{"fruit": f, "unit": u, "gt": g} for f, u, g in (("Apple", "kg", 10.0), ("Apple", "pcs", 50.0), ("Blueberry", "punnet", 8.0),
                                                            ("Pear", "pcs", 6.0), ("Grapes", "kg", 4.8))]
    got = {g["fruit"]: (round(g["total"], 2), g["about"], g["left"]) for g in v3.gt_returns(rows, one)}
    assert got == {"Apple": (17.2, True, {}), "Blueberry": (1.0, True, {}), "Grapes": (4.8, False, {}), "Pear": (0.0, False, {"pcs": 6.0})}
    left = {"production_date": day, "city": city, "stock_type": v3.LEFTOVER, "parent_sku": "Apple", "cux_pack": "2PC", "count_by": ""}
    lines = pd.DataFrame([{**left, "entry_id": "a", "cux_packs": "33"}, {**left, "entry_id": "b", "cux_packs": "5"},
                          {**left, "entry_id": "c", "cux_packs": "9", "stock_type": v3.RETURNS}, {**left, "entry_id": "d", "cux_packs": "9", "city": "PTP Pune"}])
    proc = {"a": {"detail": {"same": 30, "gt": 6}}}
    assert v3.leftover_ready({day}, city, lines, proc) == {("Apple", "2PC", "pcs"): {
        "base": 76.0, "gt": 6.0, "dump": 0.0, "same": 60.0, "packs": 30.0, "open": 10.0}}
    assert v3.leftover_ready({day}, city, pd.DataFrame(columns=["entry_id"]), {}) == {}
