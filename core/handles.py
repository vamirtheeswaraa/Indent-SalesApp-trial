"""17 Dec: process-level cache of Google Sheets handles (spreadsheet / worksheet objects).

Why: gspread's `open_by_key` reads the spreadsheet's tab list from Google, and `worksheet(name)` /
`get_worksheet_by_id(gid)` read it again. The dispatch sync, New Mapping and the production tabs did both
on every operation, so each ops sheet paid two "(sheet info)" reads per sync (about a third of all reads on
16 Dec). The main sheet already keeps its handles (`GoogleBackend._ws`); these modules now do the same.

Safety: a cached handle must never turn a clear failure into a silent wrong answer, so
- `run(key, resolve, fn)` uses the cached handle, and if `fn` raises with it, drops it, resolves again
  (which raises the real error if the tab was deleted or access was lost) and runs `fn` once more;
- a handle is kept at most `TTL` seconds (10 minutes), so a tab renamed and its old name given to another tab
  (the one case where a cached name could address the wrong tab) is picked up within that time.
A freshly resolved handle is never retried: its error is the real one and is passed on unchanged.
"Too many requests" (429) is not a stale handle: it is passed on at once (the callers already wait and retry
on it), the handle is kept, and nothing is sent again, so a busy minute never gets extra requests from here.
Only handles are cached, never data: every read still goes to Google.
"""
from __future__ import annotations

import threading
import time

TTL = 600
_LOCK = threading.Lock()
_CACHE: dict = {}          # key -> (handle, stored at)


def get(key, resolve):
    """(handle, fresh): the cached handle when younger than TTL, else `resolve()` (then stored)."""
    with _LOCK:
        hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[1] < TTL:
        return hit[0], False
    h = resolve()
    with _LOCK:
        _CACHE[key] = (h, time.monotonic())
    return h, True


def drop(key=None) -> None:
    """Forget one handle (or all)."""
    with _LOCK:
        if key is None:
            _CACHE.clear()
        else:
            _CACHE.pop(key, None)


def _quota(e: Exception) -> bool:
    return getattr(getattr(e, "response", None), "status_code", None) == 429


def run(key, resolve, fn):
    """fn(handle) with the cached handle; on an error with a cached one: drop, resolve again, retry once."""
    h, fresh = get(key, resolve)
    try:
        return fn(h)
    except Exception as e:  # noqa: BLE001
        if _quota(e):
            raise
        drop(key)
        if fresh:
            raise
        # 17 Dec: say why a kept handle failed (the Chennai / Hyderabad production tabs were opened afresh on
        # every write on 17 Dec, 16 tab-list reads in 10 minutes, and nothing showed why)
        print(f"[handles] kept handle failed, opening afresh: {key[0]} {key[2:] if len(key) > 2 else ''}: "
              f"{type(e).__name__}: {str(e)[:200]}", flush=True)
    h, _ = get(key, resolve)
    return fn(h)
