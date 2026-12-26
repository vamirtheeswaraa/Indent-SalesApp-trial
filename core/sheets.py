"""Google Sheets access (gspread + service account) with a local CSV fallback.

Everything is read and written by header name. Both back ends expose the
same small API:

    read(tab) / read_many(tabs)      -> pandas DataFrame(s), all values str,
                                        plus a `_row` column (sheet row number)
    append_dicts(tab, dicts)         -> (first_row, last_row) written
    update_cells(tab, row, {col: v}) -> update some cells of one row
    delete_rows(tab, first, last)    -> only used to undo the app's own
                                        just-written rows after a clash
    ensure_tabs()                    -> create missing tabs with headers
"""
from __future__ import annotations

import csv
import os
import re
import threading
import time
from pathlib import Path

import pandas as pd

from core import config
from core.schema import TABS, norm_header


class SheetError(Exception):
    """A problem talking to the sheet, with a message fit to show users."""


# --------------------------------------------------------------------------
# Helpers shared by both back ends
# --------------------------------------------------------------------------

def _cell_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def _to_cell(v):
    """Python value -> value written to the sheet (RAW)."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _canonical_for(tab: str, header_cell: str) -> str | None:
    key = norm_header(header_cell)
    if not key:
        return None
    for canon in TABS.get(tab, []):
        if norm_header(canon) == key:
            return canon
    return None


def frame_from_values(tab: str, values: list[list]) -> pd.DataFrame:
    """Turn raw cell values (row 1 = header) into a DataFrame.

    Columns are renamed to their canonical names when they match ignoring
    case, spaces, '-' and '_'. Missing canonical columns are added empty.
    Blank rows are dropped. `_row` keeps the 1-based sheet row number.
    """
    canon_cols = TABS.get(tab, [])
    if not values:
        return pd.DataFrame(columns=canon_cols + ["_row"])
    header = [_cell_str(h).strip() for h in values[0]]
    keep: list[tuple[int, str]] = []
    seen: set[str] = set()
    for i, h in enumerate(header):
        if not h:
            continue
        name = _canonical_for(tab, h) or h
        if name in seen:
            continue
        seen.add(name)
        keep.append((i, name))
    records = []
    for r_idx, row in enumerate(values[1:], start=2):
        rec = {name: (_cell_str(row[i]).strip() if i < len(row) else "") for i, name in keep}
        if not any(rec.values()):
            continue
        rec["_row"] = r_idx
        records.append(rec)
    df = pd.DataFrame(records, columns=[n for _, n in keep] + ["_row"])
    for c in canon_cols:
        if c not in df.columns:
            df[c] = ""
    return df


def _parse_updated_range(rng: str) -> tuple[int, int]:
    m = re.search(r"![A-Z]+(\d+)(?::[A-Z]+(\d+))?$", rng or "")
    if not m:
        raise SheetError("Saved, but could not read back where the rows were written.")
    first = int(m.group(1))
    last = int(m.group(2) or first)
    return first, last


# 17 Dec: a version number per tab, raised by every write that goes through a backend (any user, any page:
# the whole app is one process). Cached reads are keyed by it (indents._cached_tab), so a save shows to
# everyone at once and a save never throws away the cached copies of the tabs it did not touch. Before, every
# save cleared every cached tab for every user, so at busy times each page re-read everything from Google.
_VERSIONS: dict[str, int] = {}
_VLOCK = threading.Lock()


def tab_version(tab: str) -> int:
    return _VERSIONS.get(tab, 0)


def bump(tab: str) -> None:
    with _VLOCK:
        _VERSIONS[tab] = _VERSIONS.get(tab, 0) + 1


_RAW_WRITES = ("_append_raw", "_update_raw", "_delete_raw", "_replace_raw", "_create_tab", "_set_header")


class _Base:
    mode = "base"

    def __init_subclass__(cls, **kw):
        """Every backend's raw writes raise the tab's version (after the write, also when it fails half way),
        including the few callers that use the raw methods directly (master_add, bulk_import, fill_new)."""
        super().__init_subclass__(**kw)
        for name in _RAW_WRITES:
            fn = cls.__dict__.get(name)
            if fn is None or getattr(fn, "_bumps", False):
                continue

            def wrap(self, tab, *a, _fn=fn, **k):
                try:
                    return _fn(self, tab, *a, **k)
                finally:
                    bump(tab)
            wrap._bumps = True
            wrap.__name__ = fn.__name__
            wrap.__doc__ = fn.__doc__
            setattr(cls, name, wrap)

    def __init__(self):
        self._headers: dict[str, list[str]] = {}

    # raw operations implemented by subclasses ----------------------------
    def list_tabs(self) -> list[str]: raise NotImplementedError
    def _get_values(self, tabs: list[str]) -> dict[str, list[list]]: raise NotImplementedError
    def _append_raw(self, tab: str, rows: list[list]) -> tuple[int, int]: raise NotImplementedError
    def _update_raw(self, tab: str, row: int, cells: dict[int, object]) -> None: raise NotImplementedError
    def _delete_raw(self, tab: str, first: int, last: int) -> None: raise NotImplementedError
    def _create_tab(self, tab: str, header: list[str]) -> None: raise NotImplementedError
    def _set_header(self, tab: str, header: list[str]) -> None: raise NotImplementedError

    # public API ----------------------------------------------------------
    def read_values(self, tab: str) -> list[list]:
        """Raw values of any tab (used for the team's own mapping tabs)."""
        return self._get_values([tab]).get(tab, [])

    def read_values_many(self, tabs: list[str]) -> dict[str, list[list]]:
        """Raw values of several tabs in one call; missing tabs give []."""
        return self._get_values(tabs)

    def read_many(self, tabs: list[str]) -> dict[str, pd.DataFrame]:
        raw = self._get_values(tabs)
        out = {}
        for tab in tabs:
            values = raw.get(tab, [])
            self._headers[tab] = [_cell_str(h).strip() for h in values[0]] if values else []
            out[tab] = frame_from_values(tab, values)
        return out

    def read(self, tab: str) -> pd.DataFrame:
        return self.read_many([tab])[tab]

    def _header(self, tab: str) -> list[str]:
        """Current header of a tab; creates the tab or adds missing columns."""
        header = self._headers.get(tab)
        if header is None:
            values = self._get_values([tab]).get(tab, [])
            header = [_cell_str(h).strip() for h in values[0]] if values else []
        if tab not in self.list_tabs():
            header = list(TABS.get(tab, []))
            self._create_tab(tab, header)
        elif not any(header):
            header = list(TABS.get(tab, []))
            self._set_header(tab, header)
        present = {_canonical_for(tab, h) for h in header}
        missing = [c for c in TABS.get(tab, []) if c not in present]
        if missing:
            header = header + missing
            self._set_header(tab, header)
        self._headers[tab] = header
        return header

    def _row_from_dict(self, tab: str, header: list[str], d: dict) -> list:
        row = []
        for h in header:
            canon = _canonical_for(tab, h) or h
            row.append(_to_cell(d.get(canon, "")))
        return row

    def append_dicts(self, tab: str, dicts: list[dict]) -> tuple[int, int]:
        if not dicts:
            return (0, -1)
        header = self._header(tab)
        rows = [self._row_from_dict(tab, header, d) for d in dicts]
        return self._append_raw(tab, rows)

    def update_cells(self, tab: str, row_number: int, values: dict) -> None:
        header = self._header(tab)
        cells: dict[int, object] = {}
        for col_idx, h in enumerate(header):
            canon = _canonical_for(tab, h) or h
            if canon in values:
                cells[col_idx] = _to_cell(values[canon])
        if cells:
            self._update_raw(tab, row_number, cells)

    def update_rows(self, tab: str, rows: list[int], values: dict) -> None:
        """24 Dec: the same values on several rows (e.g. who / when on every item row of an indent's latest
        version). One write when the rows and the columns each sit side by side, else one cell at a time."""
        rows = sorted({int(r) for r in rows if int(r) >= 2})
        if not rows:
            return
        cols = [c for c in values]
        if rows == list(range(rows[0], rows[-1] + 1)):
            self.write_block(tab, rows[0], cols, [[values[c] for c in cols] for _ in rows])
            return
        for r in rows:
            self.update_cells(tab, r, values)

    def write_block(self, tab: str, first_row: int, cols: list[str], values: list[list]) -> None:
        """Write a block of rows for these columns from `first_row` down (columns added to the header when
        missing). One request when the columns sit side by side in the sheet."""
        if not values:
            return
        header = self._header(tab)
        canon = [_canonical_for(tab, h) or h for h in header]
        missing = [c for c in cols if c not in canon]
        if missing:
            header = header + missing
            self._set_header(tab, header)
            self._headers[tab] = header
            canon = canon + missing
        idx = [canon.index(c) for c in cols]
        if idx == list(range(idx[0], idx[0] + len(idx))):
            self._block_raw(tab, first_row, idx[0], [[_to_cell(v) for v in row] for row in values])
            return
        for i, row in enumerate(values):
            self._update_raw(tab, first_row + i, {c: _to_cell(v) for c, v in zip(idx, row)})

    def _block_raw(self, tab: str, first_row: int, first_col: int, values: list[list]) -> None:
        for i, row in enumerate(values):
            self._update_raw(tab, first_row + i, {first_col + j: v for j, v in enumerate(row)})

    def delete_rows(self, tab: str, first: int, last: int) -> None:
        if last >= first >= 2:
            self._delete_raw(tab, first, last)

    def replace_tab(self, tab: str, values: list[list]) -> None:
        """Overwrite a whole tab with these values (creates it if missing).
        Only for report tabs such as Production_Sheet, never for data tabs."""
        if tab not in self.list_tabs():
            self._create_tab(tab, [])
        self._replace_raw(tab, [[_to_cell(v) for v in row] for row in values])

    def _replace_raw(self, tab: str, values: list[list]) -> None: raise NotImplementedError

    def highlight(self, tab: str, first_row: int, last_row: int, cols: list[int],
                  rgb: tuple[float, float, float] = (1.0, 0.95, 0.6)) -> None:
        """Colour these cells (1-based rows, 0-based columns); Google Sheets only."""
        return None

    def color_rows(self, tab: str, n_cols: int, groups: dict, n_rows: int = 0) -> None:
        """Report tabs: clear old colours, bold header, then colour whole rows
        ({(r, g, b): [1-based row numbers]}). Google Sheets only."""
        return None

    def ensure_tabs(self, tabs: list[str] | None = None) -> list[str]:
        """Create any missing app tabs (header row only). Returns created names."""
        created = []
        existing = set(self.list_tabs())
        for tab in tabs or list(TABS):
            if tab not in existing:
                self._create_tab(tab, list(TABS[tab]))
                created.append(tab)
            else:
                self._header(tab)  # adds missing header columns, if any
        return created


# --------------------------------------------------------------------------
# Google Sheets
# --------------------------------------------------------------------------

_RETRY_DELAYS = [1, 2, 4, 8, 16]
_RETRY_CODES = {429, 500, 502, 503, 504}


def _friendly(code: int | None, err: Exception) -> str:
    if code == 429:
        return ("Google Sheets is busy (too many requests this minute). "
                "Nothing was lost; please try again in a minute.")
    if code == 403:
        return ("The app's service account cannot open the sheet. Share the sheet "
                "with the service account email as Editor.")
    if code == 404:
        return "The Google Sheet was not found. Check `sheet_id` in the app secrets."
    if code and code >= 500:
        return "Google Sheets is temporarily unavailable. Please try again shortly."
    return f"Could not reach Google Sheets ({err})."


# Measurement only (see docs/sheets-monitoring.md). Order = order in the hourly result line.
QUOTA_STATS = {"calls": 0, "retry": 0, "gaveup": 0, "mapping_fallback": 0,
               "calls_dispatch": 0, "calls_mapping": 0,
               "down_retry": 0, "down_gaveup": 0, "net_retry": 0, "net_gaveup": 0}


# Per tab (9 Dec): Google requests per tab, split into reads and writes, for the hourly result line
# (`quota_tabs=`). Main-sheet tabs by name, New Mapping tabs as "Map:<tab>", the ops sheets as
# "Ops:<city>". A request that touches no one tab (opening a sheet, listing its tabs) counts under
# "(sheet info)". One batched read of several tabs is one request but counts 1 read for each tab.
TAB_STATS: dict[str, list[int]] = {}     # label -> [reads, writes]
_TAB_SCOPE = threading.local()


class tab_scope:
    """`with tab_scope("Indent_Lines", "w"):` - Google requests inside count for that tab.
    Measurement only: never changes what is read or written."""

    def __init__(self, label, kind: str = "r"):
        self.labels = [label] if isinstance(label, str) else list(label)
        self.kind = 1 if kind == "w" else 0

    def __enter__(self):
        self.prev = getattr(_TAB_SCOPE, "cur", None)
        _TAB_SCOPE.cur = (self.labels, self.kind)
        return self

    def __exit__(self, *exc):
        _TAB_SCOPE.cur = self.prev
        return False


def current_tabs() -> list[str]:
    """The labels of the tab scope in force (for a write inside a read scope)."""
    cur = getattr(_TAB_SCOPE, "cur", None)
    return list(cur[0]) if cur else ["(sheet info)"]


def _count_tab() -> None:
    labels, kind = getattr(_TAB_SCOPE, "cur", None) or (["(sheet info)"], 0)
    for label in labels:
        TAB_STATS.setdefault(label, [0, 0])[kind] += 1


def tab_report(reset: bool = True) -> str:
    """'quota_tabs=Indent_Lines:42r/9w;...' busiest first (spaces in names become '_')."""
    items = sorted(TAB_STATS.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0]))
    if reset:
        TAB_STATS.clear()
    body = ";".join(f"{k.replace(' ', '_')}:{r}r/{w}w" for k, (r, w) in items)
    return f"quota_tabs={body or '-'}"


