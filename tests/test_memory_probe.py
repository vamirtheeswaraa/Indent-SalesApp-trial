"""22 Dec: Memory_Detail, what holds the app's memory (core/memory_probe.py). Measurement only."""
import io
from datetime import datetime

import pandas as pd

from core import memory_probe as mp
from core import traffic_log as tl

END = datetime(2026, 12, 22, 16, 0)


def test_size_of_counts_tables_texts_and_files_once():
    df = pd.DataFrame({"a": range(10000)})
    one = mp.size_of([df])
    assert one >= 80000 and mp.size_of([df, df]) < one + 200          # the same table is not counted twice
    assert mp.size_of({"f": io.BytesIO(b"x" * 50000)}) >= 50000
    loop = []
    loop.append(loop)
    assert mp.size_of(loop) > 0                                         # a list holding itself ends


def test_an_object_that_answers_to_any_name_is_not_taken_for_a_table():
    class Any:                                  # seen in the app's own session state
        def __getattr__(self, name):
            return None
    assert mp.size_of([Any(), pd.Series(range(1000))]) >= 8000


def test_size_of_stops_at_its_budget():
    class Counted(dict):
        pass
    big = [Counted() for _ in range(1000)]
    assert mp.size_of(big, budget=10) < mp.size_of(big)


def test_a_figure_that_cannot_be_read_is_blank_and_named(monkeypatch):
    def boom():
        raise AttributeError("changed in a new Streamlit")
    for name in ("sessions", "uploads", "data_caches", "resource_entries", "malloc"):
        monkeypatch.setattr(mp, name, boom)
    r = dict(zip(mp.HEAD, mp.row(END, "live", "2026-12-22 10:00")))
    assert len(r) == len(mp.HEAD) and r["Sessions kept"] == "" and r["cache_data (MB)"] == ""
    assert "sessions (AttributeError)" in r["Not measured"] and r["Threads"] >= 1


def test_measuring_masters_never_loads_them(monkeypatch):
    from core import masters
    monkeypatch.setattr(masters, "_build", lambda: 1 / 0)
    monkeypatch.setitem(masters._STORE, "data", None)
    assert mp.masters_bytes() == 0
    monkeypatch.setitem(masters._STORE, "data", ({"New": pd.DataFrame({"a": range(10000)})}, "s", None, None))
    assert mp.masters_bytes() >= 80000


def test_biggest_caches_text():
    assert mp.biggest({"a": [2 * mp.MB, 3], "b": [5 * mp.MB, 1]}) == "b 5.0 · 1; a 2.0 · 3"
    assert mp.biggest({}) == "-"


def test_a_failed_memory_row_never_stops_the_log(monkeypatch):
    class WS:
        def __init__(self, name):
            self.name = name

        def append_row(self, r, **k):
            if self.name == mp.TAB:
                raise RuntimeError("429")

        def row_values(self, i):
            return []

        def col_values(self, i):
            return []

    class Client:
        def open_by_key(self, sid):
            class SS:
                def worksheet(self, name):
                    return WS(name)
            return SS()
    monkeypatch.setattr(tl, "app_name", lambda: "live")
    assert tl._Writer(Client(), "X").flush().endswith("memory not written (RuntimeError)")
