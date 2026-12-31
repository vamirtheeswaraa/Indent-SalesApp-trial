"""26 Dec: the app was throttled for processor use. Same numbers, found by key instead of scanning whole tables."""
import datetime as dt

import pandas as pd

from core import dispatch_sync, indents, masters, rowindex, sheet_views


def _k(v):
    return str(v).casefold()


def test_rows_by_key_equal_a_scan_and_follow_the_table():
    df = pd.DataFrame({"a": ["X", "y", "x", "Z"], "b": ["1", "1", "1", "2"], "n": [1, 2, 3, 4]})
    want = df[(df["a"].map(_k) == "x") & (df["b"].map(_k) == "1")]
    pd.testing.assert_frame_equal(rowindex.rows(df, ("a", "b"), _k, ("x", "1")), want)
    assert rowindex.rows(df, ("a",), _k, ("none",)).empty
    assert rowindex.records(df, ("a",), _k, ("x",), ("n", "missing")) == [{"n": 1}, {"n": 3}]
    df = pd.concat([df, pd.DataFrame({"a": ["x"], "b": ["1"], "n": [5]})], ignore_index=True)   # read again = new table
    assert [r["n"] for r in rowindex.records(df, ("a",), _k, ("x",), ("n",))] == [1, 3, 5]


def test_a_dropped_table_leaves_no_index_behind():
    import gc
    df = pd.DataFrame({"a": ["x"]})
    rowindex.rows(df, ("a",), _k, ("x",))
    i = id(df)
    assert i in rowindex._TABLES
    del df
    gc.collect()
    assert i not in rowindex._TABLES


def test_new_tab_row_city_first_then_blank_city_and_each_answer_is_its_own_copy():
    e = pd.DataFrame()
    base = pd.DataFrame([{"City": "", "Customer": "Zepto", "Customer SKU Name": "2PC - Kiwi", "Spec-Size": "33mm"},
                         {"City": "PTP Mumbai", "Customer": "Zepto", "Customer SKU Name": "2pc -  kiwi", "Spec-Size": "36mm"}])
    m = masters.Masters(e, e, e, e, prod_base=base)
    assert m.prod_info("ptp mumbai", "ZEPTO", "2PC - Kiwi")["Spec-Size"] == "36mm"
    got = m.prod_info("PTP Delhi", "Zepto", "2PC - Kiwi")
    assert got["Spec-Size"] == "33mm"
    got["Spec-Size"] = "changed"
    assert m.prod_info("PTP Delhi", "Zepto", "2PC - Kiwi")["Spec-Size"] == "33mm"


def test_ops_rows_are_worked_out_again_only_when_something_changed(monkeypatch):
    calls = []
    monkeypatch.setattr(dispatch_sync, "_KEPT", {})
    monkeypatch.setattr(dispatch_sync, "build", lambda *a: calls.append(1) or [{"key": ("k",), "values": ["v"], "status": ""}])
    po = {"df": pd.DataFrame({"indent_id": ["IN-1"], "po_qty_json": ["{}"]})}
    monkeypatch.setattr(indents, "read_po_freeze", lambda: po["df"])
    monkeypatch.setattr(indents, "po_item_links", lambda: {})
    monkeypatch.setattr(masters, "stamp", lambda: (0, 1.0))
    day = dt.date(2026, 12, 26).isoformat()
    ln = pd.DataFrame({"indent_id": ["IN-1", "IN-2"], "version": [1, 1], "status": ["Submitted"] * 2,
                       "city": ["PTP Delhi", "PTP Pune"], "delivery_date": [day] * 2, "qty": [5.0, 6.0]})
    first = dispatch_sync.build_kept(ln, None, [day], {"ptp delhi"})
    first[0]["values"][0] = "touched"                                       # the caller may change its copy
    assert dispatch_sync.build_kept(ln, None, [day], {"ptp delhi"})[0]["values"] == ["v"] and len(calls) == 1
    other = ln.assign(qty=[5.0, 9.0])                                        # another city's save
    dispatch_sync.build_kept(other, None, [day], {"ptp delhi"})
    assert len(calls) == 1
    dispatch_sync.build_kept(ln.assign(qty=[7.0, 6.0]), None, [day], {"ptp delhi"})      # this city's save
    po["df"] = pd.DataFrame({"indent_id": ["IN-1"], "po_qty_json": ['{"x": 1}']})        # its PO
    dispatch_sync.build_kept(ln.assign(qty=[7.0, 6.0]), None, [day], {"ptp delhi"})
    monkeypatch.setattr(masters, "stamp", lambda: (0, 2.0))                                # the masters read again
    dispatch_sync.build_kept(ln.assign(qty=[7.0, 6.0]), None, [day], {"ptp delhi"})
    assert len(calls) == 4


def test_after_a_start_the_sheet_copies_wait_on_google(monkeypatch):
    made, ran = [], []

    class GoogleBackend:
        pass

    class Timer:
        def __init__(self, wait, fn):
            made.append((wait, fn))

        def start(self):
            pass
    monkeypatch.setattr(indents, "get_backend", lambda: GoogleBackend())
    monkeypatch.setattr(sheet_views, "_start_job", lambda: ran.append(1))
    monkeypatch.setattr(sheet_views.threading, "Timer", Timer)
    sheet_views.after_start()
    assert not ran and made[0][0] == sheet_views.START_WAIT
    made[0][1]()
    assert ran
