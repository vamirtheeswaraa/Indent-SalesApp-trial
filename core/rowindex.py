"""26 Dec: find rows by key without scanning the whole table every time.

`rows(df, cols, norm, key)` = df[(norm(col1) == key[0]) & (norm(col2) == key[1]) ...], in the same order. The first
question about a table builds {key: row positions} once; every later one is a dictionary look-up. The index belongs to
that very DataFrame object (weak reference): a table read again is a new object with a new index, so nothing can be stale.
Do not change key columns of a table in place after asking (nobody does: the readers hand out fresh tables)."""
from __future__ import annotations

import threading
import weakref

import pandas as pd

_LOCK = threading.RLock()
_TABLES: dict[int, tuple] = {}         # id(df) -> (weak ref, length, {(cols, norm): {key: positions}}, {.. : sub-table})


def _entry(df: pd.DataFrame) -> tuple:
    i = id(df)
    with _LOCK:
        e = _TABLES.get(i)
        if e is None or e[0]() is not df or e[1] != len(df):
            def gone(ref, i=i):
                cur = _TABLES.get(i)
                if cur is not None and cur[0] is ref:
                    _TABLES.pop(i, None)
            e = (weakref.ref(df, gone), len(df), {}, {})
            _TABLES[i] = e
        return e


def _values(df: pd.DataFrame, col: str) -> list:
    """A column as a plain list, kept with the table."""
    kept, name = _entry(df)[3], ("list", col)
    got = kept.get(name)
    if got is None:
        got = kept[name] = df[col].tolist()
    return got


def records(df: pd.DataFrame, cols: tuple[str, ...], norm, key: tuple, want: tuple[str, ...]) -> list[dict]:
    """The matching rows as plain dicts, only the `want` columns the table has. Much cheaper than `rows` when it is
    asked for many keys (every indent of the sheet)."""
    at = positions(df, cols, norm, key)
    if not at:
        return []
    have = [(c, _values(df, c)) for c in want if c in df.columns]
    return [{c: v[n] for c, v in have} for n in at]


def positions(df: pd.DataFrame, cols: tuple[str, ...], norm, key: tuple) -> list[int]:
    e = _entry(df)
    name = (cols, norm)
    idx = e[2].get(name)
    if idx is None:
        idx = {}
        for n, k in enumerate(zip(*([norm(v) for v in df[c].tolist()] for c in cols))):
            idx.setdefault(k, []).append(n)
        e[2][name] = idx
    return idx.get(key, [])


def rows(df: pd.DataFrame, cols: tuple[str, ...], norm, key: tuple, keep: bool = False) -> pd.DataFrame:
    """The matching rows. keep=True: the sub-table is kept with the table (and can be asked in turn); read it only."""
    if not keep:
        return df.iloc[positions(df, cols, norm, key)]
    subs, name = _entry(df)[3], (cols, norm, key)
    got = subs.get(name)
    if got is None:
        got = subs[name] = df.iloc[positions(df, cols, norm, key)]
    return got
