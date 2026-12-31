"""Recipients, report files, hourly e-mail and SO e-mail (local back end, fake SMTP)."""
from datetime import timedelta

import pandas as pd
import pytest

from core import config, hourly, indents, mailer, recipients, reports
from core.models import IndentHeader, IndentLine
from core.recipients import Recipient
from core.sheets import LocalBackend

TODAY = config.now_ist().date().isoformat()
HASS = IndentLine("Avocado", "1PC - Hass Avocado Imported", "", "Pcs", 30, 120)
KIWI = IndentLine("Kiwi", "2PC - Green Kiwi", "", "Pcs", 5, 50)


@pytest.fixture
def env(tmp_path, monkeypatch):
    b = LocalBackend(tmp_path)
    b.ensure_tabs()
    for mod in (indents, recipients):
        monkeypatch.setattr(mod, "get_backend", lambda: b)
    sent = []
    monkeypatch.setattr(mailer, "deliver", lambda msg: (sent.append(msg) or (True, "ok")))
    monkeypatch.setattr(indents, "date_allowed", lambda *a, **k: True)
    monkeypatch.setattr(indents, "can_edit", lambda *a, **k: True)
    from tests.test_indents_flow import _masters
    monkeypatch.setattr(hourly.masters, "load_masters", _masters)
    monkeypatch.setattr(hourly, "_SENT", set())
    return b, sent


def _hdr(store, customer="Zepto", city="Bangalore"):
    return IndentHeader(TODAY, city, customer, store, "10:30")


def test_two_lists_city_only_and_po_list_gets_everything(env):
    recipients.upsert(Recipient("G@x.com", "Ground A", "Ground", hourly=True, cities=["Bangalore"],
                                customers=["Zepto"]), by="o")
    recipients.upsert(Recipient("c@x.com", "Central", "Central", so=True, customers=["Zepto"]), by="o")
    recipients.upsert(Recipient("g@x.com", "Ground A2", "Ground", hourly=True, cities=["Bangalore"]), by="o")
    recipients.upsert(Recipient("g@x.com", "Same person", "Central", so=True), by="o")   # in both lists
    assert [r.email for r in recipients.ground()] == ["g@x.com"]                # same address+team updated
    g = recipients.ground()[0]
    assert g.name == "Ground A2" and g.cities == ["Bangalore"] and g.customers == []
    assert g.sees("bangalore", "Swiggy", "x") and not g.sees("Chennai", "Zepto", "x")
    # PO e-mails: every address gets every PO, whatever city / customer
    assert [r.email for r in recipients.so_list("Chennai", "Swiggy", "S")] == ["c@x.com", "g@x.com"]
    assert recipients.remove("g@x.com", "Central")
    assert recipients.ground()


def test_hourly_mail_is_off_until_asked_for(env):
    """23 Dec (user): stopped for now; the list stays and nothing goes out."""
    b, sent = env
    indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    recipients.upsert(Recipient("z@x.com", "Team", hourly=True), by="o")
    res = hourly.run(now=config.now_ist().replace(hour=8, minute=2))
    assert res[0]["status"] == "skipped" and "switched off" in res[0]["detail"] and not sent
    assert len(recipients.ground()) == 1


