"""11 Dec: the Mumbai-layout production tab (Bangalore 'Auto New', Mumbai 'Auto')."""
import pandas as pd

from core import auto_sheet as a


def _lot(**k):
    base = {"entry_id": "e1", "saved_at": "2026-12-11T16:35:08+05:30", "production_date": "2026-12-11",
            "city": "PTP Bangalore", "parent_sku": "Kiwi", "origin": "Iran", "variety": "Green", "brand": "",
            "size": "36mm", "box_kg": "10", "pcs_per_box": "110", "table_no": "2", "boxes_moved": "4",
            "stock_type": "Unused Vendor Lot", "executive": "Sainath", "taken_from": "PTP_Cheemchandra"}
    return {**base, **k}


def _saved(key, lines, tbl, city="PTP Bangalore", day="2026-12-11", comment=""):
    rows = [{"save_id": "s1", "saved_at": "x", "saved_by": "u", "production_date": day, "city": city,
             "item_key": key, "status": "submitted", "kind": "mt", "cux_lot": p, "mt_packs": q, "mt_loose_kg": 0}
            for p, q in lines]
    rows.append({"save_id": "s1", "saved_at": "x", "saved_by": "u", "production_date": day, "city": city,
                 "item_key": key, "status": "submitted", "kind": "table", "comment": comment, **tbl})
    return rows


def test_cux_lot_the_mumbai_way():
    assert a.cux_lot("2PC", 10) == (2, "Pcs") and a.cux_lot("250gm", 6.5) == (0.25, "KG")
    assert a.cux_lot("1Kg", 9) == (1, "KG") and a.cux_lot("1Box", 10) == (10, "KG")
    assert a.sheet_name("Avocado") == "Avocados" and a.sheet_name("Kiwi") == "Kiwi"
    assert a.facility_name("R Cold") == "R Cold NG PH" and a.facility_name("PTP_Cheemchandra") == "PTP_Cheemchandra"


def test_row_in_the_mumbai_columns():
    from core import processed2 as p2
    lots = pd.DataFrame([_lot()])
    key = next(iter(p2.items(lots)))
    saved = pd.DataFrame(_saved(key, [("2PC", 147)], {"left_kg": 3.2, "gt_kg": 8.5, "dump_kg": 1.5}))
    rows = a.new_rows(lots, saved, "Bangalore")
    assert len(rows) == 1 and len(rows[0]) == a.FULL_COLS == 47
    r = rows[0]
    assert r[0] == "=DATE(2026,12,11)" and r[1] == "PTP_Cheemchandra" and r[3:8] == ["Kiwi", "Iran", "Green", "", "36mm"]
    assert r[8:14] == [10, 110, "Sainath", 2, "Unused Vendor Lot", 4]
    assert r[15:17] == [2, "Pcs"] and r[19] == '=IF(Q2="KG",P2*S2,P2*R2)' and r[20] == 147
    assert r[23] == 3.2 and r[26] == 8.5 and r[28] == 1.5
    assert r[31] == '=IF(N2=0,IF(Q2="pcs",O2*R2,O2*P2*S2),N2*I2)' and r[34] == "=(U2*T2)+V2" and r[41] == "=AM2+AN2+AO2"
    assert a.new_rows(lots, saved, "Mumbai") == []


def test_two_customer_lots_and_a_box_lot():
    from core import processed2 as p2
    lots = pd.DataFrame([_lot(parent_sku="Mandarin", variety="", size="65mm", origin="China", box_kg="9",
                              pcs_per_box="", boxes_moved="25", city="PTP Mumbai", taken_from="R Cold")])
    key = next(iter(p2.items(lots)))
    saved = pd.DataFrame(_saved(key, [("250gm", 54), ("1Box", 23)], {"gt_box": 1}, city="PTP Mumbai"))
    rows = a.new_rows(lots, saved, "Mumbai")
    assert len(rows) == 2 and rows[0][1] == "R Cold NG PH" and rows[0][5] == "-"
    assert rows[0][15:17] == [0.25, "KG"] and rows[1][15:17] == [9, "KG"]
    assert rows[0][34] == "=SUMPRODUCT(U2:U3,T2:T3)+SUM(V2:V3)" and rows[1][31] == "" and rows[1][13] == ""


def test_returns_in_pieces_12_dec():
    """12 Dec (user): Returns typed in pieces -> part boxes in the app, pieces in column O, N blank."""
    from core import prod_actual as pa, processed2 as p2
    assert pa.pcs_to_boxes(55, 110) == 0.5 and pa.pcs_to_boxes(None, 110) == 0.0 and pa.pcs_to_boxes(5, None) == 0.0
    lots = pd.DataFrame([_lot(stock_type="Returns", boxes_moved=str(pa.pcs_to_boxes(55, 110)), loose_pcs="55")])
    it = next(iter(p2.items(lots).values()))
    assert it["taken_kg"] == 5 and it["taken_pcs"] == 55 and it["loose_pcs"] == 55
    r = a.new_rows(lots, pd.DataFrame(), "Bangalore")[0]
    assert r[12] == "Returns" and r[13] == "" and r[14] == 55


