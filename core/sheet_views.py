"""Two read-only tabs in the Google Sheet for people (19 Nov, user-approved):

- Indent_vs_PO: one row per indent item (and per PO-only item): indent qty, PO qty,
  difference, result. Differences are coloured red.
- Indent_Changes: one row per change made to an indent item (qty / price changed,
  item added or removed, delivery date moved), newest first.

Both are rebuilt from Indent_Lines, PO_Freeze, Change_Log (and PO_Item_Map) after
every save, so they are never edited by hand. The app itself never reads them."""
from __future__ import annotations

import functools
import re
import threading
import time

import pandas as pd

from core import config, rowindex

from core.models import fmt_num
from core.schema import CHANGE_LOG, INDENT_LINES, PO_END, PO_FREEZE, PO_ITEM_MAP, STATUS_CANCELLED

VS_TAB = "Indent_vs_PO"
CHANGES_TAB = "Indent_Changes"

VS_COLS = ["Delivery", "City", "Facility", "Customer", "Store", "Indent", "PO no", "PO at", "Customer SKU Name",
           "Indent qty", "PO qty", "Diff", "Result"]
CH_COLS = ["Delivery", "Indent", "City", "Facility", "Customer", "Store", "Customer SKU Name", "Time", "By", "Change"]

BAD = ("Differs", "Not on PO", "Not on indent")
RED = (0.99, 0.85, 0.84)
GREEN = (0.85, 0.94, 0.85)


@functools.lru_cache(maxsize=5000)
def _day(d) -> str:
    try:
        return pd.Timestamp(str(d)[:10]).strftime("%d-%b-%Y")
    except (ValueError, TypeError):
        return str(d or "")


@functools.lru_cache(maxsize=20000)
def _when(ts) -> str:
    t = pd.to_datetime(ts, errors="coerce", utc=True)
    if pd.isna(t):
        return str(ts or "")
    return t.tz_convert("Asia/Kolkata").strftime("%d-%b %H:%M")


def item_map(df: pd.DataFrame | None) -> dict[str, dict[str, str]]:
    """PO_Item_Map as {customer: {PO name or code (case-folded): our SKU name}}."""
    out: dict[str, dict[str, str]] = {}
    if df is None or df.empty:
        return out
    for r in df.to_dict("records"):
        sku = str(r.get("Customer SKU Name") or "").strip()
        cust = str(r.get("Customer") or "").strip().casefold()
        if not sku:
            continue
        for k in (r.get("PO Item Code"), r.get("PO Item Name")):
            if str(k or "").strip():
                out.setdefault(cust, {})[" ".join(str(k).split()).casefold()] = sku
    return out


def vs_rows(lines: pd.DataFrame, po: pd.DataFrame | None, maps: dict | None = None) -> list[dict]:
    """Indent vs PO for every indent (current version, not deleted)."""
    from core import indents
    out = []
    if lines is None or lines.empty:
        return out
    cur = indents.current_rows(lines)
    order = (cur.groupby("indent_id").first()
                .reset_index()
                .sort_values(["delivery_date", "customer", "store", "indent_id"],
                             ascending=[False, True, True, True]))
    for h in order.to_dict("records"):
        iid = str(h["indent_id"])
        snap = indents.snapshot(lines, iid)
        if snap is None or snap.status == STATUS_CANCELLED:
            continue
        info = indents.po_info(po, iid)
        pos = []
        if po is not None and not po.empty and "indent_id" in po.columns:
            pos = [r for r in rowindex.records(po, ("indent_id",), str, (iid,), ("kind", "confirmed_at"))
                   if str(r.get("kind", "")).lower() != PO_END]
        po_at = _when(pos[-1]["confirmed_at"]) if pos and "confirmed_at" in pos[-1] else ""
        base = {"Delivery": _day(h["delivery_date"]), "City": h["city"],
                "Facility": config.facility_of(h["city"], h.get("facility", "")), "Customer": h["customer"],
                "Store": h["store"], "Indent": iid, "PO no": ", ".join(info["numbers"]), "PO at": po_at}
        if info["pos"] == 0 or info["qty"] is None:
            res = "No PO yet" if info["pos"] == 0 else "PO without item qty"
            for x in snap.lines:
                out.append({**base, "Customer SKU Name": x.customer_sku_name, "Indent qty": fmt_num(x.qty),
                            "PO qty": "", "Diff": "", "Result": res})
            continue
        more = indents.is_multi_po(snap.header.customer, snap.indent_id) and not info["ended"] and snap.status != "Frozen"
        for r in indents.po_vs_indent(snap.lines, info, (maps or {}).get(str(h["customer"]).strip().casefold(), {})):
            if r["indent_qty"] is None:
                result = "Not on indent"
            elif r["ok"]:
                result = "Match"
            elif r["po_qty"] is None:
                result = "Not on PO"
            else:
                result = "Differs"
            if more and result != "Match":
                result = "More POs coming"
            d = r["diff"]
            out.append({**base, "Customer SKU Name": r["customer_sku_name"],
                        "Indent qty": "" if r["indent_qty"] is None else fmt_num(r["indent_qty"]),
                        "PO qty": "" if r["po_qty"] is None else fmt_num(r["po_qty"]),
                        "Diff": "" if r["ok"] or d is None else ("+" if d > 0 else "") + fmt_num(d),
                        "Result": result})
    return out


