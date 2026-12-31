"""Hourly e-mail to the ground team: every hour 8 AM-2 PM IST, on the hour
(secret `production_mail_hours`, default hourly_mail_from..hourly_mail_to).

26 Nov (user): each active ground-team address gets, for the delivery day(s),
only the **Batching sheet** of the indents in its cities (counts, one table per
customer · delivery point with spec, indent qty, PO qty, difference, status),
in the body and as Excel.

Started by cron-job.org (exact time) or the GitHub schedule (backup) through
scripts/wake_and_send.py, or from the Access page with "Send sample".
Mail_Log keeps one line per e-mail, so a slot is never sent twice to a person.

8 Dec: two triggers (cron-job.org + a late GitHub run) sometimes reached the app
in the same second; both read Mail_Log before either wrote it, and the slot went
out twice (2 Dec 13:00, 5 Dec 12:00, 6 Dec 09:00 and 12:00). The app runs as one
process, so `run` now holds a lock: the second run waits, then finds the first
one's Mail_Log line and skips. `_SENT` also remembers what this process sent, in
case writing the Mail_Log line failed.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta

from core import config, indents, mailer, masters, recipients, reports


def mail_on() -> bool:
    """23 Dec (user): the hourly e-mail is stopped until he asks for it again. Secret
    `hourly_mail_on = true` (or the default here) starts it. Only this e-mail: the hourly run
    still syncs the dispatch sheets and checks the tabs; PO e-mails and "Send sample" work."""
    return str(config.get("hourly_mail_on", False)).strip().lower() in ("true", "1", "yes", "on")


def hours() -> tuple[int, int]:
    try:
        a, b = config.get("hourly_mail_from", 8), config.get("hourly_mail_to", 14)
        return int(a), int(b)
    except (TypeError, ValueError):
        return 8, 14


def delivery_offsets() -> list[int]:
    """Which delivery days the hourly e-mail covers: 0 = today (default), 1 = tomorrow."""
    v = config.get("hourly_mail_days", [0])
    if isinstance(v, (int, float, str)):
        v = [v]
    try:
        return sorted({int(x) for x in v}) or [0]
    except (TypeError, ValueError):
        return [0]


def send_hours() -> list[int]:
    """The hours (IST) the production e-mail goes out: secret `production_mail_hours`,
    default = every hour from hourly_mail_from to hourly_mail_to (8 AM-2 PM)."""
    first, last = hours()
    default = list(range(first, last + 1))          # every hour 8 AM-2 PM
    v = config.get("production_mail_hours", default)
    if isinstance(v, (int, float, str)):
        v = [v]
    try:
        return sorted({int(x) for x in v}) or default
    except (TypeError, ValueError):
        return default


_SEND_LOCK = threading.Lock()
_SENT: set[tuple[str, str]] = set()   # (slot key, e-mail) sent by this process

CATCH_UP_HOURS = 3   # a scheduled run up to 3 h late still sends a missed slot (once, via Mail_Log)
EARLY_MINUTES = 5    # a run up to 5 min before the hour counts for that hour, so the mail lands at :00


def slot_for(now: datetime) -> datetime | None:
    """The send hour this run belongs to, or None. A run from 5 minutes before a
    send hour (7:55) up to 3 hours after it (10:59) belongs to that slot; when two
    slots qualify (8:57 with 8 and 9), the later one wins. The exact-time trigger
    (cron-job.org) fires at 7:58 / 8:58 so the mail lands at 8:00 / 9:00; the
    Mail_Log check sends each slot only once."""
    mins = now.hour * 60 + now.minute
    due = [s for s in send_hours() if s * 60 - EARLY_MINUTES <= mins < (s + CATCH_UP_HOURS) * 60]
    if not due:
        return None
    return now.replace(hour=max(due), minute=0, second=0, microsecond=0)


def slot_label(slot: datetime) -> str:
    return f"{slot:%I:%M %p}, {slot:%a %d %b}".lstrip("0")


def run(now: datetime | None = None, force: bool = False, only: str | None = None) -> list[dict]:
    """Send this hour's e-mails. force: send even outside the window or if
    already sent (used by "Send now"). only: one recipient's e-mail."""
    if not force and not mail_on():
        return [{"to": "-", "status": "skipped", "detail": "hourly e-mail is switched off"}]
    now = now or config.now_ist()
    slot = slot_for(now)
    if slot is None:
        if not force:
            return [{"to": "-", "status": "skipped",
                     "detail": "not a send hour (" + ", ".join(f"{h}:00" for h in send_hours()) + ")"}]
        slot = now.replace(minute=0, second=0, microsecond=0)
    key = f"{slot:%Y-%m-%d %H:%M}"
    label = slot_label(slot)
    people = [r for r in recipients.ground() if r.active]
    if only:
        people = [r for r in people if r.email.lower() == only.lower()]
    if not people:
        return [{"to": "-", "status": "skipped", "detail": "no active recipients with the hourly e-mail"}]
    with _SEND_LOCK:   # one run at a time: a second trigger waits, then skips (see top)
        lines = indents.read_lines(fresh=True)
        m = masters.load_masters()
        days = [(slot.date() + timedelta(days=k)).isoformat() for k in delivery_offsets()]
        results = []
        for r in people:
            done = (key, r.email.lower())
            if not force and (done in _SENT or recipients.already_sent("hourly", key, r.email)):
                results.append({"to": r.email, "status": "skipped", "detail": f"already sent for {key}"})
                continue
            ok, why, n = _send_one([r.email], r, lines, m, days, slot, label)
            if ok:
                _SENT.add(done)
            recipients.log("hourly", key, r.email, ok, why)
            results.append({"to": r.email, "status": "sent" if ok else "failed", "detail": why, "indents": n})
        return results


