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
