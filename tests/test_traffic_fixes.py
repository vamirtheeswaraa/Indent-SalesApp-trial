"""17 Dec: fewer Google requests at busy times (traffic log of 17 Dec, 10:40-11:00: 123 requests in one minute).

1. Cached reads are keyed by the tab's write version: a save refreshes only the tabs it wrote.
2. The production tabs are rewritten in the background at most once a minute, only for the cities saved.
3. PO alerts write their Mail_Log lines in one go; the e-mail and device lists come from the cached copy.
"""
import threading
import time

import pandas as pd
import pytest

from core import alerts, auto_sheet, indents, later, recipients, sheets
from core.schema import ACCESS, MAIL_LOG, MAIL_RECIPIENTS, PO_FREEZE
from core.sheets import LocalBackend


class Counting(LocalBackend):
    def __init__(self, folder):
        super().__init__(folder)
        self.reads = []

    def _get_values(self, tabs):
        self.reads.extend(tabs)
        return super()._get_values(tabs)


@pytest.fixture
def backend(tmp_path, monkeypatch):
    b = Counting(tmp_path)
    b.ensure_tabs()
    monkeypatch.setattr(indents, "get_backend", lambda: b)
    monkeypatch.setattr(sheets, "get_backend", lambda: b)
    monkeypatch.setattr(recipients, "get_backend", lambda: b)
    indents.refresh_all()
    b.reads.clear()
    return b


# ------------------------------------------------------------------ 1. per-tab versions

def test_every_raw_write_raises_the_tab_version(backend):
    v = sheets.tab_version(MAIL_LOG)
    backend.append_dicts(MAIL_LOG, [{"kind": "x"}])
    assert sheets.tab_version(MAIL_LOG) == v + 1
    backend._append_raw(MAIL_LOG, [["a"]])                 # direct raw callers (master_add, bulk_import) too
    assert sheets.tab_version(MAIL_LOG) == v + 2
    w = sheets.tab_version(PO_FREEZE)
    backend.update_cells(MAIL_LOG, 2, {"kind": "y"})
    backend.delete_rows(MAIL_LOG, 2, 2)
    assert sheets.tab_version(MAIL_LOG) == v + 4 and sheets.tab_version(PO_FREEZE) == w


def test_a_save_refreshes_only_the_tab_it_wrote(backend):
    indents._cached_tab(PO_FREEZE)
    indents._cached_tab(ACCESS)
    assert backend.reads == [PO_FREEZE, ACCESS]
    indents._cached_tab(PO_FREEZE)
    indents._cached_tab(ACCESS)
    assert backend.reads == [PO_FREEZE, ACCESS]             # both cached
    backend.append_dicts(PO_FREEZE, [{"indent_id": "IN-001", "version": 1}])
    indents.clear_cache()                                   # what every save still calls: no longer clears all
    df = indents._cached_tab(PO_FREEZE)
    indents._cached_tab(ACCESS)
    assert backend.reads.count(PO_FREEZE) == 2 and backend.reads.count(ACCESS) == 1   # Access not read again
    assert df["indent_id"].tolist() == ["IN-001"]           # the save shows at once


def test_refresh_button_still_forgets_everything(backend):
    indents._cached_tab(ACCESS)
    indents.refresh_all()
    indents._cached_tab(ACCESS)
    assert backend.reads.count(ACCESS) == 2


def test_indent_lines_cache_follows_writes(backend):
    assert indents.read_lines().empty
    n = len(backend.reads)
    indents.read_lines()
    assert len(backend.reads) == n                          # cached
    backend.append_dicts("Indent_Lines", [{"indent_id": "IN-001", "version": 1, "status": "Submitted"}])
    assert indents.read_lines()["indent_id"].tolist() == ["IN-001"]


# ------------------------------------------------------------------ 2. once a minute, cities added up

def test_job_folds_requests_and_adds_up_the_cities():
    runs, done = [], threading.Event()

    def fn(b, keys):
        runs.append(keys)
        done.set()

    job = later.Job("t", fn, settle=0.2, gap=0.6)
    job.request(None, {"PTP Chennai"})
    job.request(None, {"PTP Bangalore"})
    assert done.wait(2)
    assert runs == [{"PTP Chennai", "PTP Bangalore"}]
    done.clear()
    t0 = time.monotonic()
    job.request(None, None)                                 # None = every city
    assert done.wait(3)
    assert runs[-1] is None and time.monotonic() - t0 >= 0.3   # not sooner than the gap after the first run


def test_only_the_saved_cities_are_rewritten(monkeypatch):
    opened = []

    class C:
        def open_by_key(self, k):
            opened.append(k)
            raise RuntimeError("stop here")                 # enough to see which sheets were opened

    class B:
        client = C()

    from core import prod_actual, processed2
    monkeypatch.setattr(prod_actual, "read", lambda b=None: pd.DataFrame())
    monkeypatch.setattr(processed2, "read", lambda b=None: pd.DataFrame())
    auto_sheet.publish_new(B(), {"PTP Chennai"})
    t = auto_sheet.new_targets()
    assert opened == [t["Chennai"]["id"]]
    opened.clear()
    auto_sheet.publish_new(B(), None)
    assert sorted(opened) == sorted(x["id"] for x in t.values())
    assert auto_sheet._wanted("Bangalore", {"PTP Bangalore"}) and not auto_sheet._wanted("Bangalore", {"PTP Mumbai"})


def test_corrected_lines_reach_the_production_tabs(backend, monkeypatch):
    """update_entries called a module that did not exist (`tracking_sheet`), so the tabs were not rewritten."""
    from core import prod_actual, processed2
    calls = []
    monkeypatch.setattr(processed2, "publish_soon", lambda b=None, cities=None: calls.append(cities))
    prod_actual.save(backend, [{"production_date": "2026-12-17", "city": "PTP Chennai", "parent_sku": "Kiwi",
                                "boxes_moved": 2, "executive": "A"}], "x@y.com")
    assert calls == [{"PTP Chennai"}]
    eid = prod_actual.read(backend).iloc[0]["entry_id"]
    assert prod_actual.update_entries(backend, {eid: {"pcs_per_box": 100}}, "x@y.com") == 1
    assert calls[-1] == {"PTP Chennai"}


# ------------------------------------------------------------------ 3. PO uploads

def test_alerts_log_in_one_write(backend, monkeypatch):
    from core import config
    monkeypatch.setattr(config, "trial_copy", lambda: False)
    monkeypatch.setattr(alerts, "publish", lambda email, title, lines, **k: (True, "ok"))
    msgs = [{"kind": "diff", "title": "PO difference", "lines": ["a"]},
            {"kind": "new", "title": "New SKU", "lines": ["b"]}]
    v = sheets.tab_version(MAIL_LOG)
    out = alerts.send(["a@x.com", "b@x.com", "c@x.com"], msgs, "IN-001")
    assert len(out) == 6
    assert sheets.tab_version(MAIL_LOG) == v + 1            # one write for six log lines
    assert len(recipients.read_log()) == 6


def test_recipient_list_is_cached_and_follows_edits(backend):
    recipients.read_all()
    recipients.read_all()
    assert backend.reads.count(MAIL_RECIPIENTS) == 1
    backend.append_dicts(MAIL_RECIPIENTS, [{"Email": "n@x.com", "Name": "N", "Active": "yes"}])
    assert [r.email for r in recipients.read_all()] == ["n@x.com"]