def _send_one(to: list[str], scope: recipients.Recipient | None, lines, m, days, slot, label,
              sample: bool = False) -> tuple[bool, str, int]:
    """26 Nov (user): the hourly e-mail carries only the Batching sheet (body + Excel)."""
    html_parts, files, n = [], [], 0
    scope_txt = scope.scope_text() if scope else "everything"
    for day in days:
        rows = reports.day_rows(lines, day)
        if scope is not None:
            rows = scope.filter(rows)
        n += 0 if rows is None or rows.empty else rows["indent_id"].nunique()
        view = reports.batching_view(rows, m, day)
        html_parts.append(reports.batching_mail_html(view, day, label, scope.name if scope else "", scope_txt))
        files += reports.batching_mail_files(view, day, label)
    day_txt = " + ".join(reports.fmt_day(d) for d in days)
    subject = (("[SAMPLE] " if sample else "") + f"Batching sheet {slot:%I:%M %p} - delivery {day_txt} - "
               f"{n} indent(s)").replace(" 0", " ", 1)
    text = (f"Batching sheet for delivery {day_txt} as of {label} ({scope_txt}). "
            "The full sheet is attached as Excel.")
    msg = mailer.build_message(to, subject, "<hr>".join(html_parts), text, files)
    ok, why = mailer.deliver(msg)
    return ok, why, n


def send_sample(to: str, scope: recipients.Recipient | None = None) -> tuple[bool, str]:
    """Send this hour's production e-mail now to one address (to check how it looks)."""
    now = config.now_ist()
    slot = now.replace(minute=0, second=0, microsecond=0)
    days = [(slot.date() + timedelta(days=k)).isoformat() for k in delivery_offsets()]
    ok, why, n = _send_one([to], scope, indents.read_lines(fresh=True), masters.load_masters(),
                           days, slot, slot_label(slot), sample=True)
    recipients.log("sample-hourly", f"{slot:%Y-%m-%d %H:%M}", to, ok, why)
    return ok, (f"Sample production e-mail sent to {to} ({n} indents)." if ok
                else f"Sample e-mail not sent: {why}")


def preview(day: str, scope: recipients.Recipient | None = None) -> list[tuple[str, bytes, str]]:
    """The file as it would go out now (for downloading on the Access page)."""
    rows = reports.day_rows(indents.read_lines(), day)
    if scope is not None:
        rows = scope.filter(rows)
    m = masters.load_masters()
    return reports.batching_mail_files(reports.batching_view(rows, m, day), day, slot_label(config.now_ist()))