def test_hourly_production_mail_per_scope_pdf_excel_and_no_repeat(env, monkeypatch):
    monkeypatch.setattr(hourly, "mail_on", lambda: True)
    b, sent = env
    indents.submit_new(_hdr("Store A"), [HASS, KIWI], "s@x.com")
    indents.submit_new(_hdr("Store S", "Swiggy"), [HASS], "s@x.com")
    indents.submit_new(_hdr("Store C", city="Chennai"), [HASS], "s@x.com")
    recipients.upsert(Recipient("z@x.com", "Bangalore team", hourly=True, cities=["Bangalore"]), by="o")
    recipients.upsert(Recipient("all@x.com", "Everyone", hourly=True), by="o")
    at9 = config.now_ist().replace(hour=8, minute=2)          # the 8 AM send
    res = hourly.run(now=at9)
    assert [r["status"] for r in res] == ["sent", "sent"]
    by_to = {m["To"]: m for m in sent}
    z = by_to["z@x.com"]
    names = sorted(p.get_filename() for p in z.iter_attachments())
    # 26 Nov: only the Batching sheet (body + one Excel), item numbers, scoped by city
    assert len(names) == 1 and names[0].startswith("Batching_") and names[0].endswith(".xlsx")
    body = z.get_body(("html",)).get_content()
    assert "Batching sheet" in body and "Production by customer" not in body \
        and ">#</th>" in body and "No PO yet" in body and "Chennai" not in body
    assert z["Subject"].startswith("Batching sheet ") and "2 indent" in z["Subject"]      # Bangalore only
    assert "3 indent" in by_to["all@x.com"]["Subject"] and "Chennai" in by_to["all@x.com"].get_body(("html",)).get_content()
    # same slot again (also at 8:50): nothing new; not a send hour: skipped
    assert {r["status"] for r in hourly.run(now=at9.replace(minute=40))} == {"skipped"}
    assert {r["status"] for r in hourly.run(now=at9.replace(hour=8, minute=50))} == {"skipped"}
    assert hourly.run(now=at9.replace(hour=19))[0]["detail"].startswith("not a send hour")
    assert {r["status"] for r in hourly.run(now=at9.replace(hour=8, minute=58))} == {"sent"}   # the 9 AM slot
    assert hourly.run(now=at9.replace(hour=19))[0]["status"] == "skipped"
    assert len(sent) == 4
    log = recipients.read_log()
    assert set(log["kind"]) == {"hourly"} and set(log["status"]) == {"sent"}
    ok, msg = hourly.send_sample("me@x.com")
    assert ok and sent[-1]["To"] == "me@x.com" and sent[-1]["Subject"].startswith("[SAMPLE] Batching sheet")


def test_hourly_two_triggers_at_once_send_once(env, monkeypatch):
    """8 Dec: cron-job.org and a late GitHub run reached the app in the same second
    and both sent the slot. Now the second waits for the first and skips."""
    import threading
    import time
    monkeypatch.setattr(hourly, "mail_on", lambda: True)
    b, sent = env
    indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    recipients.upsert(Recipient("z@x.com", "Team", hourly=True), by="o")
    real = mailer.deliver
    monkeypatch.setattr(mailer, "deliver", lambda msg: (time.sleep(0.3), real(msg))[1])   # a slow send
    at8 = config.now_ist().replace(hour=8, minute=0, second=0)
    out = []
    go = threading.Barrier(2)
    runs = [threading.Thread(target=lambda: (go.wait(), out.append(hourly.run(now=at8)))) for _ in range(2)]
    for t in runs:
        t.start()
    for t in runs:
        t.join()
    assert len(sent) == 1
    assert sorted(r[0]["status"] for r in out) == ["sent", "skipped"]
    # Mail_Log could not be written: this process still remembers the send
    monkeypatch.setattr(recipients, "already_sent", lambda *a: False)
    assert hourly.run(now=at8.replace(minute=30))[0]["status"] == "skipped" and len(sent) == 1


def test_hourly_slot_window():
    now = config.now_ist().replace(minute=5)
    assert hourly.slot_for(now.replace(hour=8, minute=0)).hour == 8
    assert hourly.slot_for(now.replace(hour=7, minute=58)).hour == 8     # exact trigger fires 2 min early
    assert hourly.slot_for(now.replace(hour=8, minute=58)).hour == 9     # 9 AM slot, not 8
    assert hourly.slot_for(now.replace(hour=11, minute=50)).hour == 11   # every hour 8 AM-2 PM
    assert hourly.slot_for(now.replace(hour=13, minute=56)).hour == 14
    assert hourly.slot_for(now.replace(hour=16, minute=59)).hour == 14   # late run still catches 2 PM
    assert hourly.slot_for(now.replace(hour=17)) is None
    assert hourly.slot_for(now.replace(hour=7, minute=50)) is None


