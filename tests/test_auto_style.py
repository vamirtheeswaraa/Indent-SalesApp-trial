"""26 Dec (user): the "Auto Returns" tab in the look of the Mumbai "Auto" tab, locked, with who / when at the end."""
from core import auto_sheet, auto_style as sty, handles
from core import prod_v3 as v3


def _lines(tmp_path, monkeypatch):
    from core import indents, sheets
    from core import processed2 as p2
    backend = sheets.LocalBackend(tmp_path)
    backend.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: backend)
    monkeypatch.setattr(sheets, "get_backend", lambda: backend)
    monkeypatch.setattr(p2, "publish_soon", lambda b=None, cities=None: None)
    base = {"production_date": "2026-12-26", "city": "PTP Bangalore", "facility": "PTP_Spar",
            "stock_type": v3.RETURNS, "cux_pack": "2PC", "cux_packs": 14, "executive": "Sainath", "table_no": "3"}
    a = v3.add_line(backend, {**base, "parent_sku": "Avocado"}, "vamirtheeswaraa@ninjacart.com")
    b = v3.add_line(backend, {**base, "parent_sku": "Apple"}, "asha.k@ninjacart.com")
    return backend, a, b


def test_heads_match_and_who_when_are_last():
    assert [c.name for c in v3.returns_cols("Bangalore")] == v3.RETURNS_HEAD
    assert v3.RETURNS_HEAD[-4:] == [c.name for c in sty.WHO]


def test_rows_names_times_and_deleted_stay(tmp_path, monkeypatch):
    backend, a, b = _lines(tmp_path, monkeypatch)
    v3.save_process(backend, a, {"same": 13, "gt": 2}, "", "submitted", "ravi@ninjacart.com")
    v3.change_lines(backend, {b["entry_id"]: {"deleted": "yes"}}, "meena@ninjacart.com")
    rows = [dict(zip(v3.RETURNS_HEAD, r)) for r in v3.returns_rows(backend, "Bangalore")]
    one = next(r for r in rows if r["Parent SKU Name"] == "Avocados")
    assert one["Production Date"] == 46382 and one["Unit"] == "Pcs" and one["Prod - Table #"] == 3
    assert one["Sum 0 Check"] == 1 and one["MT Efficiency %"] == round(26 / 28, 4) and one["Status"] == "Submitted"
    assert one["Entered by"] == "Vamirtheeswaraa" and one["Last updated by"] == "Ravi"
    assert isinstance(one["Entered at"], float) and one["Last updated at"] >= one["Entered at"]
    gone = next(r for r in rows if r["Parent SKU Name"] == "Apple")
    assert gone["Status"] == "Deleted" and gone["Last updated by"] == "Meena" and gone["Came back /\nleft over"] == 28
    assert len(v3.read_lines(backend)) == 1                       # the app itself no longer shows it


def test_serial_time():
    assert sty.serial("2026-12-26T12:00:00+05:30") == 46382.5
    assert sty.serial("") == "" and sty.serial("2026-12-26", day_only=True) == 46382


class WorksheetNotFound(Exception):
    pass


class _WS:
    def __init__(self, ss, rows, cols):
        self.spreadsheet, self.row_count, self.col_count, self.id, self.title = ss, rows, cols, 7, "Auto Returns"
        self.head, self.wrote, self.note = [], None, ""

    def get_note(self, cell):
        return self.note

    def update_note(self, cell, text):
        self.note = text

    def row_values(self, n):
        return self.head

    def add_cols(self, n):
        self.col_count += n

    def add_rows(self, n):
        self.row_count += n

    def batch_clear(self, r):
        pass

    def update(self, rng, data, value_input_option=""):
        if rng.startswith("A1:"):
            self.head = data[0]
        else:
            self.wrote = data


