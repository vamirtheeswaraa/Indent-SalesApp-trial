"""16 Dec (user): the register of every Google Sheet the app touches.

Why: people add sheets to the code when they need one (a new city's ops sheet, a production master …) and nobody
wrote it down, so the team kept finding sheets by surprise. Three things now hang off this one list:

1. **On every push** `tests/test_sheet_registry.py` (GitHub "App checks") fails when the code names a sheet ID that
   is not in `SHEETS` below, or a sheet here is missing from `docs/sheets/sheet-inventory.md`. So a new sheet cannot
   go live without a line here and a row in that document.
2. **Traffic per sheet**: `core/sheets.py` counts every request the app sends to Google Sheets, per sheet, and the
   hourly result line shows it as `quota_sheets=main:120r/30w;ops_blr:8r/4w;…`. The short names come from here
   (`label`); a sheet missing from here shows as `unlisted:<first 6 of its ID>`.
3. **Once a day, at the 8 AM hourly run**, `daily_tab_check` looks at each sheet's tab list (one small read per
   sheet) and reports any tab the app needs that is gone (renamed or deleted) or a sheet it cannot open.

Adding a sheet: add a line to `SHEETS` (short name, default ID, what it is), list the tabs the app needs in it in
`NEEDS` (if any), and add a row to `docs/sheets/sheet-inventory.md`. Measurement and reporting only: nothing here
changes what the app reads or writes.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

# short name: (default spreadsheet ID in the code, what it is). The running app may point a name at another ID
# through a secret; `label` follows the secrets.
SHEETS: dict[str, tuple[str, str]] = {
    "main": ("1cxOtb4Q4CQsgkYzdnCgetsQsibKFlpmzsKeV6yUoTuA", "Main database (the app's own data)"),
    "mapping": ("1A2zerkNL46XIlJwaBH2kL5TcaT04b_nfk4TVKG54-nM", "New Mapping (another team's master, read only)"),
    "ops_blr": ("12Zc6-C19dHKxrrdI1XsHn0Hl8zt-mbhxyssb9m5eVTk", "BLR FF Ops - Tracker (dispatch tab)"),
    "ops_mum": ("11KalaFGUHUPX-gWH3Rrbz3_6Bawj7ulckcp9BRg81QM", "Mumbai dispatch sheet (tab Auto)"),
    "ops_chn": ("1VsNX9K8JtMGpixbbUIoQwdABUtyiTVQ3pnxeSLZk4j4", "03CHN FF Ops - Tracker (dispatch tab)"),
    "ops_del": ("1cI5VH3TbesdYvlqNDrmog8d6916J58V4SmOz0_vMERI", "05aDEL FF Ops - Tracker (dispatch tab)"),
    "ops_hyd": ("1zkGzZh5JDm-nlg0E7l7YSYg4wUSTMyQRVMpzuia4dY4", "04aHYD FF Ops - Tracker (dispatch tab)"),
    "ops_pun": ("1V1CzECUTN10QIvjZPd0nMf5skUD0SLIhS9kzv2CPk5A", "06aPUN FF Ops - Tracker (dispatch tab)"),
    "ops_cbe": ("1fSiBEFa-TsdovX4lMik4yM3WChwxe1jyfOu1HoNl2HA", "07aCBE FF Ops - Tracker (dispatch tab)"),
    "prod_blr": ("1NEkMpu_wjo3bohlBinT9-Y7i1zoEuEy_55jKq2U-Y9E", "01BLR_Production Actual Master"),
    "prod_mum": ("1v-NrHYAeGMsNDVeby-lPE5l251KsBuaRX7U7zrQcjak", "02MUM_Production Actual Master"),
    "prod_chn": ("1u5E_fKgQSJYpmyrl1pdHhDqLserwA2iL2WN7siibo_Q", "03CHN_Production Actual Master"),
    "prod_hyd": ("1zz1Bsr-Yje4i2MZT2NrlMr2SZIO9rfd7Y9vrN6K1v7M", "04HYD_Production Actual Master"),
    "prod_pun": ("1tdhUIKmLZzSoL8eeL1TTN5baeUKoiNOoWeMDCj3IMZs", "06PUN_Production Actual Master"),
    "prod_cbe": ("1VXtEqGYB1lMgcLWVgkhxwOzqYUN3HjtE2CLZopj9IIc", "07CBE_Production Actual Master"),
    "prod_del": ("1KdQywsE5KyLq6bD4hdw9R1Jyv5gAeCB3xUB1sdCFdUw", "05DEL_Production Actual Master"),
    "avo": ("1UrUFxv4qrQfmTs3U7l9NQeWhFlVdG-PV1sBQde0PVwk", "Avo Monitoring Master"),
    "traffic": ("19vcCfjjKEFCRKfPsS8rDWHZVJabVjkLz2Tl3EpTxRC8", "MT Indent - Traffic Log (Google traffic every 10 min)"),
}

# Tabs the app needs to find by name, per sheet (the team keeps them; the app cannot work without them).
# Tabs the app makes itself (Indent_vs_PO, Avo_* …) are left out: it creates them again when they are missing.
# The ops and production tabs are added from the live settings in `_needs`.
NEEDS: dict[str, list[str]] = {
    "main": ["All Cux City", "Customer List", "New", "Access", "Indent_Lines", "PO_Freeze"],
    "mapping": ["Combination 1", "Parent"],
}

_CITY = {"bangalore": "blr", "mumbai": "mum", "chennai": "chn", "delhi": "del", "hyderabad": "hyd", "pune": "pun",
         "coimbatore": "cbe"}
_CACHE: dict = {"at": 0.0, "map": {}}


def _city_code(text: str) -> str:
    t = str(text or "").casefold()
    return next((v for k, v in _CITY.items() if k in t), "".join(ch for ch in t if ch.isalnum())[:6] or "x")


def _configured() -> dict[str, str]:
    """{spreadsheet ID: short name} from the running app's settings (secrets may move a name to another ID)."""
    from core import config
    out: dict[str, str] = {}
    try:
        sid = config.sheet_id()
        if sid:
            out[sid] = "main"
            if sid != config.LIVE_SHEET_ID:                 # the trial app also reads the live sheet
                out[config.LIVE_SHEET_ID] = "live_main"
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import mapping_sheet
        out[mapping_sheet.sheet_id()] = "mapping"
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import dispatch_sync
        for t in dispatch_sync.targets():
            out[str(t.get("id") or "")] = "ops_" + _city_code(" ".join(t.get("cities") or []))
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import auto_sheet
        out[auto_sheet.sheet_id()] = "prod_blr"
        for city, t in auto_sheet.new_targets().items():
            out[str(t.get("id") or "")] = "prod_" + _city_code(city)
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import traffic_log
        out[traffic_log.sheet_id()] = "traffic"
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import avo
        out[avo.sheet_id()] = "avo"
    except Exception:  # noqa: BLE001
        pass
    out.pop("", None)
    return out


