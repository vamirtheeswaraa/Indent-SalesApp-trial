"""27 Dec (user): the lot summary PDF: short one-line heads, readable size, split by the number of delivery points."""
import pandas as pd

from core import lot_pdf


def test_short_names():
    f = lot_pdf.short_point
    assert f("Swiggy\nWH1") == "SW1" and f("Swiggy\nCold RoomWF_PTP") == "SW-Cold"
    assert f("Zepto\nCholappanahalli") == "Zep-Cho" and f("Zepto\nMH3 - Patancheru") == "Zep-MH3"
    assert f("More\nBLR EKRAJPURA") == "More-Ekr" and f("Zomato\nCPC-NOIDA2") == "Zom-NOIDA2"
    assert f("Metro\nBLR") == "Metro" and f("KPN\nChennai", "PTP Chennai") == "KPN" and f("Trent") == "Trent"
    assert lot_pdf.short_facility("PTP_Cheemchandra") == "Cheem"
    assert lot_pdf.short_facility("PTP_Fusion_Huskur") == "Fusion"


def test_short_names_never_clash():
    names = ["Zepto\nGurgaon Day", "Zepto\nGurgaon Night", "Zepto\nGurukul", "A B\nx1", "A B\nx1 "]
    got = lot_pdf._unique(names, lot_pdf.short_point)
    assert len(set(got.values())) == len(names)


def test_split_by_room():
    assert lot_pdf.split(["a"] * 4, 80, 100, 150, 60, 20) == [4]
    got = lot_pdf.split(["a", "b", "b", "c", "c", "d", "e"], 40, 100, 150, 60, 20)
    assert sum(got) == 7 and len(got) == 2 and got[0] <= 5 and got[1] <= 3
    big = lot_pdf.split([str(i) for i in range(24)], 40, 160, 180, 40, 17)
    assert sum(big) == 24 and big[0] <= 9 and big[-1] <= 2


def test_pdf_keeps_every_number_and_the_table():
    from pages_src.production import _estimate_pdf
    pts = [f"Zepto\nStore{i}" for i in range(14)]
    row = {"No.": "1", "Facility": "PTP_Cheemchandra", "Parent SKU": "Apple", "Variety": "Gala", "Customer lot": "1PC",
           "Spec": "120C", "Country": "Brazil, Chile, Italy, South Africa, Turkey", **{p: str(700 + i) for i, p in enumerate(pts)},
           "Total packs": "9,891", "Need": "9,891 pcs", "≈ Boxes / Trays": "≈ 83 Box", "Remarks": "foam"}
    tot = {**row, "No.": "", "Facility": "", "Parent SKU": "Total Apple", "Variety": "", "Customer lot": "", "Spec": "",
           "Country": "", "Remarks": ""}
    df = pd.DataFrame([row, tot])
    before = list(df.columns)
    data = _estimate_pdf("Production estimate", "x", [("Lot summary · PTP Bangalore", "", df)])
    assert list(df.columns) == before                      # the page's table is not changed
    import io

    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join(p.extract_text() for p in pdf.pages)
        first = pdf.pages[0].extract_text()
        assert min(c["size"] for p in pdf.pages for c in p.chars) >= 7.4
    assert "what to make" in first and "9,891 pcs" in first and "83 Box" in first and "foam" in first   # needed first
    assert "packs per customer" in text
    assert all(str(700 + i) in text for i in range(14))
