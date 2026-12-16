"""Exercises GoogleBackend against an in-memory fake of gspread."""
import re

import gspread
import pytest

from core import sheets


class FakeWS:
    def __init__(self, title, rows=1000, cols=8):
        self.title, self.grid, self.col_count = title, [], cols

    def _ensure(self, r, c):
        while len(self.grid) < r:
            self.grid.append([])
        row = self.grid[r - 1]
        while len(row) < c:
            row.append("")

    def update(self, values, range_name=None, **kw):
        m = re.match(r"([A-Z]+)(\d+)", range_name)
        r = int(m.group(2))
        for i, row in enumerate(values):
            self._ensure(r + i, len(row))
            self.grid[r + i - 1][:len(row)] = row

    def append_rows(self, rows, value_input_option=None, insert_data_option=None, table_range=None):
        first = len(self.grid) + 1
        self.grid.extend([list(r) for r in rows])
        return {"updates": {"updatedRange": f"'{self.title}'!A{first}:Z{first + len(rows) - 1}"}}

    def batch_update(self, data, value_input_option=None):
        for d in data:
            m = re.match(r"([A-Z]+)(\d+)", d["range"])
            c = ord(m.group(1)) - 64
            r = int(m.group(2))
            self._ensure(r, c)
            self.grid[r - 1][c - 1] = d["values"][0][0]

    def delete_rows(self, a, b):
        del self.grid[a - 1:b]

    def freeze(self, rows=None):
        pass

    def add_cols(self, n):
        self.col_count += n


class FakeSS:
    def __init__(self):
        self.sheets = {}
        self.calls = 0

    def worksheets(self):
        return list(self.sheets.values())

    def add_worksheet(self, title, rows, cols):
        self.sheets[title] = FakeWS(title, rows, cols)
        return self.sheets[title]

    def values_batch_get(self, ranges, params=None):
        self.calls += 1
        out = []
        for r in ranges:
            t = r.strip("'").replace("''", "'")
            out.append({"values": [list(x) for x in self.sheets[t].grid]})
        return {"valueRanges": out}


@pytest.fixture
def gb(monkeypatch):
    ss = FakeSS()
    ss.add_worksheet("Mapping Whole", 10, 7).grid = [
        ["City", "Customer", "Parent SKU", "Customer SKU Name", "Spec-Origin", "Spec-Size", "Box Kgs"],
        ["Bangalore", "Zepto", "Avocado", "1PC - Hass Avocado Imported", "Tanzania", "20C, 22C", "4Kg"]]

    class Client:
        def open_by_key(self, key):
            return ss
    monkeypatch.setattr(gspread, "authorize", lambda creds: Client())
    monkeypatch.setattr("google.oauth2.service_account.Credentials.from_service_account_info",
                        lambda info, scopes: object())
    b = sheets.GoogleBackend("sheet123", {"client_email": "sa@x.iam.gserviceaccount.com"})
    return b, ss


def test_ensure_tabs_and_round_trip(gb):
    b, ss = gb
    created = b.ensure_tabs()
    assert "Indent_Lines" in created and "Mapping Whole" not in created
    assert ss.sheets["Access"].grid[0][:3] == ["Email", "Name", "Role"]
    first, last = b.append_dicts("Access", [{"Email": "a@x.com", "Role": "sales", "Status": "active"}])
    assert (first, last) == (2, 2)
    df = b.read("Access")
    assert df.iloc[0]["Email"] == "a@x.com" and df.iloc[0]["_row"] == 2
    b.update_cells("Access", 2, {"Status": "revoked"})
    assert b.read("Access").iloc[0]["Status"] == "revoked"
    frames = b.read_many(["SKU_Map", "Store_Map", "Varieties", "Access"])
    assert set(frames) == {"SKU_Map", "Store_Map", "Varieties", "Access"}
    assert b.read_values("Mapping Whole")[1][4] == "Tanzania"