class _SS:
    def __init__(self, ws=None, chips_ok=True):
        self.ws, self.sent, self.chips_ok, self.meta, self.cells, self.id = ws, [], chips_ok, {}, [], "f"
        self.lost = False

    def worksheet(self, name):
        if self.ws is None:
            raise WorksheetNotFound(name)
        return self.ws

    def add_worksheet(self, name, rows, cols):
        self.ws = _WS(self, rows, cols)
        return self.ws

    def fetch_sheet_metadata(self, params=None):
        if params:
            if not self.cells and not self.lost:       # what the tab has = what was sent to it
                cells = [{} for _ in range(40)]
                for r in self.sent:
                    if "setDataValidation" in r:
                        v = r["setDataValidation"]
                        cells[v["range"]["startColumnIndex"]] = {"dataValidation": v["rule"]} if "rule" in v else {}
                return {"sheets": [{"data": [{"rowData": [{"values": cells}]}]}]}
            return {"sheets": [{"data": [{"rowData": [{"values": self.cells}]}]}]}
        return {"sheets": [{"properties": {"sheetId": 7}, **self.meta}]}

    def batch_update(self, body):
        if not self.chips_ok and "dropdownStyle" in str(body):
            raise ValueError("unknown field")
        if self.chips_ok == "never" and "setDataValidation" in str(body):
            raise ValueError("too many requests")
        self.sent += body["requests"]


class _Client:
    def __init__(self, ss):
        self.ss = ss

    def open_by_key(self, k):
        return self.ss


def _kinds(ss):
    return [next(iter(r)) for r in ss.sent]


def _drops(ss):
    return sum("rule" in r.get("setDataValidation", {}) for r in ss.sent)


def test_a_city_without_returns_gets_the_tab_with_its_heads_29_dec(monkeypatch):
    monkeypatch.setattr(v3, "returns_rows", lambda b=None, w="": [])
    monkeypatch.setattr(auto_sheet, "_HEADS_READY", set())
    handles.drop()
    ss = _SS()
    assert auto_sheet.publish_returns(None, _Client(ss), "hyd", "Hyderabad") == 0
    assert ss.ws.head == v3.RETURNS_HEAD and not getattr(ss.ws, "wrote", None)
    cleared = [r["setDataValidation"]["range"]["startColumnIndex"] for r in ss.sent
               if "setDataValidation" in r and "rule" not in r["setDataValidation"]]
    assert v3.R_CUST in cleared and v3.R_FRUIT not in cleared       # a dropdown of the column before is taken off
    col = v3.returns_cols("Hyderabad")[v3.RETURNS_HEAD.index("MT Efficiency %")]
    assert col.colour == sty.GREEN
    n = len(ss.sent)
    auto_sheet.publish_returns(None, _Client(ss), "hyd", "Hyderabad")
    assert len(ss.sent) == n                                         # once per restart


def test_new_tab_is_styled_and_locked_once(tmp_path, monkeypatch):
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS()
    assert auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore") == 2
    k = _kinds(ss)
    assert k.count("addProtectedRange") == 1 and _drops(ss) == 5
    assert ss.ws.head == v3.RETURNS_HEAD and len(ss.ws.wrote) == 2
    n = len(ss.sent)
    handles.drop()
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    fmt = len(sty.number_formats(7, v3.returns_cols("Bangalore")))
    assert len(ss.sent) == n + fmt                                 # heads + stamp are today's: only the formats again


def test_half_done_tab_is_done_again_and_blanks_keep_their_format_26_dec(tmp_path, monkeypatch):
    # Chennai, 26 Dec: a 429 in the middle left "Auto Returns" without dropdown chips, and "" written RAW took the
    # percent / time format off the cells of a line not processed yet
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS(chips_ok="never")
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    assert ss.ws.note == "" and "setDataValidation" not in _kinds(ss) and len(ss.ws.wrote) == 2   # rows still in
    ss.chips_ok = True
    handles.drop()
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    assert ss.ws.note == sty.STAMP and _drops(ss) == 5
    row = dict(zip(v3.RETURNS_HEAD, ss.ws.wrote[0]))
    assert row["Sum 0 Check"] is None and row["Last updated at"] is None and row["Operations team Comments"] is None
    last = ss.sent[-len(sty.number_formats(7, v3.returns_cols("Bangalore"))):]
    assert all(r["repeatCell"]["range"]["endRowIndex"] == 3 for r in last)                       # the 2 rows written


def test_old_tab_is_restyled_keeps_its_lock_and_falls_back_to_plain_dropdowns(tmp_path, monkeypatch):
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS(chips_ok=False)
    ss.ws = _WS(ss, 1000, 21)
    ss.ws.head = ["Production Date", "City"]
    ss.meta = {"conditionalFormats": [{}, {}], "protectedRanges": [{"range": {"sheetId": 7}}]}
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    k = _kinds(ss)
    assert ss.ws.col_count == 31 and "addProtectedRange" not in k and k.count("deleteConditionalFormatRule") == 2
    assert _drops(ss) == 5 and ss.ws.wrote


