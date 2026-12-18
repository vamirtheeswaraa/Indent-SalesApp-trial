"""7 Dec: Zepto Mumbai file with one qty column per store (MH-1, MH-2) -> one indent per store."""
from pathlib import Path

from pages_src import zepto_multi as z

DATA = Path(__file__).parent / "data" / "zepto_mumbai_mh1_mh2.xlsx"


def test_reads_both_store_columns():
    f = z.read(DATA.read_bytes())
    assert list(f.qty) == ["MH-1", "MH-2"] and len(f.names) == 7
    assert sum(f.qty["MH-1"]) == 266 and sum(f.qty["MH-2"]) == 420
    assert f.names[3] == "Kiwi Green - 3 PIECE" and f.codes[3] == "40022003"


def test_store_columns_map_to_the_zepto_stores():
    stores = ["Zepto MH1", "Zepto MH2", "Zepto Nashik(Vashimkt)", "Zepto - Mumbai"]
    assert z.store_of("MH-1", stores) == "Zepto MH1" and z.store_of("MH-2", stores) == "Zepto MH2"
    assert z.store_of("MH-3", stores) == ""


def test_lines_match_our_names():
    f = z.read(DATA.read_bytes())
    ours = ["2PC - Apple Granny Smith", "3Pc - Kiwi Green", "1PC - Avocado Hass Imported"]
    got = z.match(f.names, f.codes, ours, {"40022289": "2PC - Apple Granny Smith"})
    assert got[0] == "2PC - Apple Granny Smith" and got[2] == "1PC - Avocado Hass Imported"
    assert got[3] == "3Pc - Kiwi Green"


def test_a_plain_file_is_not_taken():
    assert z.read(b"not an excel file") is None


def test_reads_zepto_csv_download():
    data = (b"PV ID,Article Name,UOM,MH-1,MH-2,Total Indent,EAN\n"
            b"x,Apple Granny Smith,2 PIECE,35,0,35,40022287\n"
            b"y,Kiwi Green,3 PIECE,10,5,15,40022003\n")
    f = z.read(data)
    assert f.names == ["Apple Granny Smith - 2 PIECE", "Kiwi Green - 3 PIECE"]
    assert f.codes == ["40022287", "40022003"]
    assert f.qty == {"MH-1": [35, 10], "MH-2": [0, 5]}


def _chennai_file() -> bytes:
    """12 Dec (user): the Zepto Chennai template (made here; same heads as the team's file)."""
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Product Code", "EAN", "Product Name", "UOM", "Pack Date", "MH1", "Inward Type", "MH3",
               "Inward Type", "MH4", "Inward Type"])
    ws.append(["a", 11083044, "Kiwi Green", "3 Piece", "13-12-2026", 14, "Cross Dock", 7, "Cross dock", 18, "x"])
    ws.append(["b", 31015044, "Avocado Hass Imported", "1U", "13-12-2026", 36, "Cross Dock", 86, "x", 0, "x"])
    ws.append(["c", 40023198, "Baby Orange (Mandarin)", "3pcs", "13-12-2026", 138, "x", 138, "x", 0, "x"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_chennai_template_one_indent_per_mh_store():
    f = z.read(_chennai_file())
    assert list(f.qty) == ["MH1", "MH3", "MH4"] and len(f.names) == 3
    assert f.qty["MH1"] == [14, 36, 138] and f.qty["MH3"] == [7, 86, 138] and f.qty["MH4"] == [18, 0, 0]
    stores = ["Zepto MH1", "Zepto MH3", "Zepto MH4"]
    assert [z.store_of(c, stores) for c in f.qty] == stores
    ours = ["3Pc - Kiwi Green", "1Pc - Avocado Hass Imported (160 - 200 g)", "3Pc - Baby Orange (Mandarin)"]
    assert z.match(f.names, f.codes, ours, {"40023198": "3Pc - Baby Orange (Mandarin)"}) == ours


def test_store_file_box_only_mumbai_and_chennai_zepto():
    from core.models import IndentHeader
    h = lambda city, cust="Zepto": IndentHeader("2026-12-13", city, cust, "", "10:00")  # noqa: E731
    assert z.applies(h("PTP Chennai")) and z.applies(h("PTP Mumbai"))
    assert not z.applies(h("PTP Bangalore")) and not z.applies(h("PTP Hyderabad"))
    assert not z.applies(h("PTP Chennai", "Swiggy"))
    assert z.applies(h("PTP Delhi"))   # 15 Dec: Delhi Day / Night file


def test_blank_cells_are_empty_not_nan():
    import math
    assert z._txt(float("nan")) == "" and z._txt(None) == "" and z._txt("None") == ""
    assert z._txt("  2Pc - Snacky Apple ") == "2Pc - Snacky Apple"
    assert not math.isnan(0.0)


def test_delhi_day_and_night_files():
    """15 Dec (user): Zepto Delhi CSV, one store a file; qty = 'To be Allocated'; Day / Night -> Gurgaon Day / Night."""
    stores = ["Zepto ", "Gurgaon Day", "Gurgaon Night"]
    day = z.read((DATA.parent / "zepto_delhi_day.csv").read_bytes(), "Indent_KW-49_15_Dec_Day.csv")
    assert list(day.qty) == ["Day"] and day.qty["Day"] == [395, 25, 196]
    assert day.names[0] == "Avocado Hass Imported - 1 PIECE" and day.codes[0] == "746935602376"
    night = z.read((DATA.parent / "zepto_delhi_night.csv").read_bytes(), "x.csv")   # shift from the Date column
    assert list(night.qty) == ["Night"] and len(night.names) == 10 and sum(night.qty["Night"]) == 508
    assert z.store_of("Day", stores) == "Gurgaon Day" and z.store_of("Night", stores) == "Gurgaon Night"
    ours = ["2Pc - Apple Royal Gala Imported", "3Pc - Baby Orange (Mandarin)", "125gm - Blueberry Imported",
            "3Pc - Kiwi Green", "2Pc - Snacky Kiwi"]
    got = z.match(night.names, night.codes, ours, {})
    assert got[0] == "2Pc - Apple Royal Gala Imported" and got[2] == "125gm - Blueberry Imported"
    assert got[5] == "3Pc - Kiwi Green" and got[9] == "2Pc - Snacky Kiwi"