def test_numbers_come_back_as_text(gb):
    b, ss = gb
    b.ensure_tabs(["Indent_Lines"])
    b.append_dicts("Indent_Lines", [{"indent_id": "IND-1", "version": 1, "qty": 40.0, "price": 12.5}])
    r = b.read("Indent_Lines").iloc[0]
    assert (r["version"], r["qty"], r["price"]) == ("1", "40", "12.5")


def test_retry_then_friendly_error(gb, monkeypatch):
    b, ss = gb
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])
    calls = {"n": 0}

    class Resp:
        status_code = 429
        text = "quota"

        def json(self):
            return {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}

    def flaky(*a, **k):
        calls["n"] += 1
        raise gspread.exceptions.APIError(Resp())
    with pytest.raises(sheets.SheetError, match="busy"):
        b._call(flaky)
    assert calls["n"] == 3  # first try + 2 retries


def test_stale_cached_backend_is_rebuilt(monkeypatch, tmp_path):
    """After a redeploy Streamlit may hand back an object of the old class."""
    class OldBackend:  # stands in for the pre-update class: no read_values_many
        pass

    calls = {"n": 0}

    def fake_make():
        calls["n"] += 1
        return OldBackend() if calls["n"] == 1 else sheets.LocalBackend(tmp_path)

    monkeypatch.setattr(sheets, "make_backend", fake_make)
    sheets._cached_backend.clear()
    b = sheets.get_backend()
    assert isinstance(b, sheets.LocalBackend) and hasattr(b, "read_values_many")
    assert sheets.get_backend() is b  # cached afterwards
    sheets._cached_backend.clear()


def test_bad_key_falls_back_with_reason(monkeypatch, tmp_path):
    monkeypatch.setattr(sheets.config, "google_status", lambda: (True, ""))
    monkeypatch.setattr(sheets.config, "sheet_id", lambda: "abc")
    monkeypatch.setattr(sheets.config, "service_account_info",
                        lambda: {"client_email": "x", "private_key": "-----BEGIN PRIVATE KEY-----\nbad"})
    monkeypatch.setattr(sheets, "LOCAL_DATA_DIR", tmp_path)
    b = sheets.make_backend()
    assert b.mode == "local" and "could not be used" in sheets.CONNECT_ERROR["reason"]
    sheets.CONNECT_ERROR["reason"] = ""


def test_google_status_reasons(monkeypatch):
    from core import config
    monkeypatch.setattr(config, "_secrets", lambda: {})
    assert "sheet_id" in config.google_status()[1]
    monkeypatch.setattr(config, "_secrets", lambda: {"sheet_id": "x", "gcp_service_account": {"type": "service_account"}})
    assert "missing: project_id, private_key, client_email, token_uri" in config.google_status()[1]


def test_service_account_as_pasted_json(monkeypatch):
    import json
    from core import config
    key = {"type": "service_account", "project_id": "p", "client_email": "a@p.iam.gserviceaccount.com",
           "private_key": "-----BEGIN PRIVATE KEY-----\nX\n-----END PRIVATE KEY-----\n",
           "token_uri": "https://oauth2.googleapis.com/token"}
    monkeypatch.setattr(config, "_secrets", lambda: {"sheet_id": "s", "gcp_service_account_json": json.dumps(key)})
    assert config.google_status() == (True, "") and config.service_account_info()["client_email"] == key["client_email"]
    monkeypatch.setattr(config, "_secrets", lambda: {"sheet_id": "s", "gcp_service_account_json": "{oops"})
    assert "not valid JSON" in config.google_status()[1]