def _log(event: str, count: bool = True, **fields) -> None:
    """One line to the server log. Never writes to a sheet."""
    if count and event in QUOTA_STATS:
        QUOTA_STATS[event] += 1
    extra = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"[sheets] {event} {extra}".rstrip(), flush=True)


def _kind(code: int | None, network: bool = False) -> str | None:
    """Which counter family an error belongs to: '' = quota (429), 'down_' = Google temporarily
    unavailable (500-504), 'net_' = connection dropped / timed out, None = not counted (403, 404 …)."""
    if network:
        return "net_"
    if code == 429:
        return ""
    if code in _RETRY_CODES:
        return "down_"
    return None


def _note(event: str, kind: str | None, code: int | None, op: str, src: str, **fields) -> None:
    """Count a retry / give-up in its family and write its log line (logged even when not counted)."""
    key = None if kind is None else f"{kind}{event}"
    if key in QUOTA_STATS:
        QUOTA_STATS[key] += 1
    _log(event, count=False, code=code, **fields, op=op, src=src)


def counted(src: str, fn, *args, **kwargs):
    """One direct Google request that has no retry (src 'dispatch' or 'mapping'): count it, note a
    failure, and hand back the result or the very same error, unchanged."""
    QUOTA_STATS[f"calls_{src}"] += 1
    _count_tab()
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        import gspread
        import requests
        op = getattr(fn, "__name__", "?")
        if isinstance(e, gspread.exceptions.APIError):
            code = getattr(getattr(e, "response", None), "status_code", None)
            _note("gaveup", _kind(code), code, op, src, attempts=1)
        elif isinstance(e, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
            _note("gaveup", _kind(None, network=True), None, op, src, attempts=1)
        raise


def retried(src: str, fn, *args, **kwargs):
    """One direct Google request WITH the main path's retry (15 Dec: the dispatch sheet sync, which
    was giving up at once on every 429). Counts as one request; on 429, 500-504 or a dropped
    connection it waits 1, 2, 4, 8, 16 s and asks again, counting each retry. If it still fails, or
    the error is one a retry cannot help (403, 404 …), the very same error is raised, as `counted`
    does, so callers see no change apart from fewer failures."""
    import gspread
    import requests
    QUOTA_STATS[f"calls_{src}"] += 1
    _count_tab()
    op = getattr(fn, "__name__", "?")
    for attempt in range(len(_RETRY_DELAYS) + 1):
        try:
            return fn(*args, **kwargs)
        except gspread.exceptions.APIError as e:
            err, code = e, getattr(getattr(e, "response", None), "status_code", None)
            kind, retry = _kind(code), code in _RETRY_CODES
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            err, code, kind, retry = e, None, _kind(None, network=True), True
        if retry and attempt < len(_RETRY_DELAYS):
            _note("retry", kind, code, op, src, attempt=attempt + 1)
            _wait(_RETRY_DELAYS[attempt])
            continue
        _note("gaveup", kind, code, op, src, attempts=attempt + 1)
        raise err


# Per sheet (16 Dec): every request the app sends to Google Sheets, counted per spreadsheet at the one place
# all of them pass (gspread's HTTPClient.request), so a sheet added later is counted without any extra code.
# GET = read, anything else = write. Each retry is its own request, as Google counts it. The short names come
# from core/sheet_registry.py; an unregistered sheet shows as "unlisted:<first 6 of its ID>".
SHEET_STATS: dict[str, list[int]] = {}     # short name -> [reads, writes]
_SHEET_URL = re.compile(r"/spreadsheets/([A-Za-z0-9_-]{20,})")


def _count_sheet(method: str, url: str, account: int = 1) -> None:
    try:
        m = _SHEET_URL.search(str(url or ""))
        if not m:
            return
        from core import sheet_registry
        name = sheet_registry.label(m.group(1)) + ("@2" if account == 2 else "")
        SHEET_STATS.setdefault(name, [0, 0])[0 if str(method).upper() == "GET" else 1] += 1
    except Exception:  # noqa: BLE001 - counting never gets in the way of a request
        pass


def _log_traffic(method, url, args, kwargs, status, account: int = 1) -> None:
    """The same request for the 10-minute Traffic_Log (core/traffic_log.py), with its answer code."""
    try:
        m = _SHEET_URL.search(str(url or ""))
        if not m:
            return
        from core import sheet_registry, traffic_log
        params = kwargs.get("params", args[0] if len(args) > 0 else None)
        body = kwargs.get("json", args[2] if len(args) > 2 else None)
        name = sheet_registry.label(m.group(1)) + ("@2" if account == 2 else "")   # 17 Dec: second account
        traffic_log.note(name, method, url, params, body, int(status or 0))
    except Exception:  # noqa: BLE001
        pass


def _page_google(seconds: float, call: bool) -> None:
    """17 Dec: time the page being opened spent on Google (core/page_timing.py). Never raises."""
    try:
        from core import page_timing
        page_timing.add_google(seconds, call)
    except Exception:  # noqa: BLE001
        pass


def _wait(seconds: float) -> None:
    """The wait before a retry; it counts as time waiting for Google for the page being opened."""
    time.sleep(seconds)
    _page_google(seconds, False)


def _install_sheet_counter() -> None:
    """Wrap gspread's single request method once per process (measurement only; same call, same answer)."""
    try:
        from gspread.http_client import HTTPClient
    except Exception:  # noqa: BLE001
        return
    if getattr(HTTPClient.request, "_mt_counted", False):
        return
    orig = HTTPClient.request

    def request(self, method, endpoint, *args, **kwargs):
        account = getattr(self, "_mt_account", 1)          # 17 Dec: 2 = the second service account (core/accounts.py)
        _count_sheet(method, endpoint, account)
        status = 200
        t0 = time.perf_counter()
        try:
            resp = orig(self, method, endpoint, *args, **kwargs)
            status = getattr(resp, "status_code", 200)
            return resp
        except Exception as e:  # noqa: BLE001 - noted, then passed on unchanged
            status = getattr(getattr(e, "response", None), "status_code", 0) or 0
            raise
        finally:
            _log_traffic(method, endpoint, args, kwargs, status, account)
            _page_google(time.perf_counter() - t0, True)

    request._mt_counted = True
    request.__wrapped__ = orig
    HTTPClient.request = request


_install_sheet_counter()


def sheet_report(reset: bool = True) -> str:
    """'quota_sheets=main:120r/30w;ops_blr:8r/4w;...' busiest first."""
    items = sorted(SHEET_STATS.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0]))
    if reset:
        SHEET_STATS.clear()
    body = ";".join(f"{k}:{r}r/{w}w" for k, (r, w) in items)
    return f"quota_sheets={body or '-'}"