def test_returns_boxes_and_pieces_together_12_dec():
    from core import prod_actual as pa
    lots = pd.DataFrame([_lot(stock_type="Returns", boxes_moved=str(2 + pa.pcs_to_boxes(55, 110)), loose_pcs="55")])
    r = a.new_rows(lots, pd.DataFrame(), "Bangalore")[0]
    assert r[13] == 2.5 and r[14] == 55      # 14 Dec: N = every box (Manual counts N only), O = pieces


def test_chennai_written_like_mumbai():
    t = a.new_targets()
    assert t["Chennai"] == {"id": "1u5E_fKgQSJYpmyrl1pdHhDqLserwA2iL2WN7siibo_Q", "tab": "Auto New"}     # 26 Dec: one tab per city
    assert {x["tab"] for x in t.values()} == {"Auto New"} and "Bangalore" in t
    assert a.facility_name("PTP_Kern") == "Kern"
    assert a.facility_name("PTP_Packhouse") == "Packhouse"
    assert a.facility_name("R Cold") == "R Cold NG PH"


def test_moved_as_mumbai_manual_reads_it_14_dec():
    assert a._moved(3, 0, 0, 10, 100, (2, "Pcs")) == (3, "")
    assert a._moved(0.5, 50, 0, 10, 100, (2, "Pcs")) == ("", 50)          # pieces: O * kg per piece
    assert a._moved(0.5, 50, 0, 10, 100, (0.25, "KG")) == ("", 20.0)      # 5 kg = 20 lots of 250 g
    assert a._moved(2.5, 50, 2, 10, 100, (1, "KG")) == (2.5, 50)          # both: N carries the kg


def test_unprocessed_lot_still_has_formulas_14_dec():
    r = a.new_rows(pd.DataFrame([_lot()]), pd.DataFrame(), "Bangalore")[0]
    assert r[17].startswith("=IFERROR(I2/J2") and r[19].startswith("=IF(Q2") and r[31].startswith("=IF(N2=0")
    assert r[41] == "=AM2+AN2+AO2"


def test_who_and_when_at_the_end():
    """26 Dec (user): Entered at / by, Last updated at / by in AR .. AU."""
    from core.auto_style import serial
    lots = pd.DataFrame([{**_lot(), "saved_at": "2026-12-11T09:00:00+05:30", "saved_by": "asha.k@ninjacart.com"}])
    r = a.new_rows(lots, pd.DataFrame(), "Bangalore")[0]
    assert r[43] == serial("2026-12-11T09:00:00") and r[44].startswith("Asha") and r[45:] == ["", ""]
    lots["changed_at"], lots["changed_by"] = "2026-12-11T10:30:00+05:30", "ravi@ninjacart.com"
    r = a.new_rows(lots, pd.DataFrame(), "Bangalore")[0]
    assert r[45] == serial("2026-12-11T10:30:00") and r[46] == "Ravi"
    it = {"stamps": [("2026-12-11T09:00:00", "a@x.com"), ("2026-12-11T08:00:00", "b@x.com")], "changes": []}
    c = a.who_cells(it, {"saved_at": "2026-12-11T12:00:00", "saved_by": "ravi@x.com"}, {})
    assert c[0] == serial("2026-12-11T08:00:00") and c[2] == serial("2026-12-11T12:00:00") and c[3] == "Ravi"


def test_a_blank_stamp_is_never_shown_as_nan():
    it = {"stamps": [("2026-12-11T09:00:00", "a@x.com")], "changes": [("nan", "nan")]}
    assert a.who_cells(it, None, {})[2:] == ["", ""]
    c = a.who_cells(it, {"saved_at": "2026-12-11T12:00:00", "saved_by": "ravi@x.com"}, {})
    assert c[3] == "Ravi"


def test_only_the_four_new_columns_are_styled():
    from core import auto_style

    class S:
        def batch_update(self, body):
            self.r = body["requests"]

    class W:
        id, col_count = 5, 43

        def add_cols(self, n):
            self.col_count += n

        def update(self, rng, data, value_input_option=""):
            self.head = (rng, data)
    ss, ws = S(), W()
    auto_style.add_who(ss, ws, 43)
    assert ws.col_count == 47 and ws.head[0] == "AR1:AU1" and ws.head[1][0][0] == "Entered at"
    for q in ss.r:
        rng = next(iter(q.values()))["range"]
        assert rng.get("startColumnIndex", rng.get("startIndex")) >= 43
        assert rng.get("endColumnIndex", rng.get("endIndex")) <= 47