def test_local_mode_refreshes_stale_input_tabs(monkeypatch, tmp_path):
    """The server kept test data from the first deploy; inputs must refresh, outputs stay."""
    seed = tmp_path / "seed"
    seed.mkdir()
    (seed / "Customer List.csv").write_text("City,Customer List,Store names\nPTP Bangalore,Zepto,Zepto - A\n")
    (seed / "Indent_Lines.csv").write_text("indent_id\n")
    (tmp_path / "Store_Map.csv").write_text("City,Customer,Store Name\nBangalore,Zepto,Zepto Sample Store 1 (local demo)\n")
    (tmp_path / "Customer List.csv").write_text("City,Customer List,Store names\nBangalore,Zepto,old\n")
    (tmp_path / "Indent_Lines.csv").write_text("indent_id\nIND-KEEP\n")
    monkeypatch.setattr(sheets, "LOCAL_DATA_DIR", tmp_path)
    monkeypatch.setattr(sheets.config, "google_status", lambda: (False, "no key"))
    sheets.make_backend()
    assert "Zepto - A" in (tmp_path / "Customer List.csv").read_text()
    assert not (tmp_path / "Store_Map.csv").exists()          # stale demo stores gone
    assert "IND-KEEP" in (tmp_path / "Indent_Lines.csv").read_text()  # saved indents kept


# ---------------------------------------------------------------- quota counters

def _api_error(code):
    class Resp:
        status_code = code
        text = "x"

        def json(self):
            return {"error": {"code": code, "message": "x", "status": "X"}}
    return gspread.exceptions.APIError(Resp())


def _zero_stats(monkeypatch):
    monkeypatch.setattr(sheets, "QUOTA_STATS", {k: 0 for k in sheets.QUOTA_STATS})
    monkeypatch.setattr(sheets, "TAB_STATS", {})


def test_quota_429_counts_retries_and_gaveup_then_report_resets(gb, monkeypatch):
    b, ss = gb
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])

    def busy(*a, **k):
        raise _api_error(429)
    with pytest.raises(sheets.SheetError, match="busy"):
        b._call(busy)
    assert sheets.QUOTA_STATS["retry"] > 0
    assert sheets.QUOTA_STATS["gaveup"] == 1
    rep = sheets.quota_report()
    assert "quota_retry=2" in rep and "quota_gaveup=1" in rep
    assert all(v == 0 for v in sheets.QUOTA_STATS.values())
    # the workflow fails a run whose result line has "failed" or " error "
    assert "failed" not in rep and " error " not in f" {rep} "


def test_quota_503_retry_is_logged_but_not_counted(gb, monkeypatch, capsys):
    b, ss = gb
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0])
    calls = {"n": 0}

    def once_down(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _api_error(503)
        return "ok"
    assert b._call(once_down) == "ok"
    assert sheets.QUOTA_STATS["retry"] == 0
    assert "[sheets] retry code=503 attempt=1" in capsys.readouterr().out


def test_quota_calls_counts_a_successful_call(gb, monkeypatch):
    b, ss = gb
    _zero_stats(monkeypatch)
    assert b._call(lambda: 7) == 7
    assert sheets.QUOTA_STATS["calls"] == 1
    assert sheets.QUOTA_STATS["retry"] == sheets.QUOTA_STATS["gaveup"] == 0


def test_quota_503_counts_as_down_not_quota(gb, monkeypatch, capsys):
    b, ss = gb
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0])

    def down(*a, **k):
        raise _api_error(503)
    with pytest.raises(sheets.SheetError, match="temporarily unavailable"):
        b._call(down)
    s = sheets.QUOTA_STATS
    assert (s["down_retry"], s["down_gaveup"]) == (1, 1)
    assert s["retry"] == s["gaveup"] == s["net_retry"] == s["net_gaveup"] == 0
    assert "src=main" in capsys.readouterr().out


def test_quota_timeout_counts_as_net(gb, monkeypatch):
    import requests
    b, ss = gb
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])

    def slow(*a, **k):
        raise requests.exceptions.Timeout("slow")
    with pytest.raises(sheets.SheetError):
        b._call(slow)
    s = sheets.QUOTA_STATS
    assert (s["net_retry"], s["net_gaveup"]) == (2, 1)
    assert s["retry"] == s["gaveup"] == s["down_retry"] == s["down_gaveup"] == 0


def test_quota_403_is_logged_but_not_counted(gb, monkeypatch, capsys):
    b, ss = gb
    _zero_stats(monkeypatch)

    def denied(*a, **k):
        raise _api_error(403)
    with pytest.raises(sheets.SheetError):
        b._call(denied)
    assert sheets.QUOTA_STATS["calls"] == 1
    assert sum(v for k, v in sheets.QUOTA_STATS.items() if k != "calls") == 0
    assert "[sheets] gaveup code=403 attempts=1" in capsys.readouterr().out


