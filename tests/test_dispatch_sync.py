from core import dispatch_sync as ds


def row(day, cust, point, sku, ind, po, diff, status, var=""):
    vals = [day, "PTP Bangalore", "PTP_Cheemchandra", cust, point, "Kiwi", sku, var, "Pcs", "2 Pcs", "33mm", ind, po, diff]
    return {"key": ds.key(day, cust, point, sku, var), "values": vals, "status": status}


def test_new_rows_go_under_last_used_and_existing_only_update():
    d = ds.serial("2026-11-24")
    existing = ds.widen([[d, "PTP Bangalore", "Swiggy", "Swiggy WH2", "Kiwi", "2PC - Kiwi", "", "Pcs", "2 Pcs", "33mm", 10, "", ""],
                [d, "PTP Bangalore", "Zepto", "Zepto - A", "Kiwi", "1Pack - Kiwi", "", "Pcs", "2 Pcs", "33mm", 5, 5, 0],
                ["", "", "", "", "", "", "", "", "", "", "", "", ""]])
    new = [row("2026-11-24", "Swiggy", "Swiggy WH2", "2PC - Kiwi", 10, 8, -2, "PO lower"),
           row("2026-11-24", "Zepto", "Zepto - A", "1Pack - Kiwi", 5, 5, 0, "Match"),
           row("2026-11-24", "Trent", "Trent", "1Pc Blueberry Pack", 375, "", "", "No PO yet")]
    p = ds.plan(existing, new, {d}, {"ptp bangalore"})
    assert [(r, s) for r, _, s in p["update"]] == [(2, "PO lower"), (3, "Match")]   # facility filled in
    assert p["append_at"] == 4 and len(p["append"]) == 1
    assert p["append"][0][0][3] == "Trent"


def test_item_gone_from_indent_keeps_row_with_zero():
    d = ds.serial("2026-11-24")
    existing = ds.widen([[d, "PTP Bangalore", "More", "More_BLR", "Kiwi", "2PC - Kiwi", "", "Pcs", "2 Pcs", "33mm", 10, "", ""]])
    p = ds.plan(existing, [], {d}, {"ptp bangalore"})
    (r, vals, status), = p["update"]
    assert r == 2 and vals[11] == 0 and vals[13] == "" and status == ""
    assert not p["append"]


def test_other_days_and_cities_untouched():
    d = ds.serial("2026-11-20")
    existing = ds.widen([[d, "PTP Bangalore", "More", "More_BLR", "Kiwi", "2PC - Kiwi", "", "Pcs", "2 Pcs", "33mm", 10, "", ""]])
    p = ds.plan(existing, [], {ds.serial("2026-11-24")}, {"ptp bangalore"})
    assert not p["update"] and not p["append"]


def test_serial_reads_iso_and_numbers():
    assert ds.serial("2026-11-24") == ds.serial(46350) or ds.serial("2026-11-24") > 46000
    assert ds.serial(46350.0) == 46350


def test_facility_column_layouts():
    assert ds.has_facility(["Date", "City", "Facility", "Customer"]) and not ds.has_facility(["Date", "City", "Customer"])
    assert ds.widen([[1, "PTP Bangalore", "More", "x"]]) == [[1, "PTP Bangalore", "", "More", "x"]]


def test_chennai_has_its_own_ops_sheet():
    from core import dispatch_sync as ds
    t = {x["cities"][0]: x for x in ds.targets()}
    assert set(t) >= {"PTP Bangalore", "PTP Mumbai", "PTP Chennai"}
    c = t["PTP Chennai"]
    assert c["id"] == "1VsNX9K8JtMGpixbbUIoQwdABUtyiTVQ3pnxeSLZk4j4" and c["gid"] == 339596934
    assert c["from"] == "2026-12-13" and c.get("all_days") and c["id"] != t["PTP Bangalore"]["id"]


def test_delhi_has_its_own_ops_sheet():
    from core import dispatch_sync as ds
    t = {x["cities"][0]: x for x in ds.targets()}
    d = t["PTP Delhi"]
    assert d["id"] == "1cI5VH3TbesdYvlqNDrmog8d6916J58V4SmOz0_vMERI" and d["gid"] == 339596934
    assert d["from"] == "2026-12-14" and d.get("all_days") and d["id"] != t["PTP Chennai"]["id"]