class WorksheetNotFound(Exception):
    pass


class _Tab:
    def __init__(self, i, title):
        self.id, self.title = i, title

    def update_title(self, t):
        self.title = t


class _File:
    def __init__(self, tabs, locks=None):
        self.tabs, self.locks = tabs, locks or {}

    def worksheet(self, name):
        for t in self.tabs:
            if t.title == name:
                return t
        raise WorksheetNotFound(name)

    def add_worksheet(self, name, rows, cols):
        self.tabs.append(_Tab(99, name))
        return self.tabs[-1]

    def fetch_sheet_metadata(self, params=None):
        return {"sheets": [{"properties": {"sheetId": t.id}, "protectedRanges": self.locks.get(t.id, [])}
                           for t in self.tabs]}


def test_auto_new_in_every_city_26_dec(monkeypatch):
    """26 Dec (user): "Auto New" in every city; an "Auto" that is not used is left alone (hidden by its owner)."""
    from core import auto_style
    ours = {"range": {"sheetId": 1}, "description": auto_style.LOCK_NOTE}
    done = []
    monkeypatch.setattr(auto_style, "apply", lambda ss, ws, cols, status_col="": done.append(cols))
    f = _File([_Tab(1, "Auto"), _Tab(2, "Auto New")], {1: [ours]})                     # Chennai, Hyderabad, Bangalore
    assert a._new_tab(f, "Auto New", "Chennai").id == 2 and f.tabs[0].title == "Auto"
    f = _File([_Tab(1, "Auto")], {1: [{**ours, "requestingUserCanEdit": True}]})       # Mumbai: renamed, rows kept
    assert a._new_tab(f, "Auto New", "Mumbai").id == 1 and [t.title for t in f.tabs] == ["Auto New"] and not done
    for locks in ({}, {1: [ours]}):          # a new city with a team's own "Auto", or a copy locked by another file
        f = _File([_Tab(1, "Auto")], locks)
        assert a._new_tab(f, "Auto New", "Delhi").id == 99 and f.tabs[0].title == "Auto"
    assert len(done) == 2 and [c.name for c in done[0]] == a.NEW_HEAD + [c.name for c in auto_style.WHO]
    assert [i for i, c in enumerate(done[0]) if c.chips] == [1, 3, 12, 16] and len(done[0]) == a.FULL_COLS


def test_a_busy_sheet_is_not_taken_as_a_missing_tab():
    import pytest

    class Busy(_File):
        def worksheet(self, name):
            raise ValueError("429")
    f = Busy([])
    with pytest.raises(ValueError):
        a._new_tab(f, "Auto New", "Chennai")
    assert f.tabs == []


def test_tray_and_punnet_give_numbers_29_dec():
    """Mumbai, 27 and 28 Dec: avocado sold as 1Tray showed #VALUE! from column T on."""
    from core import processed2 as p2
    assert a.cux_lot("1Tray", 4) == (4, "KG") and a.cux_lot("1 Tray", 1.5) == (1.5, "KG")
    lots = pd.DataFrame([_lot(parent_sku="Avocado", box_kg="4", pcs_per_box="20", boxes_moved="20")])
    key = next(iter(p2.items(lots)))
    for pack, want in (("1Tray", [4, "KG"]), ("1 Punnet", ["1 Punnet", ""])):
        saved = pd.DataFrame(_saved(key, [(pack, 0)], {"left_box": 10}))
        saved.loc[0, "mt_loose_kg"] = 40
        r = a.new_rows(lots, saved, "Bangalore")[0]
        assert r[15:17] == want and r[21] == 40 and r[34] == "=(U2*T2)+V2"
        assert r[19] == ('=IF(Q2="KG",P2*S2,P2*R2)' if want[1] else 0)


def test_emptied_headings_are_written_back_29_dec():
    from core import auto_style
    who = [c.name for c in auto_style.WHO]
    full = a.NEW_HEAD + who
    assert a.blank_heads(full) == [] and a.blank_heads([]) == [] and a.blank_heads([""] * 47) == []
    head = ["Own name", *full[1:22], "", "", "", *full[25:]]
    wrote = []

    class W:
        id, title, col_count = 5, "Auto New", 47

        def get(self, rng):
            return [head]

        def batch_update(self, data, value_input_option=""):
            wrote.extend(data)
    class F:
        def worksheet(self, name):
            return W()
    a._who_tab(F(), "Auto New", "Bangalore")
    assert [w["range"] for w in wrote] == ["W1", "X1", "Y1"] and wrote[0]["values"] == [[a.NEW_HEAD[22]]]
