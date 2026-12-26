"""Zomato Hyperpure PO (same layout in every city): lines, PO number, delivery date, total."""
from pathlib import Path

from core import po_reader

PDF = Path(__file__).parent / "data" / "zomato_hyperpure_po.pdf"


def test_reads_zomato_hyperpure_po():
    r = po_reader.read_pdf(PDF.read_bytes())
    assert r.po_number == "CPCTG27-PO-4892024"
    assert r.delivery_date == "2026-12-15"
    assert r.total == 16745
    assert r.checks == []
    got = [(x.code, x.qty, x.unit_cost, x.value) for x in r.lines]
    assert got == [("147066", 50, 75, 3750), ("141855", 200, 55, 11000), ("160030", 35, 57, 1995)]
    assert r.lines[0].name == "BH-Avocado Hass - Tanzania, 1 Piece (150 - 200 gm)"
