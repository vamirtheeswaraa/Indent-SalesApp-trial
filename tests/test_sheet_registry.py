"""16 Dec (user): no Google Sheet goes live without being registered, documented and counted.

GitHub runs these on every push and PR ("App checks"). A failure message says exactly what to add."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core import sheet_registry as reg
from core import sheets

ROOT = Path(__file__).resolve().parent.parent
CODE = [ROOT / "app.py", *sorted((ROOT / "core").rglob("*.py")), *sorted((ROOT / "pages_src").rglob("*.py")),
        *sorted((ROOT / "scripts").rglob("*.py")), *sorted((ROOT / "pages_src").rglob("*.html")),
        *sorted((ROOT / ".github" / "workflows").glob("*.yml")), *sorted((ROOT / ".streamlit").glob("*.example"))]
# a spreadsheet ID: 40-46 letters / digits / - / _, in quotes or inside a sheet link (".../spreadsheets/d/<id>/")
SHEET_ID = re.compile(r"""(?:["'=]|/spreadsheets/d/)([A-Za-z0-9_-]{40,46})(?=["'/?#\s]|$)""")


def _looks_like_id(s: str) -> bool:
    return bool(re.search(r"[0-9]", s) and re.search(r"[A-Z]", s) and re.search(r"[a-z]", s))
DOC = ROOT / "docs" / "sheets" / "sheet-inventory.md"


def _ids_in_code() -> dict[str, str]:
    """{spreadsheet ID: 'file:line'} for every sheet ID written in the code."""
    found = {}
    for f in CODE:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for sid in filter(_looks_like_id, SHEET_ID.findall(line)):
                found.setdefault(sid, f"{f.relative_to(ROOT)}:{n}")
    return found


# ------------------------------------------------------------------ the push check

def test_every_sheet_in_the_code_is_registered():
    known = {sid for sid, _ in reg.SHEETS.values()}
    new = {sid: where for sid, where in _ids_in_code().items() if sid not in known}
    assert not new, ("A Google Sheet in the code is not in the sheet register. For each one, add a line to SHEETS "
                     "in core/sheet_registry.py (short name, ID, what it is) and a row to "
                     "docs/sheets/sheet-inventory.md:\n" + "\n".join(f"  {sid}  ({w})" for sid, w in new.items()))


def test_every_registered_sheet_is_documented():
    doc = DOC.read_text(encoding="utf-8")
    missing = [f"{name} ({sid}): {what}" for name, (sid, what) in reg.SHEETS.items() if sid[:8] not in doc]
    assert not missing, ("These registered sheets have no row in docs/sheets/sheet-inventory.md "
                         "(the row must show the start of the ID):\n  " + "\n  ".join(missing))


def test_register_names_and_ids_are_unique():
    ids = [sid for sid, _ in reg.SHEETS.values()]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z][a-z0-9_]*", n) for n in reg.SHEETS)


def test_no_code_reaches_google_sheets_around_the_counter():
    """Every Sheets request goes through gspread (where it is counted); a raw call to the Sheets API would not be."""
    raw = [f"{f.relative_to(ROOT)}:{n}" for f in CODE
           for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
           if "sheets.googleapis.com" in line]
    assert not raw, ("Code calls the Google Sheets API directly, so its traffic is not counted. Use gspread "
                     "instead:\n  " + "\n  ".join(raw))


# ------------------------------------------------------------------ traffic per sheet

class _Resp:
    ok = True


class _Session:
    def __init__(self):
        self.calls = []

    def request(self, **kw):
        self.calls.append((kw["method"], kw["url"]))
        return _Resp()


def _client():
    from gspread.http_client import HTTPClient
    c = HTTPClient.__new__(HTTPClient)
    c.session, c.timeout = _Session(), None
    return c


def test_every_request_is_counted_per_sheet_reads_and_writes():
    sheets.SHEET_STATS.clear()
    c = _client()
    main = reg.SHEETS["main"][0]
    c.request("get", f"https://sheets.googleapis.com/v4/spreadsheets/{main}/values/A1")
    c.request("post", f"https://sheets.googleapis.com/v4/spreadsheets/{main}:batchUpdate")
    c.request("put", f"https://sheets.googleapis.com/v4/spreadsheets/{reg.SHEETS['avo'][0]}/values/A1")
    c.request("get", "https://sheets.googleapis.com/v4/spreadsheets/1NewSheetNobodyRegisteredYetAbcdefgh123456")
    c.request("post", "https://www.googleapis.com/upload/drive/v3/files")       # not a sheet: not counted
    assert len(c.session.calls) == 5                                             # every call still went out
    assert sheets.SHEET_STATS == {"main": [1, 1], "avo": [0, 1], "unlisted:1NewSh": [1, 0]}
    assert sheets.sheet_report() == "quota_sheets=main:1r/1w;avo:0r/1w;unlisted:1NewSh:1r/0w"
    assert sheets.sheet_report() == "quota_sheets=-"                            # reset after the report


def test_counter_is_installed_once_and_hourly_line_carries_it():
    from gspread.http_client import HTTPClient
    first = HTTPClient.request
    sheets._install_sheet_counter()
    assert HTTPClient.request is first and getattr(first, "_mt_counted", False)
    assert "quota_sheets=" in sheets.quota_report()


def test_a_sheet_set_by_a_secret_only_is_flagged(monkeypatch):
    """A secret can add a sheet without any code change (so no push check sees it): it is counted as
    unlisted and named in the 8 AM line until it is registered."""
    new = "1PuneOpsTrackerViaSecretAbCdEfGhIjKlMnOpQ"
    monkeypatch.setattr(reg, "_configured", lambda: {new: "ops_pun", reg.SHEETS["main"][0]: "main"})
    reg._CACHE.update(at=0.0, map={})
    reg.SEEN_UNLISTED.clear()
    assert reg.label(new) == "unlisted:1PuneO"
    assert reg.label(reg.SHEETS["prod_hyd"][0]) == "prod_hyd"
    assert reg.label("1SomethingElseNobodyKnowsAbCdEfGhIjKlMnOp") == "unlisted:1Somet"
    assert reg.unregistered() == ["ops_pun 1PuneO (setting)", "1Somet (used)"]
    reg.SEEN_UNLISTED.clear()
    reg._CACHE.update(at=0.0, map={})


def test_push_check_finds_ids_in_links_too():
    line = 'URL = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd/edit"'
    assert list(filter(_looks_like_id, SHEET_ID.findall(line))) == ["1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd"]
    assert list(filter(_looks_like_id, SHEET_ID.findall('x = "' + "-" * 44 + '"'))) == []


def test_default_settings_name_each_city_sheet():
    reg._CACHE.update(at=0.0, map={})
    names = set(reg.labels().values())
    assert {"main", "mapping", "ops_blr", "ops_mum", "ops_chn", "ops_del", "ops_hyd",
            "prod_blr", "prod_mum", "prod_chn", "prod_hyd", "avo"} <= names


# ------------------------------------------------------------------ the 8 AM missing-tab check

def _meta(*tabs):
    return {"sheets": [{"properties": {"title": t, "sheetId": i}} for i, t in tabs]}


def test_missing_tabs_by_name_or_gid():
    meta = _meta((0, "All Cux City"), (339596934, "Renamed dispatch tab"))
    assert reg.missing_tabs(meta, ["All Cux City", "New"], {}) == ["New"]
    # the dispatch tab is found by its gid even after a rename
    assert reg.missing_tabs(meta, ["Auto03-BLR_MTDispatch-Live"], {"Auto03-BLR_MTDispatch-Live": 339596934}) == []


def test_check_tabs_reports_missing_and_closed(monkeypatch):
    class _Err(Exception):
        class response:
            status_code = 403
    monkeypatch.setattr(reg, "_needs", lambda: {
        "main": {"id": "A", "tabs": ["All Cux City", "New"], "gids": {}},
        "prod_hyd": {"id": "B", "tabs": ["Auto"], "gids": {}},
        "ops_mum": {"id": "C", "tabs": ["Auto"], "gids": {}}})

    def fetch(sid):
        if sid == "C":
            raise _Err()
        return {"A": _meta((0, "All Cux City"), (1, "New")), "B": _meta((0, "Manual"))}[sid]
    assert reg.check_tabs(fetch) == 'tabs: MISSING prod_hyd:"Auto" | cannot open ops_mum (403)'
    monkeypatch.setattr(reg, "_needs", lambda: {"main": {"id": "A", "tabs": ["New"], "gids": {}}})
    assert reg.check_tabs(fetch) == "tabs: all present (1 sheets)"


def test_tab_check_runs_once_a_day_at_8(monkeypatch):
    monkeypatch.setattr(reg, "check_tabs", lambda fetch: "tabs: all present (12 sheets)")
    reg._DONE["day"] = None
    assert reg.daily_tab_check(datetime(2026, 12, 16, 9, 5)) == ""        # not the 8 AM run
    first = reg.daily_tab_check(datetime(2026, 12, 16, 7, 58))
    assert first != ""                                                   # local copy: skipped, still reported
    assert reg.daily_tab_check(datetime(2026, 12, 16, 8, 6)) == ""       # the backup run of the same hour
    assert reg.daily_tab_check(datetime(2026, 12, 17, 8, 1)) != ""       # next day
    reg._DONE["day"] = None