def test_hyderabad_has_its_own_ops_sheet_and_production_tab():
    from core import auto_sheet as a
    from core import dispatch_sync as ds
    t = {x["cities"][0]: x for x in ds.targets()}
    h = t["PTP Hyderabad"]
    assert h["id"] == "1zkGzZh5JDm-nlg0E7l7YSYg4wUSTMyQRVMpzuia4dY4" and h["gid"] == 339596934
    assert h["from"] == "2026-12-15" and h.get("all_days")
    assert a.new_targets()["Hyderabad"] == {"id": "1zz1Bsr-Yje4i2MZT2NrlMr2SZIO9rfd7Y9vrN6K1v7M", "tab": "Auto New"}


def test_new_rows_get_the_formulas_of_the_rows_above():
    """20 Dec: rows the app adds carry the team's formulas down; typed values are not copied."""
    from core import dispatch_sync as ds
    assert ds.shift_formula("=Q1029+R1029+S1029", 1029, 1040) == "=Q1040+R1040+S1040"
    assert ds.shift_formula("=O10-P10+$A$10+B100+SUM(C1:C10)", 10, 25) == "=O25-P25+$A$10+B100+SUM(C1:C25)"
    block = [[60, "=Q8+R8+S8", 1, "", "", "=O8-P8"], [150], []]          # rows 8, 9, 10
    got = ds.carried(block, 8, [11, 12])
    assert got == {(11, 1): "=Q11+R11+S11", (11, 5): "=O11-P11", (12, 1): "=Q12+R12+S12", (12, 5): "=O12-P12"}
    assert ds.carried([[5, "x"], []], 8, [10]) == {}

    import pytest
    pytest.importorskip("gspread")

    class WS:
        row_count, col_count = 1000, 27
        def __init__(self): self.sent, self.asked = [], []
        def get(self, rng, **kw):
            self.asked.append((rng, kw)); return [[]] * 6 + [[60, "=Q8+R8+S8", 1, "", "", "=O8-P8"]]
        def batch_update(self, data, value_input_option=None): self.sent.append(data)
        def batch_format(self, f): pass
    ws = WS()
    vals = ["2026-12-20", "PTP Bangalore", "F", "Zepto", "S", "Kiwi", "3PC - Kiwi", "", "Pcs", "3 Pcs", "33C", 5, "", ""]
    ds.write(ws, {"update": [], "append_at": 9, "append": [(vals, "")]}, True)
    assert ws.asked[0][0] == "O2:AA8" and ws.asked[0][1]["value_render_option"] == "FORMULA"
    assert ws.sent[1] == [{"range": "P9", "values": [["=Q9+R9+S9"]]}, {"range": "T9", "values": [["=O9-P9"]]}]


def test_pune_has_its_own_ops_sheet():
    """26 Dec (user): Pune's FF tracker, only PTP Pune lines, every day from 26 Dec."""
    from core import dispatch_sync as ds
    t = {x["cities"][0]: x for x in ds.targets()}
    p = t["PTP Pune"]
    assert p["id"] == "1V1CzECUTN10QIvjZPd0nMf5skUD0SLIhS9kzv2CPk5A" and p["gid"] == 339596934
    assert p["from"] == "2026-12-26" and p.get("all_days")
    assert len({x["id"] for x in ds.targets()}) == len(ds.targets())


def test_coimbatore_has_its_own_ops_sheet():
    """26 Dec (user): Coimbatore's FF tracker, only PTP Coimbatore lines, every day from 26 Dec."""
    from core import dispatch_sync as ds
    p = {x["cities"][0]: x for x in ds.targets()}["PTP Coimbatore"]
    assert p["id"] == "1fSiBEFa-TsdovX4lMik4yM3WChwxe1jyfOu1HoNl2HA" and p["gid"] == 339596934
    assert p["cities"] == ["PTP Coimbatore"] and p["from"] == "2026-12-26" and p.get("all_days")