def quota_report(reset: bool = True) -> str:
    """Compact summary for the hourly result line."""
    s = dict(QUOTA_STATS)
    if reset:
        try:                                          # 16 Dec: the 10-minute Traffic_Log keeps these counts
            from core import traffic_log
            traffic_log.absorb_reset(s)
        except Exception:  # noqa: BLE001
            pass
        for k in QUOTA_STATS:
            QUOTA_STATS[k] = 0
    return (" ".join(f"quota_{k}={v}" for k, v in s.items()) + " " + tab_report(reset)
            + " " + sheet_report(reset))


class GoogleBackend(_Base):
    mode = "gsheets"

    def __init__(self, sheet_id: str, sa_info: dict):
        super().__init__()
        import gspread
        from google.oauth2.service_account import Credentials

        self._gspread = gspread
        creds = Credentials.from_service_account_info(
            sa_info, scopes=["https://www.googleapis.com/auth/spreadsheets",
                             "https://www.googleapis.com/auth/drive"])
        self.creds = creds
        self.client = gspread.authorize(creds)
        self.sheet_id = sheet_id
        self.service_email = sa_info.get("client_email", "")
        self._ss = None
        self._ws: dict[str, object] = {}
        self._tabs_cache: tuple[float, list[str]] | None = None

    def _call(self, fn, *args, **kwargs):
        import requests

        QUOTA_STATS["calls"] += 1
        _count_tab()
        for attempt in range(len(_RETRY_DELAYS) + 1):
            try:
                return fn(*args, **kwargs)
            except self._gspread.exceptions.APIError as e:
                resp = getattr(e, "response", None)
                code = getattr(resp, "status_code", None)
                if code in _RETRY_CODES and attempt < len(_RETRY_DELAYS):
                    _note("retry", _kind(code), code, getattr(fn, "__name__", "?"), "main",
                          attempt=attempt + 1)
                    _wait(_RETRY_DELAYS[attempt])
                    continue
                _note("gaveup", _kind(code), code, getattr(fn, "__name__", "?"), "main",
                      attempts=attempt + 1)
                raise SheetError(_friendly(code, e)) from e
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                if attempt < len(_RETRY_DELAYS):
                    _note("retry", _kind(None, network=True), None, getattr(fn, "__name__", "?"), "main",
                          attempt=attempt + 1)
                    _wait(_RETRY_DELAYS[attempt])
                    continue
                _note("gaveup", _kind(None, network=True), None, getattr(fn, "__name__", "?"), "main",
                      attempts=attempt + 1)
                raise SheetError(_friendly(None, e)) from e
            except self._gspread.exceptions.SpreadsheetNotFound as e:
                raise SheetError(_friendly(404, e)) from e

    @property
    def ss(self):
        if self._ss is None:
            self._ss = self._call(self.client.open_by_key, self.sheet_id)
        return self._ss

    def list_tabs(self) -> list[str]:
        if self._tabs_cache and time.time() - self._tabs_cache[0] < 300:
            return self._tabs_cache[1]
        sheets = self._call(self.ss.worksheets)
        self._ws = {w.title: w for w in sheets}
        names = [w.title for w in sheets]
        self._tabs_cache = (time.time(), names)
        return names

    def _worksheet(self, tab: str):
        if tab not in self._ws:
            self._tabs_cache = None
            self.list_tabs()
        if tab not in self._ws:
            raise SheetError(f"The tab '{tab}' does not exist in the sheet.")
        return self._ws[tab]

    def _get_values(self, tabs: list[str]) -> dict[str, list[list]]:
        existing = set(self.list_tabs())
        wanted = [t for t in tabs if t in existing]
        out: dict[str, list[list]] = {t: [] for t in tabs}
        if not wanted:
            return out
        ranges = ["'" + t.replace("'", "''") + "'" for t in wanted]
        with tab_scope(wanted, "r"):
            resp = self._call(self.ss.values_batch_get, ranges,
                              params={"valueRenderOption": "UNFORMATTED_VALUE",
                                      "dateTimeRenderOption": "FORMATTED_STRING"})
        for tab, vr in zip(wanted, resp.get("valueRanges", [])):
            out[tab] = vr.get("values", [])
        return out

    def _append_raw(self, tab, rows):
        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            resp = self._call(ws.append_rows, rows, value_input_option="RAW",
                              insert_data_option="INSERT_ROWS", table_range="A1")
            return _parse_updated_range(((resp or {}).get("updates") or {}).get("updatedRange", ""))

    def _update_raw(self, tab, row, cells):
        from gspread.utils import rowcol_to_a1

        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            data = [{"range": rowcol_to_a1(row, c + 1), "values": [[v]]} for c, v in cells.items()]
            self._call(ws.batch_update, data, value_input_option="RAW")

    def _block_raw(self, tab, first_row, first_col, values):
        from gspread.utils import rowcol_to_a1

        ws = self._worksheet(tab)
        last = rowcol_to_a1(first_row + len(values) - 1, first_col + max(len(r) for r in values))
        rng = f"{rowcol_to_a1(first_row, first_col + 1)}:{last}"
        need = first_row + len(values) - 1
        with tab_scope(tab, "w"):
            if need > ws.row_count:
                self._call(ws.add_rows, need - ws.row_count)
            self._call(ws.update, range_name=rng, values=[list(r) for r in values], value_input_option="RAW")

    def highlight(self, tab, first_row, last_row, cols, rgb=(1.0, 0.95, 0.6)):
        from gspread.utils import rowcol_to_a1

        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            fmt = {"backgroundColor": {"red": rgb[0], "green": rgb[1], "blue": rgb[2]}}
            for c in cols:
                rng = f"{rowcol_to_a1(first_row, c + 1)}:{rowcol_to_a1(last_row, c + 1)}"
                self._call(ws.format, rng, fmt)

    def color_rows(self, tab, n_cols, groups, n_rows=0):
        from gspread.utils import rowcol_to_a1

        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            last = rowcol_to_a1(max(ws.row_count, n_rows, 1), max(n_cols, 1))
            fmts = [{"range": f"A1:{last}", "format": {"backgroundColor": {"red": 1, "green": 1, "blue": 1},
                                                       "textFormat": {"bold": False}}},
                    {"range": f"A1:{rowcol_to_a1(1, max(n_cols, 1))}", "format": {"textFormat": {"bold": True}}}]
            for rgb, rows in groups.items():
                for r in rows:
                    fmts.append({"range": f"{rowcol_to_a1(r, 1)}:{rowcol_to_a1(r, n_cols)}",
                                 "format": {"backgroundColor": {"red": rgb[0], "green": rgb[1], "blue": rgb[2]}}})
            self._call(ws.batch_format, fmts)

    def _delete_raw(self, tab, first, last):
        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            self._call(ws.delete_rows, first, last)

    def _replace_raw(self, tab, values):
        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            need_rows, need_cols = max(len(values), 1) + 10, max((len(r) for r in values), default=1)
            if ws.row_count < need_rows:
                self._call(ws.add_rows, need_rows - ws.row_count)
            if ws.col_count < need_cols:
                self._call(ws.add_cols, need_cols - ws.col_count)
            self._call(ws.clear)
            if values:
                self._call(ws.update, range_name="A1", values=values, value_input_option="RAW")

    def _create_tab(self, tab, header):
        with tab_scope(tab, "w"):
            ws = self._call(self.ss.add_worksheet, title=tab, rows=1000, cols=max(len(header), 8))
            if header:
                self._call(ws.update, range_name="A1", values=[header], value_input_option="RAW")
            try:
                self._call(ws.freeze, rows=1)
            except SheetError:
                pass
            self._ws[tab] = ws
            self._tabs_cache = None
            self._headers[tab] = list(header)

    def _set_header(self, tab, header):
        ws = self._worksheet(tab)
        with tab_scope(tab, "w"):
            if ws.col_count < len(header):
                self._call(ws.add_cols, len(header) - ws.col_count)
            self._call(ws.update, range_name="A1", values=[header], value_input_option="RAW")
            self._headers[tab] = list(header)

    def sheet_url(self) -> str:
        return f"https://docs.google.com/spreadsheets/d/{self.sheet_id}/edit"

    def upload_pdf(self, name: str, data: bytes, folder_id: str) -> str:
        """Upload a PDF into a Drive folder (must be in a Shared drive the
        service account can edit). Returns the file's web link."""
        import json
        from google.auth.transport.requests import AuthorizedSession

        sess = AuthorizedSession(self.creds)
        from core.mailer import file_mime
        mime = file_mime(name)
        meta = {"name": name, "parents": [folder_id], "mimeType": mime}
        files = {"metadata": ("metadata", json.dumps(meta), "application/json; charset=UTF-8"),
                 "file": (name, data, mime)}
        r = sess.post("https://www.googleapis.com/upload/drive/v3/files"
                      "?uploadType=multipart&supportsAllDrives=true&fields=id,webViewLink",
                      files=files, timeout=90)
        if r.status_code >= 400:
            reason = r.text[:300]
            if "storageQuotaExceeded" in reason or "storage quota" in reason.lower():
                raise SheetError("Drive refused the file: the PO folder must be in a Shared drive "
                                 "(service accounts cannot store files in My Drive).")
            if "accessNotConfigured" in reason or "has not been used" in reason:
                raise SheetError("Enable the Google Drive API in the Google Cloud project to store PO files.")
            raise SheetError(f"Drive upload failed ({r.status_code}): {reason}")
        j = r.json()
        return j.get("webViewLink") or f"https://drive.google.com/file/d/{j.get('id')}/view"