def test_reports_overall_clubs_customers_and_customer_level_keeps_stores(env):
    indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    indents.submit_new(_hdr("Store S", "Swiggy"), [HASS, KIWI], "s@x.com")
    rows = reports.day_rows(indents.read_lines(fresh=True), TODAY)
    from tests.test_indents_flow import _masters
    o = reports.production_view(rows, _masters())
    assert "Customer SKU Name" not in o.columns and "Customer" not in o.columns
    assert o[o["Parent SKU"] == "Avocado"]["Qty"].sum() == 60   # (split only where the spec differs)
    c = reports.customer_df(rows)
    assert list(c["Customer"].unique()) == ["Swiggy", "Zepto"] and set(c["Status"]) == {"Waiting for PO"}
    files = reports.production_mail_files(rows, _masters(), TODAY, "9:00 AM")
    assert [d[:4] for _, d, _ in files] == [b"%PDF"]
    assert "by_customer" in files[0][0]


def test_state_at_shows_each_hour(env):
    iid = indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    df = indents.read_lines(fresh=True)
    t1 = pd.Timestamp(df["submitted_at"].iloc[0]).to_pydatetime()
    indents.submit_update(iid, 1, _hdr("Store A"), [IndentLine(**{**HASS.to_dict(), "qty": 45})], "s@x.com")
    df = indents.read_lines(fresh=True)
    assert reports.state_at(df, t1 - timedelta(seconds=1)).empty            # not created yet
    assert reports.state_at(df, t1 + timedelta(microseconds=1))["qty"].sum() in (30, 45)
    assert reports.state_at(df, config.now_ist() + timedelta(seconds=1))["qty"].sum() == 45


def test_po_mail_is_off_until_asked_for(env):
    """23 Dec (user): no e-mail on a PO; the sample still works."""
    b, sent = env
    iid = indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    recipients.upsert(Recipient("c@x.com", team="Central", so=True), by="o")
    cur = indents.snapshot(indents.read_lines(fresh=True), iid)
    assert mailer.send_so_mail(cur, "po.pdf", b"%PDF-1.4 test", "s@x.com", po_number="77") == (True, "")
    assert not sent
    assert mailer.send_so_mail(cur, "", b"", "s@x.com", to_override=["me@x.com"], sample=True)[0] and len(sent) == 1


def test_so_mail_goes_to_central_team_in_scope(env, monkeypatch):
    monkeypatch.setattr(mailer, "po_mail_on", lambda: True)
    b, sent = env
    iid = indents.submit_new(_hdr("Store A"), [HASS], "s@x.com")
    recipients.upsert(Recipient("c@x.com", team="Central", so=True), by="o")
    recipients.upsert(Recipient("other@x.com", team="Central", so=True, cities=["Chennai"]), by="o")
    v, _ = indents.freeze(iid, 1, "po.pdf", "s@x.com", po_qty={HASS.customer_sku_name: 30}, po_number="77")
    cur = indents.snapshot(indents.read_lines(fresh=True), iid)
    assert cur.version == v
    ok, msg = mailer.send_so_mail(cur, "po.pdf", b"%PDF-1.4 test", "s@x.com", po_number="77")
    assert ok and "c@x.com" in msg and "other@x.com" in msg          # every PO to everyone on the list
    m = sent[-1]
    assert m["Subject"].startswith("Zepto - SO placed - Store A") and "PO 77" in m["Subject"]
    assert sorted(p.get_filename() for p in m.iter_attachments()) == sorted(
        ["po.pdf", f"PO_{iid}_77.xlsx"])                                # the PO as PDF + Excel only
    ok, _ = mailer.send_so_mail(cur, "", b"", "s@x.com", po_number="SAMPLE", to_override=["me@x.com"], sample=True)
    assert ok and sent[-1]["To"] == "me@x.com" and sent[-1]["Subject"].startswith("[SAMPLE] Zepto")