def test_page_styles_each_start_their_own_line():
    """26 Dec: '</style><style>' on one line showed the second style as text on Production Detail (live)."""
    import inspect
    import re
    from pages_src import prod_v3 as page
    src = inspect.getsource(page)
    assert not re.search(r"CSS \+ \w*\.?CSS", src) and src.count('"\\n".join((old.CSS') == 2


def test_new_names_get_a_coloured_chip_and_old_colours_stay_26_dec():
    # Bangalore "Auto New", 26 Dec: 130 rows had a brand that was not in the dropdown (Good farmer, Fruitceo ...)
    old = {"userEnteredValue": "Beta", "dropdownStyle": {"backgroundColorStyle": {"rgbColor": {"red": 1}}}}
    ss = _SS()
    ws = _WS(ss, 1000, 47)
    ss.cells = [{}, {"dataValidation": {"condition": {"type": "ONE_OF_RANGE", "values": [{"userEnteredValue": "=X!A:A"}]}}},
                {"dataValidation": {"condition": {"type": "ONE_OF_LIST", "values": [old]}}}]
    sty._CHIPS.clear()
    rows = [["d", "Kern", "Beta"], ["d", "Kern", "Good farmer"], ["d", "", "Fruitceo"], ["d", "", ""]]
    assert sty.grow_chips(ss, ws, [1, 2], rows) == 1               # column 1 is a range dropdown: left alone
    rule = ss.sent[-1]["setDataValidation"]["rule"]
    vals = rule["condition"]["values"]
    assert vals[0] == old and [v["userEnteredValue"] for v in vals] == ["Beta", "Good farmer", "Fruitceo"]
    assert rule["customUiMode"] == "CHIP" and rule["strict"] is False and all("dropdownStyle" in v for v in vals)
    n = len(ss.sent)
    assert sty.grow_chips(ss, ws, [1, 2], rows) == 0 and len(ss.sent) == n      # nothing new: nothing sent, no read
    assert sty.chip_of("Good Farmer")["dropdownStyle"] == sty.chip_of("good  farmer")["dropdownStyle"]


def test_common_names_take_the_mumbai_manual_colours_26_dec():
    """26 Dec (user): 'Unused Vendor Lot' showed yellow in Mumbai "Auto"; common names now take the Mumbai
    Manual colours in every city (an old colour is put right), other names keep theirs."""
    from core import auto_style as a
    old = a.chip_of("Unused Vendor Lot")
    old["dropdownStyle"]["backgroundColorStyle"] = {"rgbColor": {"red": 1, "green": 0.9, "blue": 0.6}}
    facility = a.chip_of("R Cold NG PH")
    out = a.grown([old], ["Unused Vendor Lot", "Returns"], "type")
    assert a._hexes(out[0])[0] == (10, 83, 168) and out[1]["userEnteredValue"] == "Returns"
    assert a.grown([facility], ["R Cold NG PH"], "") is None
    assert a.known_colour("Avocado", "fruit") == a.FRUIT["Avocados"]
    assert a.grown([a.chip_of("Apple", "fruit")], ["Apple"], "fruit") is None


def test_stamped_tab_without_its_dropdowns_is_done_again_26_dec(tmp_path, monkeypatch):
    # Chennai: "Auto Returns" carried the stamp but had no dropdown at all, so it stayed plain
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS()
    ss.lost = True                                                 # accepted by Google, but not on the tab
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    assert ss.ws.note == "" and ss.ws.wrote                        # not stamped; the rows are in
    ss.lost, ss.sent, ss.ws.note = False, [], sty.STAMP            # stamped, yet no dropdowns
    handles.drop()
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    assert _drops(ss) == 5


def test_a_busy_minute_does_not_skip_a_city_29_dec(monkeypatch):
    class Busy(Exception):
        class response:
            status_code = 429
    calls, slept = [], []
    monkeypatch.setattr("time.sleep", slept.append)

    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise Busy()
        return 7
    assert auto_sheet._patient(fn) == 7 and slept == [35, 65]
    try:
        auto_sheet._patient(lambda: 1 / 0)
    except ZeroDivisionError:
        pass
    assert len(slept) == 2                    # any other error is passed on at once