def test_quota_dispatch_429_retries_then_passes_the_same_error_on(monkeypatch, capsys):
    from core import dispatch_sync
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])
    err = _api_error(429)
    tries = []

    class Client:
        def open_by_key(self, key):
            tries.append(key)
            raise err
    with pytest.raises(gspread.exceptions.APIError) as got:
        dispatch_sync._worksheet(Client())
    assert got.value is err                      # still the very same error once retries run out
    assert len(tries) == 3                       # first try + 2 retries
    s = sheets.QUOTA_STATS
    assert s["calls_dispatch"] == 1 and s["retry"] == 2 and s["gaveup"] == 1
    out = capsys.readouterr().out
    assert "[sheets] retry code=429 attempt=1 op=open_by_key src=dispatch" in out
    assert "[sheets] gaveup code=429 attempts=3 op=open_by_key src=dispatch" in out


def test_quota_dispatch_429_then_ok_is_one_request_and_no_give_up(monkeypatch):
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0, 0])
    calls = []

    def get():
        calls.append(1)
        if len(calls) < 3:
            raise _api_error(429)
        return [["ok"]]
    assert sheets.retried("dispatch", get) == [["ok"]]
    s = sheets.QUOTA_STATS
    assert s["calls_dispatch"] == 1 and s["retry"] == 2 and s["gaveup"] == 0


def test_quota_dispatch_503_and_dropped_connection_are_retried(monkeypatch):
    import requests
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0, 0])
    errs = [_api_error(503), requests.exceptions.ConnectionError("x")]

    def get():
        if errs:
            raise errs.pop(0)
        return "ok"
    assert sheets.retried("dispatch", get) == "ok"
    s = sheets.QUOTA_STATS
    assert s["down_retry"] == 1 and s["net_retry"] == 1 and s["retry"] == 0
    assert s["gaveup"] == s["down_gaveup"] == s["net_gaveup"] == 0


def test_quota_dispatch_403_is_not_retried(monkeypatch):
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])
    err, calls = _api_error(403), []

    def get():
        calls.append(1)
        raise err
    with pytest.raises(gspread.exceptions.APIError) as got:
        sheets.retried("dispatch", get)
    assert got.value is err and len(calls) == 1
    assert sheets.QUOTA_STATS["retry"] == 0 and sheets.QUOTA_STATS["calls_dispatch"] == 1


def test_dispatch_sync_waits_and_finishes_after_a_429(monkeypatch):
    """15 Dec: a busy minute no longer loses the sync; it waits and the tab is still written."""
    from core import dispatch_sync
    _zero_stats(monkeypatch)
    monkeypatch.setattr(sheets, "_RETRY_DELAYS", [0, 0])
    busy = [True]

    class WS:
        row_count = 1000

        def get(self, rng, **kw):
            if busy:
                busy.pop()
                raise _api_error(429)
            return []

    p = {"update": [], "append": [], "append_at": 2}
    ws = WS()
    assert sheets.retried("dispatch", ws.get, "A1:N1") == []
    assert dispatch_sync.write(ws, p) == 0
    assert sheets.QUOTA_STATS["retry"] == 1 and sheets.QUOTA_STATS["gaveup"] == 0


def test_quota_mapping_read_counts_three_requests(monkeypatch):
    import pandas as pd
    from core import mapping_sheet
    _zero_stats(monkeypatch)

    class WS:
        def get_all_values(self):
            return [["A", "B"], ["1", "2"]]

    class SS:
        def worksheet(self, tab):
            return WS()

    class Client:
        def open_by_key(self, key):
            return SS()

    class B:
        client = Client()
    monkeypatch.setattr(sheets, "get_backend", lambda: B())
    df = mapping_sheet._read("Parent")
    assert isinstance(df, pd.DataFrame) and len(df) == 1
    assert sheets.QUOTA_STATS["calls_mapping"] == 3
    assert sheets.QUOTA_STATS["mapping_fallback"] == 0
    assert sheets.TAB_STATS == {"Map:Parent": [3, 0]}     # 9 Dec: per tab


