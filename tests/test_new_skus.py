"""23 Dec (user): every indent Excel adds a new SKU name to the list and takes the spec from its remarks column."""
import io

import openpyxl
import pandas as pd
import pytest

from core import indents, masters, new_skus, order_reader
from core.masters import Masters
from core.models import IndentHeader, IndentLine

CITY, CUST = "PTP Chennai", "Zepto"
ROWS = [(CITY, CUST, "Kiwi", "3Pc - Kiwi Green", ""), (CITY, CUST, "Avocado", "1PC - Avocado Hass Imported", ""),
        (CITY, CUST, "Apple", "3Pc - Imported Daily Apple (450 - 500 g)", ""),
        (CITY, CUST, "Apple", "2Pc - Apple Royal Gala Imported", "Gala"),
        (CITY, CUST, "Mandarin", "3Pc - Baby Orange (Mandarin)", ""),
        ("PTP Bangalore", CUST, "Mandarin", "2Pc - Bloom Baby Orange (Mandarin)", "")]


def _m() -> Masters:
    sku = pd.DataFrame(ROWS, columns=["City", "Customer", "Parent SKU", "Customer SKU Name", "Variety"])
    for c in ("Lot", "Active", "Origin", "Size"):
        sku[c] = ""
    stores = pd.DataFrame([(CITY, CUST, "Zepto MH1")], columns=["City", "Customer", "Store Name"])
    return Masters(sku, stores, pd.DataFrame(columns=["Parent SKU", "Variety"]), pd.DataFrame())


def _read(*names, links=None):
    return new_skus.read_items(_m(), CITY, CUST, list(names), [""] * len(names), links or {})


def test_same_check_new_and_red():
    a = _read("Kiwi Green - 3 Piece", "Avocado Hass Imported - 1U", "Imported Apple Bites - 3Pcs",
              "Bloom Baby Orange (Mandarin) - 2Pcs", "Rambutan Imported - 200 g")
    assert [i.how for i in a] == ["same", "same", "check", "new", "red"]
    assert a[1].sku == "1PC - Avocado Hass Imported"
    assert a[2].sku == a[2].shown == "" and a[2].close == "3Pc - Imported Daily Apple (450 - 500 g)"    # never guessed
    assert a[2].own == "3PC - Imported Apple Bites"
    assert a[3].sku == "2Pc - Bloom Baby Orange (Mandarin)" and a[3].parent == "Mandarin"   # Bangalore's spelling
    assert a[4].sku == "" and a[4].own == ""
    opts = new_skus.options(_m(), CITY, CUST, a)
    assert opts[:2] == ["＋ New · 3PC - Imported Apple Bites", "＋ New · 2Pc - Bloom Baby Orange (Mandarin)"]
    assert a[3].shown == opts[1] and new_skus.picked(opts[0]) == a[2].own and new_skus.picked(ROWS[0][3]) == ROWS[0][3]
    r = new_skus.new_row(_m(), CITY, CUST, new_skus.picked(opts[0]), a[2], "138C/150C")
    assert r["Parent SKU"] == "Apple" and r["Variety"] == ""          # chosen as new: the variety is still asked


def test_new_apple_must_be_given_a_variety_unless_the_name_says_it():
    a, b = _read("Crunchy Apple Box Special - 6 pcs", "Bloom Apple Granny Smith - 2 pcs")
    m = _m()
    assert a.how == "new" and a.variety == "" and m.needs_variety(a.parent)
    assert b.how == "new" and b.variety == "Granny Smith"
    r = new_skus.new_row(m, CITY, CUST, a.sku, a, "125C / shiny")
    assert r["Variety"] == "" and r["needs_variety"] and r["Spec"] == {"Spec-Size": "125C"} and r["Lot"] == "Pcs"
    assert new_skus.new_row(m, CITY, CUST, "3Pc - Kiwi Green", a) is None       # ours: nothing to add
    h = IndentHeader("2026-12-24", CITY, CUST, "Zepto MH1", "10:00")
    line = lambda v: IndentLine(parent_sku="Apple", customer_sku_name=a.sku, variety=v, lot="Pcs", qty=5, price=1)  # noqa: E731
    m2 = new_skus.with_new(m, CITY, CUST, [r])
    assert any("mapped" in e for e in indents.validate(h, [line("Gala")], m))
    assert indents.validate(h, [line("Gala")], m2) == []
    assert any("variety" in e for e in indents.validate(h, [line("")], m2))


@pytest.mark.parametrize("head,want", [(["productname", "uom", "remarks"], [2]), (["name", "spec", "remark"], [1, 2]),
                                       (["name", "specialprice", "mh1", "supplytype"], []),
                                       (["name", "customerremarks"], [1]), (["cuxexpectedqualityvarietyspec"], [0])])
def test_spec_and_remark_columns(head, want):
    assert new_skus.remark_columns(head) == want


def _file(*rows) -> bytes:
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_the_store_file_and_a_plain_file_give_the_remark():
    from pages_src import zepto_multi
    f = zepto_multi.read(_file(["EAN", "Product Name", "UOM", "MH1", "MH3", "Remarks"],
                               [1, "Kiwi Green", "3 Piece", 5, 6, "36C  PACKED"], [2, "Avocado", "1U", 5, 0, None]))
    assert f.remarks == ["36C PACKED", ""]
    r = order_reader._excel(_file(["Item", "Qty", "Spec", "Remarks"], ["Kiwi Green 3 pcs", 5, "36C", "shiny"]), "")
    assert r.lines[0].remark == "36C / shiny" and r.lines[0].qty == 5


def test_adding_writes_both_tabs_once(monkeypatch, tmp_path):
    wrote = []
    monkeypatch.setattr(masters, "clear_cache", lambda: None)
    monkeypatch.setattr(masters, "load_masters", _m)
    monkeypatch.setattr(new_skus.master_add, "add_items", lambda b, c, cu, items, u: wrote.append(items))
    it = _read("Bloom Baby Orange (Mandarin) - 2Pcs")[0]
    row = new_skus.new_row(_m(), CITY, CUST, it.sku, it, "65 mm")
    assert new_skus.add(None, CITY, CUST, [row, row], "u") == [it.sku] and len(wrote[0]) == 1
    assert row["Spec"] == {"Spec-Size": "65mm"}
    assert new_skus.add(None, CITY, CUST, [{**row, "Customer SKU Name": "3Pc - Kiwi Green"}], "u") == []
