"""26 Dec (user): VH WAYKAR (Pune): one file, every company a delivery point with its own indent."""
import io
from pathlib import Path

import openpyxl

from core import config, masters, new_skus, preprod
from core.models import IndentHeader
from pages_src import zepto_multi as z

DATA = (Path(__file__).parent / "data" / "vh_waykar_indent.xlsx").read_bytes()
HDR = IndentHeader("2026-12-26", "PTP Pune", "VH WAYKAR", "", "10:00", "Waykar")


def test_the_file_is_split_by_company():
    f = z.read_company(DATA, "PTP Pune")
    assert {c: (sum(1 for q in v if q), sum(v)) for c, v in f.qty.items()} == {
        "Swiggy": (1, 452), "Blinkit": (3, 210), "Zepto": (11, 1320), "Amazon": (1, 100)}
    assert f.day == "2026-12-26" and f.total == 2082 and not f.other and len(f.names) == 16
    assert f.names[0] == "Avocado - 1 PCS" and f.remarks[0] == "AVOCADO TANZANIA - 22C / 24C"
    assert preprod.typed_counts(f.remarks[0], parent="Avocado") == ["22", "24"]


def test_fruit_and_variety_come_from_the_spec():
    m = masters.load_masters()
    f = z.read_company(DATA, "PTP Pune")
    got = {i.sku: i for i in new_skus.read_items(m, HDR.city, HDR.customer, f.names, f.codes, {}, f.remarks)}
    assert got["3PC - Baby Orange"].parent == "Mandarin"
    assert got["2PC - Apple Snacky"].variety == "Gala" and got["2PC - Apple Washington"].variety == "RD"
    assert got["2PC - Apple Queen"].variety == "Queen"             # the name wins
    assert "1PC - Avocado" in got


def test_companies_become_delivery_points():
    m = masters.load_masters()
    where, new = z.company_points(m, HDR, ["Swiggy", "Zepto", z.NO_COMPANY])
    assert where == {"Swiggy": "Swiggy", "Zepto": "Zepto", z.NO_COMPANY: ""} and new == ["Swiggy", "Zepto"]
    m2 = z.with_points(m, HDR, new)
    assert {"Swiggy", "Zepto"} <= set(m2.stores_for(HDR.city, HDR.customer))
    assert z.company_points(m2, HDR, ["SWIGGY"]) == ({"SWIGGY": "Swiggy"}, [])


def test_a_spec_column_another_city_and_no_company():
    wb = openpyxl.Workbook()
    for r in (["LOCATION", "COMPANY NAME", "PRODUCT NAME", "SPECIFICATIONS / ORIGIN", "SPEC", "UOM", "INDENT QTY"],
              ["PUNE", "ZEPTO", "KIWI", "KIWI IRAN", "36C", "2 PCS", 5], ["MUMBAI", "ZEPTO", "KIWI", "", "", "2 PCS", 7],
              ["PUNE", None, "PEAR", "", "", "2 PCS", 3], ["PUNE", "ZEPTO", "PLUM", "", "", "250 GM", 0]):
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    f = z.read_company(buf.getvalue(), "PTP Pune")
    assert f.remarks == ["36C / KIWI IRAN", ""] and f.other == ["Kiwi - 2 PCS (MUMBAI)"]
    assert f.qty == {"Zepto": [5, 0], z.NO_COMPANY: [0, 3]}
    assert z.read_company(b"not a file", "PTP Pune") is None


def test_only_for_this_customer():
    assert config.company_file_customer("vh waykar") and not config.company_file_customer("Zepto")
    assert z.applies(HDR) and not z.applies(IndentHeader("2026-12-26", "PTP Pune", "Swiggy", "", "10:00", "Waykar"))
