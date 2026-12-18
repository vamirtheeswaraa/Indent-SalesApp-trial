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
        {"indent_id": "IN-1", "parent_sku": "Apple", "qty": 10, "customer_sku_name": "1Box - Apple", "lot": "Box"},
        {"indent_id": "IN-2", "parent_sku": "Apple", "qty": 5, "customer_sku_name": "1Box - Apple", "lot": "Box"},
        {"indent_id": "IN-2", "parent_sku": "Kiwi", "qty": 0, "customer_sku_name": "1Box - Kiwi", "lot": "Box"},
        {"indent_id": "IN-3", "parent_sku": "Avocado", "qty": 7, "customer_sku_name": "1Tray - Avocado",
         "lot": "Tray"},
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


def _opts(spec, kg=None):
    return {"Any": {"spec": spec, "unit": "Box", "box_kg": kg}}


def test_boxes_piece_pack_uses_the_average_count():
    # KPN, 14 Dec: 4000 packs of 5 = 20,000 pcs; counts 100 / 113 -> average 106.5 -> 188 boxes, never 4000
    assert dashboard.line_boxes("5Pc - Orange Mandarin (Pack of 5)", "Pcs", "Mandarin", 4000,
                                opts=_opts(["100", "113"])) == (188, "100C / 113C")
    # no count anywhere -> not worked out
    assert dashboard.line_boxes("5Pc - Orange Mandarin (Pack of 5)", "Pcs", "Mandarin", 4000)[0] is None


def test_boxes_typed_spec_wins_and_a_part_box_is_a_whole_box():
    b, spec = dashboard.line_boxes("2PC - Apple Gala", "Pcs", "Apple", 93, "33C/36C / 225 g",
                                   _opts(["27", "30"]), "PTP Bangalore")
    assert (b, spec) == (6, "33C / 36C")          # 186 pcs / 34.5 = 5.4 -> 6
    # a weight range is not a count
    b, _ = dashboard.line_boxes("2PC - Snacky Apple", "Pcs", "Apple", 536, "163 / 200-250 g · Foam",
                                _opts(["100"]), "PTP Bangalore")
    assert b == 7                                  # 1072 / 163


def test_boxes_kg_gram_blueberry_and_box_lines():
    assert dashboard.line_boxes("1Kg - Nectr Royal Gala", "Kg", "Apple", 754, opts=_opts(["100"], 18))[0] == 42
    assert dashboard.line_boxes("250gm - Grapes Red Globe", "Pack", "Grapes", 82, opts=_opts([], 4.5))[0] == 5
    assert dashboard.line_boxes("250gm - Grapes Red Globe", "Pack", "Grapes", 82)[0] is None
    assert dashboard.line_boxes("125gm - Blueberry Imported", "Pack", "Blueberry", 176)[0] == 15
    assert dashboard.line_boxes("1Box - Envy Apple", "Box", "Apple", 840)[0] == 840


def test_build_lists_each_indent_with_its_boxes_and_lines():
    lines = pd.DataFrame([
        {"indent_id": "IN-2", "parent_sku": "Orange", "qty": 93, "customer_sku_name": "2PC - Orange Imported",
         "lot": "Pcs", "lot_size": "2 Pcs", "remarks": "33C/36C", "city": "PTP Bangalore"},
        {"indent_id": "IN-3", "parent_sku": "Mandarin", "qty": 10, "customer_sku_name": "5Pc - Mandarin",
         "lot": "Pcs", "lot_size": "5 Pcs", "remarks": "", "city": "PTP Bangalore"}])
    d = dashboard.build(dashboard.in_range(_summ(), "2026-12-11", "2026-12-11"), lines, _po(),
                        opts_for=lambda r: {})
    z = d["blocks"][0]
    assert (z["boxes"], z["nospec"], z["categories"]) == (6, 1, 2)
    assert [(i["id"], i["boxes"], i["nospec"], i["categories"], i["waiting"], i["pos"]) for i in z["list"]] == [
        ("IN-2", 6, 0, 1, True, 0), ("IN-3", 0, 1, 1, False, 1)]
    assert z["list"][0]["lines"][0] == {"name": "2PC - Orange Imported", "variety": "", "lot": "2 Pcs", "qty": 93.0,
                                        "spec": "33C / 36C", "boxes": 6}


def test_boxes_kiwi_box_is_100_pieces_and_pack_of_n_is_pieces():
    # Chennai, 14 Dec: '36C' typed on Kiwi matched the mapping's '36mm' and gave no box
    b, spec = dashboard.line_boxes("3Pc - Kiwi Green", "Pcs", "Kiwi", 150, "36C/ I KIWI PACKED",
                                   _opts(["33mm", "36mm"]), "PTP Chennai")
    assert (b, spec) == (5, "36mm · 100 pcs box")        # 450 pcs / 100
    assert dashboard.line_boxes("Kiwi Green (Pack of 3) - FK - Grade A", "Pack", "Kiwi", 70, "36C")[0] == 3


def test_box_sku_shows_its_spec_not_just_box():
    assert dashboard.line_boxes("1Box - Apple RD", "Box", "Apple", 200, "100C / shiny", _opts(["80", "100"]),
                                "PTP Mumbai") == (200, "100C")
    assert dashboard.line_boxes("18Kg Box - Apple Royal Gala", "Box", "Apple", 50, "", _opts(["90", "100"])) == (
        50, "90C / 100C")
    assert dashboard.line_boxes("1Box - Envy Apple", "Box", "Apple", 840) == (840, "box")
