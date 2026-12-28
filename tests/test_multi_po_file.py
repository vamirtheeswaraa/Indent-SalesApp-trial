"""28 Dec (user): one Amazon Mumbai file with three POs, one per page, each for its own warehouse."""
import os
from pathlib import Path

import pandas as pd
import pytest

from core import multi_po_file as mf, po_reader

# The customer's PO is not kept in this public repo: set MULTI_PO_SAMPLE to a local copy to run the file test.
DATA = Path(os.environ.get("MULTI_PO_SAMPLE", "/nonexistent.pdf"))
STORES = ["LMH6-(Santhosh WH)", "LMH7-(Aegis WH, Adivali)", "LTH1-(Taloja Usatane)"]


@pytest.mark.skipif(not DATA.exists(), reason="sample PO not available")
def test_pages_split_into_their_own_pos():
    pos = po_reader.read_pdf_pos(DATA.read_bytes())
    assert [p.po_number for p in pos] == ["6IBYKKYZ", "2OSWTUFU", "1V1WQ7SW"]
    assert [p.total_qty for p in pos] == [572, 590, 552]
    assert [mf.site_store(p.text, STORES) for p in pos] == [STORES[1], STORES[2], STORES[0]]


def test_only_amazon_mumbai_and_no_guess():
    assert mf.on("PTP Mumbai", "Amazon") and not mf.on("PTP Delhi", "Amazon") and not mf.on("PTP Mumbai", "Zepto")
    assert mf.code_of("LMH6-(Santhosh WH)") == "LMH6" and mf.code_of("Reliance Eskimo") == ""
    assert mf.site_store("Somewhere else Pune 411001", STORES) == ""


def test_indent_of_the_point_on_the_day():
    df = pd.DataFrame([
        {"indent_id": "IN-1", "delivery_date": "2026-12-28", "city": "PTP Mumbai", "customer": "Amazon",
         "store": "LMH7-(Aegis WH, Adivali)", "status": "Frozen"},
        {"indent_id": "IN-2", "delivery_date": "2026-12-28", "city": "PTP Mumbai", "customer": "Amazon",
         "store": "LMH7-(Aegis WH, Adivali)", "status": "Submitted"},
        {"indent_id": "IN-3", "delivery_date": "2026-12-27", "city": "PTP Mumbai", "customer": "Amazon",
         "store": "LTH1-(Taloja Usatane)", "status": "Submitted"}])
    assert mf.find_indent(df, "PTP Mumbai", "Amazon", STORES[1], "2026-12-28") == "IN-2"
    assert mf.find_indent(df, "PTP Mumbai", "Amazon", STORES[2], "2026-12-28") == ""
