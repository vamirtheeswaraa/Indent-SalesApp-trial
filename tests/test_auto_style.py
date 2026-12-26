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
        self.head, self.wrote = [], None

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
        self.ws, self.sent, self.chips_ok, self.meta = ws, [], chips_ok, {}

    def worksheet(self, name):
        if self.ws is None:
            raise WorksheetNotFound(name)
        return self.ws

    def add_worksheet(self, name, rows, cols):
        self.ws = _WS(self, rows, cols)
        return self.ws

    def fetch_sheet_metadata(self):
        return {"sheets": [{"properties": {"sheetId": 7}, **self.meta}]}

    def batch_update(self, body):
        if not self.chips_ok and "dropdownStyle" in str(body):
            raise ValueError("unknown field")
        self.sent += body["requests"]


class _Client:
    def __init__(self, ss):
        self.ss = ss

    def open_by_key(self, k):
        return self.ss


def _kinds(ss):
    return [next(iter(r)) for r in ss.sent]


def test_new_tab_is_styled_and_locked_once(tmp_path, monkeypatch):
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS()
    assert auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore") == 2
    k = _kinds(ss)
    assert k.count("addProtectedRange") == 1 and k.count("setDataValidation") == 5
    assert ss.ws.head == v3.RETURNS_HEAD and len(ss.ws.wrote) == 2
    n = len(ss.sent)
    handles.drop()
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    assert len(ss.sent) == n                                       # heads are today's: the look is not sent again


def test_old_tab_is_restyled_keeps_its_lock_and_falls_back_to_plain_dropdowns(tmp_path, monkeypatch):
    backend, *_ = _lines(tmp_path, monkeypatch)
    handles.drop()
    ss = _SS(chips_ok=False)
    ss.ws = _WS(ss, 1000, 21)
    ss.ws.head = ["Production Date", "City"]
    ss.meta = {"conditionalFormats": [{}, {}], "protectedRanges": [{"range": {"sheetId": 7}}]}
    auto_sheet.publish_returns(backend, _Client(ss), "x", "Bangalore")
    k = _kinds(ss)
    assert ss.ws.col_count == 23 and "addProtectedRange" not in k and k.count("deleteConditionalFormatRule") == 2
    assert k.count("setDataValidation") == 5 and ss.ws.wrote


def test_page_styles_each_start_their_own_line():
    """26 Dec: '</style><style>' on one line showed the second style as text on Production Detail (live)."""
    import inspect
    import re
    from pages_src import prod_v3 as page
    src = inspect.getsource(page)
    assert not re.search(r"CSS \+ \w*\.?CSS", src) and src.count('"\\n".join((old.CSS') == 2
