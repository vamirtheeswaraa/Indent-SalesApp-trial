"""11 Dec: Bangalore Zepto template (one qty column per store) -> one indent per store, per facility."""
from pathlib import Path

import pandas as pd

from core import config, indents, zepto_blr as z
from core.models import IndentHeader

DATA = Path(__file__).parent / "data"
FACS = ["PTP_Cheemchandra", "PTP_Spar", "PTP_Fusion_Huskur"]
STORES = ["Zepto - Yalachanayakanapura", "Zepto - Cholappanahalli", "Zepto - Nelamangala", "Zepto - Nelamgala (New)"]


def test_reads_the_cheemasandra_template():
    f = z.read((DATA / "zepto_blr_cheemasandra.xlsx").read_bytes())
    assert f.day == "2026-12-12" and z.facility_of(f.title, FACS) == "PTP_Cheemchandra"
    assert list(f.qty) == ["CHOLAPPANAHALLI", "YALACHANAYAKANAPURA"]
    assert sum(f.qty["CHOLAPPANAHALLI"]) == 278 and sum(f.qty["YALACHANAYAKANAPURA"]) == 1193
    assert len(f.names) == 14 and "Bloom Kiwi Sungold Imported (New Zealand)" not in f.names   # 0 + 0: left out
    assert f.lines[0] == "Apple Green Imported (Granny Smith) - 2 PIECE" and f.note[0] == "280-330 g · Foam"
    assert "Blueberry Imported - 125 GRAM" in f.lines and set(f.spec) == {""}


def test_reads_the_fusion_template():
    f = z.read((DATA / "zepto_blr_fusion.xlsx").read_bytes())
    assert z.facility_of(f.title, FACS) == "PTP_Fusion_Huskur"
    assert sum(f.qty["CHOLAPPANAHALLI"]) == 0 and sum(f.qty["YALACHANAYAKANAPURA"]) == 1611
    assert f.note[1] == "280-330 g · Bloom sticker (BIG) · Foam"


def test_store_columns_and_facility_words():
    assert z.store_of("CHOLAPPANAHALLI", STORES) == "Zepto - Cholappanahalli"
    assert z.store_of("yalachankanapura", STORES) == "Zepto - Yalachanayakanapura"      # spelling slip
    assert z.store_of("WHITEFIELD", STORES) == ""
    assert z.facility_of("ZEPTO INDENT", FACS) == "" and z.facility_of("Zepto indent (Spar)", FACS) == "PTP_Spar"


def test_other_files_are_not_taken():
    assert z.read(b"not an excel file") is None
    assert z.read((DATA / "zepto_mumbai_mh1_mh2.xlsx").read_bytes()) is None


def test_remark_is_spec_then_note():
    from core import preprod
    r = z.remark("100 count", "280-330 g · Foam")
    assert r == "100 count / 280-330 g · Foam" and preprod.spec_text(r) == "100C"
    assert z.remark("36C", "") == "36C"


def test_one_indent_per_facility_for_the_same_store():
    df = pd.DataFrame([{"indent_id": "IN-001", "version": 1, "status": "Submitted", "delivery_date": "2026-12-12",
                        "city": "PTP Bangalore", "customer": "Zepto", "store": "Zepto - Yalachanayakanapura",
                        "facility": "PTP_Cheemchandra", "customer_city": ""}])
    h = IndentHeader("2026-12-12", "PTP Bangalore", "Zepto", "Zepto - Yalachanayakanapura", "10:00", "PTP_Cheemchandra")
    assert config.facility_split("PTP Bangalore") and not config.facility_split("PTP Mumbai")
    assert indents.find_duplicate(df, h) == "IN-001"
    fusion = IndentHeader(**{**h.to_dict(), "facility": "PTP_Fusion_Huskur"})
    assert indents.find_duplicate(df, fusion) is None