# --------------------------------------------------------------------------
# Local CSV files (development without Google credentials)
# --------------------------------------------------------------------------

class LocalBackend(_Base):
    mode = "local"
    service_email = "(local mode, no service account)"

    def __init__(self, folder: str | os.PathLike):
        super().__init__()
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, tab: str) -> Path:
        return self.folder / f"{tab}.csv"

    def _read_file(self, tab: str) -> list[list[str]]:
        p = self._path(tab)
        if not p.exists():
            return []
        with p.open(newline="", encoding="utf-8") as f:
            return [row for row in csv.reader(f)]

    def _write_file(self, tab: str, values: list[list]) -> None:
        p = self._path(tab)
        tmp = p.with_suffix(".tmp")
        with tmp.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([[_cell_str(v) for v in row] for row in values])
        tmp.replace(p)

    def list_tabs(self) -> list[str]:
        return sorted(p.stem for p in self.folder.glob("*.csv"))

    def _get_values(self, tabs):
        with self._lock:
            return {t: self._read_file(t) for t in tabs}

    def _append_raw(self, tab, rows):
        with self._lock:
            values = self._read_file(tab)
            first = len(values) + 1
            values.extend(rows)
            self._write_file(tab, values)
            return first, first + len(rows) - 1

    def _update_raw(self, tab, row, cells):
        with self._lock:
            values = self._read_file(tab)
            if row > len(values):
                raise SheetError(f"Row {row} not found in {tab}.")
            r = values[row - 1]
            for c, v in cells.items():
                while len(r) <= c:
                    r.append("")
                r[c] = _cell_str(v)
            self._write_file(tab, values)

    def _delete_raw(self, tab, first, last):
        with self._lock:
            values = self._read_file(tab)
            del values[first - 1:last]
            self._write_file(tab, values)

    def _create_tab(self, tab, header):
        with self._lock:
            self._write_file(tab, [header] if header else [])
            self._headers[tab] = list(header)

    def _replace_raw(self, tab, values):
        with self._lock:
            self._write_file(tab, values)

    def _set_header(self, tab, header):
        with self._lock:
            values = self._read_file(tab) or [[]]
            values[0] = header
            self._write_file(tab, values)
            self._headers[tab] = list(header)

    def sheet_url(self) -> str:
        return str(self.folder.resolve())

    def upload_pdf(self, name: str, data: bytes, folder_id: str) -> str:
        po = self.folder / "po_files"
        po.mkdir(exist_ok=True)
        safe = "".join(ch if ch.isalnum() or ch in "-_. " else "_" for ch in name)
        (po / safe).write_bytes(data)
        return str((po / safe).resolve())


