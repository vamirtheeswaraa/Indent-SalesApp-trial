"""Flipkart PO export (CSV): PO_ID, Sku Name, POQuantity, PurchasePrice (24 Dec). Made-up sample data."""
from pathlib import Path

from pages_src import indent_actions as ia

DATA = Path(__file__).parent / "data" / "flipkart_po_export.csv"


def test_flipkart_csv_po_is_read():
    r = ia.read_sheet(DATA.read_bytes(), "csv")
    assert r.po_number == "1000001"
    assert r.delivery_date == "2026-01-11"
    got = [(x.code, x.name, x.qty, x.unit_cost) for x in r.lines]
    assert got == [("900001", "Green Kiwi", 10, 20), ("900002", "Avocado Pcs - FK", 5, 50),
                   ("900003", "Mandrain Orange (KG)-FK", 2.5, 100),
                   ("900004", "Blueberry (125 gm Pack) (PCS) - FK", 3, 103.5)]
    assert round(sum(x.value for x in r.lines), 2) == 1010.5