def _added_qty(text: str) -> str:
    m = re.search(r"qty\s*=\s*([^;]+)", str(text or ""))
    return m.group(1).strip() if m else ""


def change_rows(lines: pd.DataFrame, log: pd.DataFrame | None) -> list[dict]:
    """Only real changes to items (and moved delivery dates), newest first."""
    if log is None or log.empty or lines is None or lines.empty:
        return []
    from core import indents
    head = indents.current_rows(lines, include_cancelled=True).groupby("indent_id").first()
    rows = []
    for c in log.to_dict("records"):
        t, f = str(c.get("change_type") or ""), str(c.get("field") or "")
        if t == "line_changed":
            what = f"{c.get('old_value')} → {c.get('new_value')}" if f == "qty" else \
                f"{f} {c.get('old_value')} → {c.get('new_value')}"
        elif t == "line_added":
            what = f"added {_added_qty(c.get('new_value'))}".strip()
        elif t == "line_removed":
            what = "removed"
        elif t == "header_changed" and f == "delivery_date":
            what = f"delivery {_day(c.get('old_value'))} → {_day(c.get('new_value'))}"
        else:
            continue                                     # status changes (PO, lock, delete) are not item changes
        iid = str(c.get("indent_id") or "")
        h = head.loc[iid] if iid in head.index else {}
        rows.append({"_ts": pd.to_datetime(c.get("changed_at"), errors="coerce", utc=True),
                     "Delivery": _day(h.get("delivery_date", "")), "Indent": iid, "City": h.get("city", ""),
                     "Facility": config.facility_of(h.get("city", ""), h.get("facility", "")) if len(h) else "",
                     "Customer": h.get("customer", ""), "Store": h.get("store", ""),
                     "Customer SKU Name": c.get("customer_sku_name") or "",
                     "Time": _when(c.get("changed_at")),
                     "By": str(c.get("changed_by") or "").split("@")[0], "Change": what})
    rows.sort(key=lambda r: (r["_ts"] if not pd.isna(r["_ts"]) else pd.Timestamp(0, tz="UTC")), reverse=True)
    for r in rows:
        r.pop("_ts")
    return rows


def _values(rows: list[dict], cols: list[str]) -> list[list]:
    return [cols] + [[r.get(c, "") for c in cols] for r in rows]


