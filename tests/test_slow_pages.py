"""17 Dec: the two slow pages in Page_Timing (Production sheet, Access) and the memory columns of Traffic_Log."""
from __future__ import annotations

import pandas as pd

from core import bulk_tabs
from core import traffic_log as tl


def _old_duplicate_names(sku_df):
    """duplicate_names as it was before 17 Dec (a full scan of the list per group), to compare with."""
    from core.bulk_tabs import key
    from core.po_reader import our_key
    groups: dict = {}
    for r in sku_df.to_dict("records"):
        name = str(r.get("Customer SKU Name") or "").strip()
        if not name:
            continue
        words, _ = our_key(name)
        if not words:
            continue
        groups.setdefault((key(r.get("City")), key(r.get("Customer")), frozenset(words)), []).append(name)
    out = []
    for (city, cust, _), names in groups.items():
        distinct = list(dict.fromkeys(names))
        if len(names) > 1:
            first = next(r for r in sku_df.to_dict("records") if key(r.get("City")) == city
                         and key(r.get("Customer")) == cust)
            out.append({"City": first.get("City"), "Customer": first.get("Customer"),
                        "Names": " | ".join(f"{n} ×{names.count(n)}" if names.count(n) > 1 else n for n in distinct),
                        "Kind": "same name on several rows" if len(distinct) == 1 else
                        f"{len(distinct)} names, same words (check the packs)"})
    return sorted(out, key=lambda r: (str(r["City"]), str(r["Customer"]), r["Names"]))


def test_duplicate_names_gives_the_same_answer_as_before():
    df = pd.DataFrame([
        {"City": "PTP Bangalore", "Customer": "Zepto", "Customer SKU Name": "1Pack - Kiwi Sungold"},
        {"City": "ptp bangalore ", "Customer": "zepto", "Customer SKU Name": "2PC - Sungold Kiwi"},
        {"City": "PTP Bangalore", "Customer": "Zepto", "Customer SKU Name": "2PC - Kiwi Sungold"},
        {"City": "PTP Bangalore", "Customer": "Zepto", "Customer SKU Name": "1PC - Avocado"},
        {"City": "PTP Bangalore", "Customer": "Zepto", "Customer SKU Name": "1PC - Avocado"},
        {"City": "PTP Bangalore", "Customer": "Zepto", "Customer SKU Name": "1PC - Snacky Avocado"},
        {"City": "PTP Mumbai", "Customer": "Swiggy", "Customer SKU Name": ""},
        {"City": "PTP Mumbai", "Customer": "Swiggy", "Customer SKU Name": "1Kg - Apple Pink Lady"},
        {"City": "PTP Mumbai", "Customer": "Swiggy", "Customer SKU Name": "1Kg - Pink Lady Apple"},
        {"City": "PTP Mumbai", "Customer": "Zomato", "Customer SKU Name": "1Kg - Pink Lady Apple"},
    ])
    new = bulk_tabs.duplicate_names(df)
    assert new == _old_duplicate_names(df)
    assert len(new) == 3


def test_memory_reads_now_and_peak_in_mb(tmp_path):
    f = tmp_path / "status"
    f.write_text("Name:\tpython\nVmHWM:\t 1048576 kB\nVmRSS:\t  524288 kB\nThreads:\t9\n")
    assert tl.memory_mb(str(f)) == (512, 1024)
    assert tl.memory_mb(str(tmp_path / "missing")) == ("", "")


def test_traffic_row_ends_with_memory():
    r = dict(zip(tl.HEAD, tl.row(tl._new(), tl._now(), "live", 3)))
    assert tl.HEAD[-2:] == ["Memory (MB)", "Peak memory (MB)"] and r["Active users"] == 3
    assert r["Memory (MB)"] == "" or r["Peak memory (MB)"] >= r["Memory (MB)"] > 0


def test_production_looks_each_sku_up_once(monkeypatch):
    from pages_src import dashboard, production
    monkeypatch.setattr(dashboard, "_opts_for", lambda: None)        # store not readable: still once per SKU
    calls = []

    def fake(m, data, r):
        calls.append(r["customer_sku_name"])
        return {"Kenya": {"spec": ["18C"]}}

    one = production._sku_opts(None, {}, fake)
    row = {"city": "PTP Bangalore", "customer": "Zepto", "customer_sku_name": "1PC - Avocado",
           "parent_sku": "Avocado", "variety": ""}
    assert one(row) == one(dict(row)) == {"Kenya": {"spec": ["18C"]}}
    assert one({**row, "variety": "Hass"}) and calls == ["1PC - Avocado", "1PC - Avocado"]


def test_production_uses_the_dashboard_store_when_there(monkeypatch):
    from pages_src import dashboard, production
    shared = object()
    monkeypatch.setattr(dashboard, "_opts_for", lambda: shared)
    assert production._sku_opts(None, {}, None) is shared
