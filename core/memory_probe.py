"""22 Dec (user: memory climbs ~50 MB a day without a restart): what holds the app's memory, every 10 minutes.

Measurement only: nothing is freed or changed, and no Google request is made to measure. The Traffic_Log writer
(core/traffic_log.py) appends one row to the tab `Memory_Detail` of the same "MT Indent - Traffic Log" sheet in
the same 10-minute run. Counts and sizes only: never a name, an e-mail or any content.

Streamlit's own statistics give a COUNT, not bytes, for session state and st.cache_resource unless an expensive
option is on, so session data is sized here (`size_of`: tables, texts, files; at most BUDGET objects a session,
so users are not slowed down) and cache_resource is shown as a count.

Every part is in its own try: a figure that cannot be read is left blank, named in "Not measured", and the row
is still written.
"""
from __future__ import annotations

import ctypes
import io
import sys
import threading

import pandas as pd

TAB = "Memory_Detail"
HEAD = ["Window end (IST)", "App", "App started", "Memory (MB)", "Peak memory (MB)",
        "Sessions kept", "Sessions connected", "Session data, all (MB)", "Biggest session (MB)",
        "Uploaded files (MB)", "cache_data (MB)", "cache_data entries", "Biggest caches (MB · entries)",
        "cache_resource entries", "Masters in memory (MB)", "Python objects (thousand)", "Threads",
        "malloc in use (MB)", "malloc free but held (MB)", "Not measured"]

MB = 1024 * 1024
BUDGET = 5000          # objects looked at per session


def _mb(n) -> float:
    return round(float(n) / MB, 1)


def _runtime():
    from streamlit.runtime import Runtime
    if not Runtime.exists():
        raise RuntimeError("no Streamlit server")
    return Runtime.instance()


def size_of(obj, budget: int = BUDGET) -> int:
    """Bytes held by a value: tables, texts, bytes and files in full; lists and dicts are walked, each object
    once, at most `budget` of them. Other objects count for their own shell only (a lower bound, not a guess)."""
    total, seen, todo = 0, set(), [obj]
    while todo and len(seen) < budget:
        o = todo.pop()
        if id(o) in seen:
            continue
        seen.add(id(o))
        if isinstance(o, pd.DataFrame):
            total += int(o.memory_usage(deep=True).sum())
        elif isinstance(o, pd.Series):
            total += int(o.memory_usage(deep=True))
        elif isinstance(o, io.BytesIO):                                 # an uploaded file is one too
            total += o.getbuffer().nbytes
        else:
            total += sys.getsizeof(o, 0)
            if isinstance(o, dict):
                todo.extend(list(o.values()))
            elif isinstance(o, (list, tuple, set, frozenset)):
                todo.extend(list(o))
    return total


def _state_values(state) -> list:
    """The values one session holds, read without changing them (SafeSessionState -> SessionState)."""
    inner = getattr(state, "_state", state)
    out = []
    for part in ("_old_state", "_new_session_state"):
        out.extend(list(getattr(inner, part).values()))
    return out


def sessions() -> dict:
    mgr = _runtime()._session_mgr
    infos = list(mgr.list_sessions())
    sizes = [size_of(_state_values(i.session.session_state)) for i in infos]
    return {"kept": len(infos), "connected": mgr.num_active_sessions(),
            "all": sum(sizes), "biggest": max(sizes, default=0)}


def _stats(got: dict) -> list:
    return [s for fam in got.values() for s in fam if hasattr(s, "byte_length")]


def uploads() -> int:
    return sum(s.byte_length for s in _stats(_runtime()._uploaded_file_mgr.get_stats()))


def _function_caches(group) -> list:
    with group._caches_lock:
        return [c for caches in group._function_caches.values() for c in caches.values()]


def data_caches() -> dict:
    """{function name: [bytes, entries]} of st.cache_data (what it really stores: one pickled copy an entry)."""
    from streamlit.runtime.caching import cache_data_api as api
    per: dict[str, list] = {}
    for cache in _function_caches(api._data_caches):
        for s in _stats(cache.get_stats()):
            v = per.setdefault(str(s.cache_name).rsplit(".", 1)[-1] or "?", [0, 0])
            v[0] += int(s.byte_length)
            v[1] += 1
    return per


def resource_entries() -> int:
    from streamlit.runtime.caching import cache_resource_api as api
    return sum(len(c._mem_cache) for c in _function_caches(api._resource_caches))


def biggest(per: dict, n: int = 5) -> str:
    top = sorted(per.items(), key=lambda kv: (-kv[1][0], kv[0]))[:n]
    return "; ".join(f"{k} {_mb(b)} · {e}" for k, (b, e) in top) or "-"


def masters_bytes() -> int:
    """The master data kept for a fast sign-in (core/masters.py). Read as it is: never loads it."""
    from core import masters
    data = masters._STORE.get("data")
    return size_of(data) if data else 0


class _Mallinfo2(ctypes.Structure):
    _fields_ = [(n, ctypes.c_size_t) for n in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks",
                                               "fsmblks", "uordblks", "fordblks", "keepcost")]


def malloc() -> dict:
    """The system allocator's own count (glibc 2.33+). "Free" = finished with, but still held by the process: if
    this is what climbs, it is fragmentation and not our data. Python's small objects are not in it."""
    fn = ctypes.CDLL("libc.so.6").mallinfo2
    fn.restype = _Mallinfo2
    m = fn()
    return {"in_use": m.uordblks + m.hblkhd, "free": m.fordblks}


def row(end, app: str, started: str) -> list:
    from core.traffic_log import memory_mb
    missed = []

    def safe(name, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - one figure less, never a row less
            missed.append(f"{name} ({type(e).__name__})")
            return None

    now, peak = memory_mb()
    se, up = safe("sessions", sessions), safe("uploads", uploads)
    ca, re = safe("cache_data", data_caches), safe("cache_resource", resource_entries)
    ma, mc = safe("masters", masters_bytes), safe("malloc", malloc)

    def mb(v):
        return "" if v is None else _mb(v)

    return [end.strftime("%Y-%m-%d %H:%M"), app, started, now, peak,
            *([se["kept"], se["connected"], _mb(se["all"]), _mb(se["biggest"])] if se else [""] * 4),
            mb(up),
            *([_mb(sum(b for b, _ in ca.values())), sum(e for _, e in ca.values()), biggest(ca)]
              if ca is not None else [""] * 3),
            "" if re is None else re, mb(ma), round(sys.getallocatedblocks() / 1000), threading.active_count(),
            *([_mb(mc["in_use"]), _mb(mc["free"])] if mc else [""] * 2),
            "; ".join(missed) or "-"]