def labels() -> dict[str, str]:
    """{spreadsheet ID: short name} of the REGISTERED sheets, plus the sheet this app runs on as "main" (the trial
    copy's own sheet). A sheet a secret adds or moves without a line in SHEETS is NOT given a name: it shows as
    `unlisted:<first 6>` in the traffic counts and is named in the 8 AM line (`unregistered`). Kept 10 minutes."""
    if time.time() - _CACHE["at"] > 600 or not _CACHE["map"]:
        m = {sid: name for name, (sid, _) in SHEETS.items()}
        try:
            from core import config
            if config.sheet_id() and config.sheet_id() not in m:
                m[config.sheet_id()] = "main"
                m[config.LIVE_SHEET_ID] = "live_main"
        except Exception:  # noqa: BLE001
            pass
        _CACHE.update(at=time.time(), map=m)
    return _CACHE["map"]


SEEN_UNLISTED: set[str] = set()     # IDs the app sent requests to that are not in the register (since start)


def label(sheet_id: str) -> str:
    """The short name of a spreadsheet for the traffic counters; `unlisted:<first 6>` when it is not registered."""
    try:
        name = labels().get(sheet_id)
        if name:
            return name
        SEEN_UNLISTED.add(sheet_id)
    except Exception:  # noqa: BLE001 - counting must never break a request
        pass
    return f"unlisted:{sheet_id[:6]}"


def unregistered() -> list[str]:
    """Sheets in use that are not in SHEETS: set by a secret only (no code change, so the push check cannot see
    them), or met in a request. ['ops_pun 1AbCdE (setting)', '1XyZab (used)']."""
    known = {sid for sid, _ in SHEETS.values()}
    out, said = [], set()
    try:
        for sid, name in _configured().items():
            if sid not in known and name not in {"main", "live_main"}:
                out.append(f"{name} {sid[:6]} (setting)")
                said.add(sid)
    except Exception:  # noqa: BLE001
        pass
    out += [f"{sid[:6]} (used)" for sid in sorted(SEEN_UNLISTED - said - known)]
    return out