# --------------------------------------------------------------------------
# Factory
# --------------------------------------------------------------------------

LOCAL_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


CONNECT_ERROR = {"reason": ""}


def make_backend():
    ok, reason = config.google_status()
    CONNECT_ERROR["reason"] = reason
    if ok:
        try:
            return GoogleBackend(config.sheet_id(), config.service_account_info())
        except Exception as e:  # bad key etc.: fall back, and say why on every page
            CONNECT_ERROR["reason"] = f"The service account key could not be used ({type(e).__name__}: {e})."
    # Local mode. Input tabs (SKU names, stores, varieties) are refreshed from
    # the committed seed files on every start, so a redeploy never leaves
    # stale test data behind. Output tabs (indents, drafts, access) are kept.
    seed = LOCAL_DATA_DIR / "seed"
    if seed.is_dir():
        import shutil
        from core.schema import (ACCESS, BATCHING_MASTER, BATCHING_PLAN, DISPATCH_LINES, OUTPUT_TABS,
                                 PO_ITEM_MAP, PO_PRICES, PREPROD_ACTUAL, PREPROD_FREEZE, RETURN_LINES, RETURN_GRADING, RETURN_USE,
                                 TAKE_FROM, TRANSFER_LINES, TRANSFER_RECEIPTS)
        keep = set(OUTPUT_TABS) | {ACCESS, PO_PRICES, PO_ITEM_MAP, BATCHING_MASTER, PREPROD_ACTUAL, PREPROD_FREEZE,
                                   BATCHING_PLAN, DISPATCH_LINES, RETURN_LINES, RETURN_GRADING, RETURN_USE,
                                   TAKE_FROM, TRANSFER_LINES, TRANSFER_RECEIPTS}
        LOCAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
        seed_names = {f.name for f in seed.glob("*.csv")}
        for f in seed.glob("*.csv"):
            target = LOCAL_DATA_DIR / f.name
            if f.stem not in keep or not target.exists():
                shutil.copy(f, target)
        for f in LOCAL_DATA_DIR.glob("*.csv"):  # input tabs no longer in the seed
            if f.name not in seed_names and f.stem not in keep:
                f.unlink()
    return LocalBackend(LOCAL_DATA_DIR)


import streamlit as st  # noqa: E402  (kept here so the pure helpers above import fast)


@st.cache_resource(show_spinner=False)
def _cached_backend():
    return make_backend()


def get_backend():
    """One back end per server process, shared by all sessions.

    Streamlit keeps cached objects across code updates. After a redeploy the
    cached object can be an instance of the *old* class (missing new
    methods), so it is rebuilt whenever its class is not the current one.
    """
    backend = _cached_backend()
    if type(backend) not in (GoogleBackend, LocalBackend):
        _cached_backend.clear()
        backend = _cached_backend()
    return backend
