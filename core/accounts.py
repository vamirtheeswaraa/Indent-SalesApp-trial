"""17 Dec (user): a second Google service account for the sheets the app feeds for the ops teams.

Why: Google allows each service account 60 reads + 60 writes a minute. On 17 Dec the background feeds (ops
trackers, production masters) used about 4,100 of the app's ~8,800 reads in 29 hours, from the same 60 a minute
that people's pages and PO uploads wait on. A second account gives those feeds their own 60.

How it decides (fixed, never by retrying):
- secret `gcp_service_account_json_2` = the second account's JSON key (same form as `gcp_service_account_json`);
- secret `account_2_sheets` = the short names (core/sheet_registry.py) of the sheets that go through it,
  e.g. ["ops_del"]. Moving a sheet = edit this list and reboot; no code change.
- Only the feeds can move: ops_* (dispatch sync) and prod_* (production masters). Any other name in the list is
  ignored (the main database must stay on one account; New Mapping, Avo and the Traffic Log use their own code).
- A listed sheet ALWAYS uses account 2. A failed or refused request is retried on the same account (as today),
  never sent through account 1: that would hide a sheet not shared with account 2, could send a write twice,
  and would put the feeds back on the account people wait on.
- The one fallback: when the second key is missing or broken, listed sheets use account 1 and the server log
  says so once. The app keeps working exactly as before.

Traffic: requests through account 2 are counted under "<name>@2" (e.g. "ops_del@2 40r/3w") in the hourly line
and the Traffic_Log, so each account's share is visible.
"""
from __future__ import annotations

import json
import threading

ROUTABLE = ("ops_", "prod_")       # short-name prefixes that may move to account 2
_LOCK = threading.Lock()
_STATE: dict = {"client": None, "key": None, "warned": set()}


def _secret(name, default=None):
    from core import config
    return config.get(name, default)


def second_info() -> dict | None:
    """The second account's key from the secrets, or None (missing or not a valid key)."""
    raw = _secret("gcp_service_account_json_2")
    if not raw:
        return None
    try:
        info = raw if isinstance(raw, dict) else json.loads(str(raw))
    except (json.JSONDecodeError, TypeError):
        _warn("key", "gcp_service_account_json_2 is not valid JSON; the listed sheets use account 1")
        return None
    if not isinstance(info, dict) or "BEGIN PRIVATE KEY" not in str(info.get("private_key", "")) \
            or not info.get("client_email"):
        _warn("key", "gcp_service_account_json_2 is not a complete key; the listed sheets use account 1")
        return None
    return dict(info)


def second_email() -> str:
    info = second_info()
    return str(info.get("client_email", "")) if info else ""


def listed() -> set[str]:
    """Short names in `account_2_sheets` that may move (ops_* / prod_*)."""
    v = _secret("account_2_sheets", []) or []
    v = [v] if isinstance(v, str) else list(v)
    out = set()
    for x in v:
        name = str(x).strip()
        if not name:
            continue
        if name.startswith(ROUTABLE):
            out.add(name)
        else:
            _warn(f"skip:{name}", f"account_2_sheets: '{name}' cannot move (only ops_* and prod_*); it stays on account 1")
    return out


def _warn(key: str, text: str) -> None:
    with _LOCK:
        if key in _STATE["warned"]:
            return
        _STATE["warned"].add(key)
    print(f"[accounts] {text}", flush=True)


def _second_client():
    """The second account's gspread client, made once per key (None when there is no usable key)."""
    info = second_info()
    if not info:
        return None
    key = (info.get("client_email"), info.get("private_key_id"))
    with _LOCK:
        if _STATE["client"] is not None and _STATE["key"] == key:
            return _STATE["client"]
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        creds = Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/spreadsheets",
                          "https://www.googleapis.com/auth/drive"])
        client = gspread.authorize(creds)
        client.http_client._mt_account = 2          # read by the traffic counter in core/sheets.py
    except Exception as e:  # noqa: BLE001
        _warn("client", f"could not start account 2 ({type(e).__name__}); the listed sheets use account 1")
        return None
    with _LOCK:
        _STATE["client"], _STATE["key"] = client, key
    return client


def account_for(sheet_id: str) -> int:
    """1 or 2: which account this spreadsheet's requests go through right now."""
    try:
        from core import sheet_registry
        name = sheet_registry.label(str(sheet_id or ""))
    except Exception:  # noqa: BLE001
        return 1
    if name not in listed():
        return 1
    if _second_client() is None:
        _warn(f"fallback:{name}", f"{name} is listed for account 2 but account 2 has no usable key: using account 1")
        return 1
    return 2


def client_for(sheet_id: str, default_client):
    """The gspread client to use for this spreadsheet: account 2's when the sheet is listed and the key works,
    else `default_client` (account 1)."""
    if default_client is None:
        return None
    return _second_client() if account_for(sheet_id) == 2 else default_client


def summary() -> str:
    """One line for the hourly result: which sheets use account 2."""
    names = sorted(listed())
    if not names:
        return "account2=-"
    if _second_client() is None:
        return "account2=NO KEY (" + ",".join(names) + " on account 1)"
    return "account2=" + ",".join(names)


def reset() -> None:
    """Tests: forget the client and warnings."""
    with _LOCK:
        _STATE.update(client=None, key=None, warned=set())