# ------------------------------------------------------------------ the 8 AM missing-tab check

def _needs() -> dict[str, dict]:
    """{short name: {'id': spreadsheet, 'tabs': [names], 'gids': {name: gid}}} for the running settings.
    A tab with a gid counts as present when either the gid or the name is there (the app finds it by gid first)."""
    from core import config
    out = {name: {"id": sid, "tabs": list(NEEDS.get(name, [])), "gids": {}} for name, (sid, _) in SHEETS.items()}
    for sid, name in _configured().items():
        if name in out:
            out[name]["id"] = sid
    try:
        from core import dispatch_sync
        for t in dispatch_sync.targets():
            name = "ops_" + _city_code(" ".join(t.get("cities") or []))
            e = out.setdefault(name, {"id": str(t.get("id") or ""), "tabs": [], "gids": {}})
            tab = str(t.get("tab") or "")
            if tab:
                e["tabs"].append(tab)
                if int(t.get("gid") or 0):
                    e["gids"][tab] = int(t.get("gid"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from core import auto_sheet
        for city, t in auto_sheet.new_targets().items():
            name = "prod_" + _city_code(city)
            e = out.setdefault(name, {"id": str(t.get("id") or ""), "tabs": [], "gids": {}})
            if t.get("tab"):
                e["tabs"].append(str(t["tab"]))
    except Exception:  # noqa: BLE001
        pass
    if config.sheet_id():                             # the sheet this app runs on (the trial: its own copy)
        out["main"]["id"] = config.sheet_id()
    return out


def missing_tabs(meta: dict, tabs: list[str], gids: dict[str, int]) -> list[str]:
    """The needed tabs that a spreadsheet's metadata does not have (by name, or by gid when one is known)."""
    have_names, have_ids = set(), set()
    for s in (meta or {}).get("sheets", []):
        p = s.get("properties", {})
        have_names.add(str(p.get("title", "")))
        have_ids.add(p.get("sheetId"))
    return [t for t in tabs if t not in have_names and gids.get(t) not in have_ids]


def check_tabs(fetch) -> str:
    """One line: every registered sheet opened once (`fetch(id)` = its metadata), needed tabs looked for.
    'tabs: all present (12 sheets)' or 'tabs: MISSING prod_hyd:"Auto"; cannot open ops_mum (403)'."""
    missing, closed, n = [], [], 0
    for name, e in _needs().items():
        if not e.get("id"):
            continue
        n += 1
        try:
            meta = fetch(e["id"])
        except Exception as ex:  # noqa: BLE001
            code = getattr(getattr(ex, "response", None), "status_code", None)
            closed.append(f"{name} ({code or type(ex).__name__})")
            continue
        for t in missing_tabs(meta, e["tabs"], e["gids"]):
            missing.append(f'{name}:"{t}"')
    if not missing and not closed:
        return f"tabs: all present ({n} sheets)"
    parts = []
    if missing:
        parts.append("MISSING " + "; ".join(missing))
    if closed:
        parts.append("cannot open " + "; ".join(closed))
    return "tabs: " + " | ".join(parts)


_DONE: dict = {"day": None}
CHECK_HOUR = 8       # IST: the first hourly run of the day


def daily_tab_check(now: datetime | None = None) -> str:
    """For the hourly result line: the missing-tab check, once a day at the 8 AM run (7:50-8:59 IST),
    '' at every other run. About one small read per sheet. Never raises."""
    now = now or datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if not (now.hour == CHECK_HOUR or (now.hour == CHECK_HOUR - 1 and now.minute >= 50)):
        return ""
    if _DONE["day"] == now.date():
        return ""
    _DONE["day"] = now.date()
    try:
        from core.sheets import get_backend
        be = get_backend()
        client = getattr(be, "client", None)
        if client is None:
            return "tabs: skipped (no Google connection)"
        fields = {"fields": "sheets.properties(title,sheetId)"}     # tab names only: a small answer
        from core import accounts       # 17 Dec: each sheet checked through the account that uses it
        line = check_tabs(lambda sid: accounts.client_for(sid, client).http_client.fetch_sheet_metadata(
            sid, params=fields))
        extra = unregistered()
        return line + (" | NOT IN REGISTER: " + "; ".join(extra) if extra else "")
    except Exception as e:  # noqa: BLE001
        return f"tabs: check failed ({type(e).__name__})"
