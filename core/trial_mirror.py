"""15 Dec (user): the trial app keeps a copy of the live data.

Once a day, about 11 AM (30 Dec; it was every hour), GitHub Actions opens the trial app with ?mirror=run (.github/workflows/trial-mirror.yml) and every tab
of the LIVE Google Sheet is copied into the trial's own sheet (values only, in four Google requests). It runs only
on the trial copy (secret trial_copy = true, its own sheet_id); it reads the live sheet and never writes to it.

The Avo Monitoring tabs (Avo_..., kept in their own live sheet) are copied into the trial sheet too; the trial's
Avo pages use its own sheet (avo.sheet_id). Not copied: the trial's own sign-ins and device alerts (SKIP).
Anything typed into the trial is replaced by the live data at the next copy."""
from __future__ import annotations

import time

from core import config

SKIP = {"Access", "Push_Subs", "Push_Keys"}


def _client():
    import gspread
    from google.oauth2.service_account import Credentials
    creds = Credentials.from_service_account_info(config.service_account_info(),
                                                  scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return gspread.authorize(creds)


def plan(names: list[str], have: dict[str, tuple[int, int]], data: dict[str, list[list]]):
    """What to do in the trial sheet: (tabs to add {name: (rows, cols)}, grids to enlarge {name: (rows, cols)},
    tabs to fill {name: values}). `have` = the trial's tabs and their grid size."""
    add, grow, fill = {}, {}, {}
    for n in names:
        if n in SKIP:
            continue
        v = data.get(n) or []
        rows, cols = max(len(v), 1), max((len(r) for r in v), default=1)
        if n not in have:
            add[n] = (rows + 20, max(cols, 1) + 2)
        elif have[n][0] < rows or have[n][1] < cols:
            grow[n] = (max(have[n][0], rows), max(have[n][1], cols))
        fill[n] = v
    return add, grow, fill


def _copy(gc, src_id: str, dst, only_prefix: str = "") -> tuple[int, int]:
    """Copy one live spreadsheet's tabs into the trial sheet `dst` (four Google requests). Returns (tabs, cells)."""
    src = gc.open_by_key(src_id)
    names = [w.title for w in src.worksheets() if w.title not in SKIP and w.title.startswith(only_prefix)]
    if not names:
        return 0, 0
    got = src.values_batch_get([f"'{n}'" for n in names]).get("valueRanges", [])
    data = {n: vr.get("values", []) for n, vr in zip(names, got)}
    tabs = {w.title: w for w in dst.worksheets()}
    add, grow, fill = plan(names, {t: (w.row_count, w.col_count) for t, w in tabs.items()}, data)
    for n, (r, c) in add.items():
        tabs[n] = dst.add_worksheet(title=n, rows=r, cols=c)
    if grow:
        dst.batch_update({"requests": [{"updateSheetProperties": {
            "properties": {"sheetId": tabs[n].id, "gridProperties": {"rowCount": r, "columnCount": c}},
            "fields": "gridProperties(rowCount,columnCount)"}} for n, (r, c) in grow.items()]})
    dst.values_batch_clear(body={"ranges": [f"'{n}'" for n in fill]})
    rows = [{"range": f"'{n}'!A1", "values": v} for n, v in fill.items() if v]
    if rows:
        dst.values_batch_update({"valueInputOption": "RAW", "data": rows})
    return len(fill), sum(len(r) for v in fill.values() for r in v)


def run() -> str:
    """Copy live -> trial. Never raises; returns one line for the workflow log."""
    if not config.trial_copy():
        return "skipped: not the trial copy"
    if config.sheet_id() == config.LIVE_SHEET_ID:
        return "skipped: the trial points at the live sheet"
    t0, out = time.time(), []
    try:
        gc = _client()
        dst = gc.open_by_key(config.sheet_id())
        tabs, cells = _copy(gc, config.LIVE_SHEET_ID, dst)
        out.append(f"ok: {tabs} tabs, {cells:,} cells")
    except Exception as e:  # noqa: BLE001 - reported back to the workflow log
        return f"error {type(e).__name__}: {e}"
    try:
        from core import avo
        tabs, cells = _copy(gc, str(config.get("live_avo_sheet_id", "") or avo.DEFAULT_SHEET), dst, avo.PREFIX)
        out.append(f"Avo {tabs} tabs, {cells:,} cells")
    except Exception as e:  # noqa: BLE001 - the main copy is done; say what went wrong with Avo
        out.append(f"Avo not copied ({type(e).__name__}: {e})")
    try:
        import streamlit as st
        st.cache_data.clear()
    except Exception:  # noqa: BLE001
        pass
    out.append(fill_who())        # 24 Dec: the copy has no who / when columns yet; fill last week's again
    return " · ".join(out) + f" · {time.time() - t0:.0f}s"


def fill_who(days: int = 7) -> str:
    """24 Dec (user): write who created / edited / uploaded the PO / edited the PO onto Indent_Lines for the
    indents of the last `days` delivery days (from the sheet's own history). Never raises."""
    from datetime import timedelta
    try:
        from core import who
        from core.sheets import get_backend
        since = (config.now_ist().date() - timedelta(days=days)).isoformat()
        r = who.backfill(get_backend(), since=since)
        return f"who: {r.get('indents', 0)} indents, {r.get('rows', 0)} rows from {since}"
    except Exception as e:  # noqa: BLE001
        return f"who not filled ({type(e).__name__}: {e})"
