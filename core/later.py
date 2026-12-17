"""17 Dec: run a background job at most once a minute, folding the requests that come in between.

The same rule as the Indent_vs_PO rebuild (core/sheet_views.py, 17 Dec): a request marks the job as due; one
background worker runs it SETTLE seconds after the first request and never sooner than GAP seconds after its
previous run. Requests while it waits are folded in (their `keys` are added up, e.g. the cities to rewrite),
and every run reads the sheet as it is then, so the last change is always in. Never raises.
"""
from __future__ import annotations

import threading
import time

SETTLE = 10.0
GAP = 60.0


class Job:
    def __init__(self, name: str, fn, settle: float = SETTLE, gap: float = GAP):
        self.name, self.fn, self.settle, self.gap = name, fn, settle, gap
        self._lock = threading.Lock()
        self._st = {"pending": False, "since": 0.0, "running": False, "last": -1e9, "keys": set(), "all": False}

    def request(self, backend, keys=None) -> None:
        """Mark the job as due for these keys (None = everything) and start the worker if it is not running."""
        with self._lock:
            st = self._st
            if not st["pending"]:
                st["pending"], st["since"] = True, time.monotonic()
            if keys is None:
                st["all"] = True
            else:
                st["keys"].update(k for k in keys if k)
            if st["running"]:
                return
            st["running"] = True
        threading.Thread(target=self._worker, args=(backend,), name=self.name, daemon=True).start()

    def _worker(self, backend) -> None:
        while True:
            with self._lock:
                st = self._st
                if not st["pending"]:
                    st["running"] = False          # decided under the lock: a later request starts a new worker
                    return
                wait = max(st["since"] + self.settle, st["last"] + self.gap) - time.monotonic()
                if wait <= 0:
                    keys = None if st["all"] else set(st["keys"])
                    st["pending"], st["all"], st["keys"] = False, False, set()
                    st["last"] = time.monotonic()
            if wait > 0:
                time.sleep(min(wait, self.gap))
                continue
            try:
                self.fn(backend, keys)
            except Exception:  # noqa: BLE001 - a copy for the team; the next request tries again
                pass