def test_quota_mapping_429_falls_back_and_counts(monkeypatch):
    from core import mapping_sheet
    _zero_stats(monkeypatch)

    class Client:
        def open_by_key(self, key):
            raise _api_error(429)

    class B:
        client = Client()
    monkeypatch.setattr(sheets, "get_backend", lambda: B())
    assert mapping_sheet._read("Parent").empty     # behaviour unchanged: empty, old masters used
    s = sheets.QUOTA_STATS
    assert (s["calls_mapping"], s["gaveup"], s["mapping_fallback"]) == (1, 1, 1)


def test_quota_report_keeps_old_fields_first_and_stays_green(monkeypatch):
    _zero_stats(monkeypatch)
    rep = sheets.quota_report()
    names = [part.split("=")[0] for part in rep.split()]
    assert names[:4] == ["quota_calls", "quota_retry", "quota_gaveup", "quota_mapping_fallback"]
    assert names[4:] == ["quota_calls_dispatch", "quota_calls_mapping", "quota_down_retry",
                         "quota_down_gaveup", "quota_net_retry", "quota_net_gaveup",
                         "quota_tabs",                    # 9 Dec: per-tab tally
                         "quota_sheets"]                  # 16 Dec: per-sheet tally, always last
    line = f"HOURLY-RESULT: nothing to do | dispatch sheet: ok: up to date | {rep}"
    assert "failed" not in line and " error " not in f" {line} "


# ---------------------------------------------------------------- per-tab counter (9 Dec)

def test_tab_counter_splits_reads_and_writes_per_tab(gb, monkeypatch):
    b, ss = gb
    b.ensure_tabs()
    _zero_stats(monkeypatch)
    b.append_dicts("Access", [{"Email": "a@x.com", "Role": "sales", "Status": "active"}])
    b.update_cells("Access", 2, {"Status": "revoked"})
    b.read("Access")
    b.read_many(["Indent_Lines", "Access"])          # one request, one read for each tab
    t = sheets.TAB_STATS
    assert t["Access"] == [2, 2] and t["Indent_Lines"] == [1, 0]
    assert sum(r + w for r, w in t.values()) >= sheets.QUOTA_STATS["calls"] - t.get("(sheet info)", [0, 0])[0]
    rep = sheets.quota_report()
    tabs = rep.split("quota_tabs=")[1].split()[0].split(";")
    assert tabs[0] == "Access:2r/2w" and "Indent_Lines:1r/0w" in tabs      # busiest first
    assert sheets.TAB_STATS == {} and sheets.tab_report() == "quota_tabs=-"
    assert "failed" not in rep and " error " not in f" {rep} "


def test_tab_counter_names_with_spaces_and_sheet_info(gb, monkeypatch):
    b, ss = gb
    _zero_stats(monkeypatch)
    b._tabs_cache = None
    b.read_values("Mapping Whole")                     # lists the tabs first: no one tab
    assert sheets.TAB_STATS["(sheet info)"][0] >= 1
    assert "Mapping_Whole:1r/0w" in sheets.tab_report()


def test_tab_counter_ops_sync_reads_and_writes(monkeypatch):
    from core import dispatch_sync
    _zero_stats(monkeypatch)

    class WS:
        row_count = 1000

        def batch_update(self, *a, **k):
            pass

        def batch_format(self, *a, **k):
            pass
    with sheets.tab_scope("Ops:PTP Bangalore", "r"):
        sheets.counted("dispatch", lambda: None)                # a read inside the sync
        n = dispatch_sync.write(WS(), {"update": [(2, ["x"] * 14, "Match")], "append": []})
    assert n == 1
    assert sheets.TAB_STATS == {"Ops:PTP Bangalore": [1, 2]}
    assert "Ops:PTP_Bangalore:1r/2w" in sheets.tab_report()