def refresh(backend=None) -> None:
    """Rebuild both tabs (one read, two writes, two colour calls)."""
    from core import indents
    b = backend or indents.get_backend()
    tabs = set(b.list_tabs())
    want = [t for t in (INDENT_LINES, PO_FREEZE, CHANGE_LOG, PO_ITEM_MAP) if t in tabs]
    data = b.read_many(want)
    lines = indents.prepare(data.get(INDENT_LINES, pd.DataFrame()))
    po = indents.live_pos(data.get(PO_FREEZE))
    vs = vs_rows(lines, po, item_map(data.get(PO_ITEM_MAP)))
    ch = change_rows(lines, data.get(CHANGE_LOG))
    b.replace_tab(VS_TAB, _values(vs, VS_COLS))
    b.color_rows(VS_TAB, len(VS_COLS), {RED: [i + 2 for i, r in enumerate(vs) if r["Result"] in BAD]},
                 n_rows=len(vs) + 1)
    b.replace_tab(CHANGES_TAB, _values(ch, CH_COLS))
    b.color_rows(CHANGES_TAB, len(CH_COLS), {}, n_rows=len(ch) + 1)


# 17 Dec: at most one rebuild a minute. Before, every save started one (only one ran at a time, and saves during
# a run were folded into one more run), so a busy minute rebuilt both tabs and re-synced every ops sheet several
# times (16 Dec: ~11 rebuilds in 10 minutes, half of all writes). Now saves only mark the views as out of date;
# one background worker rebuilds them SETTLE seconds after the first such save, and never sooner than MIN_GAP
# after its previous rebuild. Every rebuild reads the sheet as it is at that moment, so the last save is always
# in it: no change is lost, only folded into the next rebuild.
MIN_GAP = 60.0
SETTLE = 10.0
_cv = threading.Lock()
_st = {"pending": False, "since": 0.0, "running": False, "last": -1e9}


def _rebuild(b) -> None:
    try:
        refresh(b)
    except Exception:  # noqa: BLE001 - a view; the next save tries again
        pass
    try:                # 24 Nov: the ops teams' dispatch sheets
        from core import dispatch_sync
        dispatch_sync.sync(b)
    except Exception:  # noqa: BLE001
        pass


def _worker(b) -> None:
    while True:
        with _cv:
            if not _st["pending"]:
                _st["running"] = False          # decided under the lock: a save after this starts a new worker
                return
            wait = max(_st["since"] + SETTLE, _st["last"] + MIN_GAP) - time.monotonic()
            if wait <= 0:
                _st["pending"] = False          # saves from here on are after the read below: they wait their turn
                _st["last"] = time.monotonic()
        if wait > 0:
            time.sleep(min(wait, MIN_GAP))
            continue
        _rebuild(b)


def refresh_soon() -> None:
    """After a save: mark the Indent_vs_PO / Indent_Changes tabs (and the ops dispatch sheets) out of date; a
    background worker rebuilds them at most once a minute (see above). On the local test backend: at once.
    Never raises: these tabs are only a view."""
    from core import indents
    try:
        b = indents.get_backend()
    except Exception:  # noqa: BLE001
        return
    if type(b).__name__ != "GoogleBackend":
        try:
            refresh(b)
        except Exception:  # noqa: BLE001
            pass
        return
    with _cv:
        if not _st["pending"]:
            _st["pending"], _st["since"] = True, time.monotonic()
        if _st["running"]:
            return
        _st["running"] = True
    threading.Thread(target=_worker, args=(b,), name="sheet-views", daemon=True).start()


START_WAIT = 90.0


def _start_job() -> None:
    refresh_soon()
    try:                                   # 11 Dec: also the teams' production tabs (old + Mumbai layout)
        from core import auto_sheet
        auto_sheet.publish_soon()
    except Exception:  # noqa: BLE001
        pass


def after_start() -> None:
    """Once per server start. On Google START_WAIT seconds later (everybody signs in again in the first minute);
    a save in between starts its own rebuild as always. On the local test backend: at once. Never raises."""
    from core import indents
    try:
        google = type(indents.get_backend()).__name__ == "GoogleBackend"
    except Exception:  # noqa: BLE001
        google = True
    if not google:
        _start_job()
        return
    t = threading.Timer(START_WAIT, _start_job)
    t.daemon = True
    t.start()


__all__ = ["refresh", "after_start", "refresh_soon", "vs_rows", "change_rows", "item_map", "VS_TAB", "CHANGES_TAB"]
