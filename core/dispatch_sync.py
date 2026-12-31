"""24 Nov (user-approved): the ops team's "BLR FF Ops - Tracker" sheet gets columns A-M filled
by the app, so nobody copy-pastes the Batching sheet any more.

Columns A-M of the tab (secret `dispatch_sheet_tab`, default "Copy of 03 - BLR_MTDispatch"):
Date, City, Customer, Delivery point, Parent SKU, Customer SKU Name, Variety, Lot, Lot Size, Spec,
Indent Qty, Cux PO Qty, Diff in Indent and PO (PO - indent).

Rules (user 24 Nov 4:41 PM):
- The app writes ONLY columns A-M. Columns N onwards are typed by people and never touched.
- A row is found again by Date + Customer + Delivery point + Customer SKU Name + Variety; it only
  gets its A-M values / colour updated. Rows are never moved, sorted or deleted.
- A new indent line becomes a NEW row under the last row that has anything in A-M.
- An item that left the indent (qty 0 / indent cancelled) keeps its row with Indent Qty 0.
- Colours like the Batching sheet: red = PO lower / not on PO, yellow = PO higher,
  orange = on the PO but not on the indent, white = match / no PO yet.
- Runs on the app's server after every indent save / PO upload / freeze (background, with the
  Indent_vs_PO tab), once after a redeploy and on every hourly trigger, so it never depends on
  anyone's own computer being online. Only cities in `dispatch_sheet_cities` (PTP Bangalore).
The sheet must be shared with the app's service account as Editor."""
from __future__ import annotations

import datetime as dt
import hashlib

import pandas as pd

from core import accounts, config, handles
from core.sheets import current_tabs, retried, tab_scope

WIDTH = 14          # A..N once the tab has its Facility column (27 Nov); A..M before that
FAC = 2             # Facility sits after City (column C)
EPOCH = dt.date(1899, 12, 30)
WHITE = (1.0, 1.0, 1.0)
COLOURS = {"PO lower": (0.973, 0.788, 0.788), "Not on PO": (0.973, 0.788, 0.788),
           "PO higher": (1.0, 0.910, 0.604), "Not on indent": (1.0, 0.827, 0.631)}


def sheet_id() -> str:
    return str(config.get("dispatch_sheet_id", "12Zc6-C19dHKxrrdI1XsHn0Hl8zt-mbhxyssb9m5eVTk")).strip()


def tab_name() -> str:
    return str(config.get("dispatch_sheet_tab", "Auto 03 - BLR_MTDispatch")).strip()


def tab_gid() -> int:
    """The tab's fixed id (survives renames; was 'Copy of 03 …', renamed 'Auto 03 …' on 24 Nov)."""
    try:
        return int(config.get("dispatch_sheet_gid", 339596934))
    except (TypeError, ValueError):
        return 0


def targets() -> list[dict]:
    """One entry per ops sheet to keep in sync. Default: Bangalore + Mumbai + Chennai + Delhi + Hyderabad + Pune +
    Coimbatore.
    Override with secret `dispatch_sheets` = [{id, gid, tab, cities, from}, ...]."""
    cfg = config.get("dispatch_sheets", None)
    if cfg:
        return [dict(t) for t in cfg]
    return [
        {"id": sheet_id(), "gid": tab_gid(), "tab": tab_name(),
         "cities": ["PTP Bangalore"], "from": start_date()},
        {"id": str(config.get("dispatch_sheet_id_mumbai",
                              "11KalaFGUHUPX-gWH3Rrbz3_6Bawj7ulckcp9BRg81QM")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_mumbai", 0) or 0),
         "tab": str(config.get("dispatch_sheet_tab_mumbai", "Auto")).strip(),
         "cities": ["PTP Mumbai"],
         "from": str(config.get("dispatch_sync_from_mumbai", "2026-12-06")).strip()[:10]},
        # 14 Dec (user): Chennai's own ops sheet "03CHN FF Ops - Tracker", only its dispatch tab
        {"id": str(config.get("dispatch_sheet_id_chennai",
                              "1VsNX9K8JtMGpixbbUIoQwdABUtyiTVQ3pnxeSLZk4j4")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_chennai", 339596934) or 0),
         "tab": str(config.get("dispatch_sheet_tab_chennai", "Auto03-CHN_MTDispatch-Live")).strip(),
         "cities": ["PTP Chennai"],
         "from": str(config.get("dispatch_sync_from_chennai", "2026-12-13")).strip()[:10],
         "all_days": True},     # 14 Dec (user): every Chennai entry from the first real one (13 Dec), not only the last days
        # 14 Dec night (user): Delhi's own ops sheet "05aDEL FF Ops - Tracker", only its dispatch tab, like Chennai
        {"id": str(config.get("dispatch_sheet_id_delhi",
                              "1cI5VH3TbesdYvlqNDrmog8d6916J58V4SmOz0_vMERI")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_delhi", 339596934) or 0),
         "tab": str(config.get("dispatch_sheet_tab_delhi", "Auto03-DEL_MTDispatch-Live")).strip(),
         "cities": ["PTP Delhi"],
         "from": str(config.get("dispatch_sync_from_delhi", "2026-12-14")).strip()[:10],
         "all_days": True},     # every Delhi entry from the start (first Delhi indent: 15 Dec)
        # 15 Dec (user): Hyderabad's own ops sheet "04aHYD FF Ops - Tracker", only its dispatch tab, like Chennai
        {"id": str(config.get("dispatch_sheet_id_hyderabad",
                              "1zkGzZh5JDm-nlg0E7l7YSYg4wUSTMyQRVMpzuia4dY4")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_hyderabad", 339596934) or 0),
         "tab": str(config.get("dispatch_sheet_tab_hyderabad", "Auto03-HYD_MTDispatch-Live")).strip(),
         "cities": ["PTP Hyderabad"],
         "from": str(config.get("dispatch_sync_from_hyderabad", "2026-12-15")).strip()[:10],
         "all_days": True},     # every Hyderabad entry from 15 Dec (the 19-23 Nov rows were tests)
        # 26 Dec (user): Pune's own ops sheet "06aPUN FF Ops - Tracker", only its dispatch tab, like Chennai
        {"id": str(config.get("dispatch_sheet_id_pune",
                              "1V1CzECUTN10QIvjZPd0nMf5skUD0SLIhS9kzv2CPk5A")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_pune", 339596934) or 0),
         "tab": str(config.get("dispatch_sheet_tab_pune", "Auto03-PUN_MTDispatch-Live")).strip(),
         "cities": ["PTP Pune"],
         "from": str(config.get("dispatch_sync_from_pune", "2026-12-26")).strip()[:10],
         "all_days": True},     # every Pune entry from 26 Dec (Pune became a dispatch city on 25 Dec night)
        # 26 Dec (user): Coimbatore's own ops sheet "07aCBE FF Ops - Tracker", only its dispatch tab
        {"id": str(config.get("dispatch_sheet_id_coimbatore",
                              "1fSiBEFa-TsdovX4lMik4yM3WChwxe1jyfOu1HoNl2HA")).strip(),
         "gid": int(config.get("dispatch_sheet_gid_coimbatore", 339596934) or 0),
         "tab": str(config.get("dispatch_sheet_tab_coimbatore", "Auto03-CBE_MTDispatch-Live")).strip(),
         "cities": ["PTP Coimbatore"],
         "from": str(config.get("dispatch_sync_from_coimbatore", "2026-12-26")).strip()[:10],
         "all_days": True},     # every Coimbatore entry from the first one (IN-831, 26 Dec)
    ]


def _worksheet(client, tgt: dict | None = None):
    tgt = tgt or {}
    ss = retried("dispatch", client.open_by_key, str(tgt.get("id") or sheet_id()))
    gid = int(tgt.get("gid") or tab_gid() or 0)
    if gid:
        try:
            return retried("dispatch", ss.get_worksheet_by_id, gid)
        except Exception:  # noqa: BLE001 - fall back to the name
            pass
    return retried("dispatch", ss.worksheet, str(tgt.get("tab") or tab_name()))


def cities() -> set[str]:
    v = config.get("dispatch_sheet_cities", ["PTP Bangalore"])
    v = [v] if isinstance(v, str) else list(v or [])
    return {str(x).strip().casefold() for x in v if str(x).strip()}


def start_date() -> str:
    """First delivery date written to the tab (user 24 Nov 4:50 PM: start from 24 Nov)."""
    return str(config.get("dispatch_sync_from", "2026-11-24")).strip()[:10]


def days_back() -> int:
    try:
        return int(config.get("dispatch_sync_days_back", 2))
    except (TypeError, ValueError):
        return 2


# ------------------------------------------------------------------ pure helpers (tested)

def _cf(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def serial(day) -> int | None:
    """A date as the Google Sheets day number (what UNFORMATTED_VALUE returns for a date cell)."""
    if isinstance(day, (int, float)) and not isinstance(day, bool):
        return int(day)
    s = str(day or "").strip()
    if not s:
        return None
    for dayfirst in (False, True):
        try:
            d = pd.to_datetime(s, dayfirst=dayfirst, errors="raise").date()
            return (d - EPOCH).days
        except (ValueError, TypeError):
            continue
    return None


def key(day, customer, point, sku, variety) -> tuple:
    return (serial(day), _cf(customer), _cf(point), _cf(sku), _cf(variety))


def _num(v):
    if v is None or v == "" or (isinstance(v, float) and pd.isna(v)):
        return ""
    f = float(v)
    return int(f) if f.is_integer() else round(f, 3)


def to_rows(view: pd.DataFrame) -> list[dict]:
    """Batching view (with 'Delivery date', with_po columns) -> [{key, values (13), status}]."""
    out = []
    for r in view.to_dict("records"):
        vals = [str(r["Delivery date"])[:10], r["City"], r.get("Facility", ""), r["Customer"], r["Delivery point"],
                r.get("Parent SKU", ""),
                r["Customer SKU Name"], r.get("Variety", ""), r.get("Lot", ""), r.get("Lot Size", ""),
                r.get("Spec", ""), _num(r.get("Indent qty")), _num(r.get("PO qty")), _num(r.get("Difference"))]
        vals = ["" if v is None or (isinstance(v, float) and pd.isna(v)) else v for v in vals]
        out.append({"key": key(vals[0], vals[3], vals[4], vals[6], vals[7]), "values": vals,
                    "status": r.get("Status", "")})
    return out


def _same(a, b) -> bool:
    if a in ("", None) and b in ("", None):
        return True
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return _cf(a) == _cf(b)


def plan(existing: list[list], new: list[dict], day_serials: set[int], city_set: set[str],
         first_data_row: int = 2) -> dict:
    """What to write. existing = A-M values of the tab from `first_data_row` on (unformatted: dates
    as day numbers). Returns {"update": [(row, values, status)], "append_at": row,
    "append": [(values, status)]}. Changed rows only; nothing is ever deleted or moved."""
    by_key: dict[tuple, int] = {}
    occ: dict[tuple, int] = {}
    last_used = first_data_row - 1
    for i, r in enumerate(existing):
        row = first_data_row + i
        r = list(r) + [""] * (WIDTH - len(r))
        if any(str(x).strip() for x in r[:WIDTH]):
            last_used = row
            k = key(r[0], r[3], r[4], r[6], r[7])
            n = occ.get(k, 0)
            occ[k] = n + 1
            if k[0] is not None:
                by_key[k + (n,)] = row
    update, append, seen = [], [], set()
    occ_new: dict[tuple, int] = {}
    for n in new:
        i = occ_new.get(n["key"], 0)            # 2 Dec: the n-th row with the same key (one per PO) has its own line
        occ_new[n["key"]] = i + 1
        k = n["key"] + (i,)
        row = by_key.get(k)
        seen.add(k)
        if row is None:
            append.append((n["values"], n["status"]))
            continue
        old = list(existing[row - first_data_row]) + [""] * WIDTH
        vals = n["values"]
        if not all(_same(o, v) for o, v in zip(old[1:WIDTH], vals[1:WIDTH])):
            update.append((row, vals, n["status"]))
    for k, row in by_key.items():               # left the indent: keep the row, Indent Qty 0
        if k in seen or k[0] not in day_serials:
            continue
        old = list(existing[row - first_data_row]) + [""] * WIDTH
        if _cf(old[1]) not in city_set or _same(old[11], 0):
            continue
        po = old[12]
        has_po = str(po).strip() != ""
        vals = [_date_text(k[0])] + list(old[1:11]) + [0, po, _num(po) if has_po else ""]
        update.append((row, vals, "Not on indent" if has_po and not _same(po, 0) else ""))
    append.sort(key=lambda a: (str(a[0][0]), _cf(a[0][2]), _cf(a[0][3]), _cf(a[0][4]), _cf(a[0][5])))
    return {"update": update, "append_at": last_used + 1, "append": append}


def _date_text(s: int) -> str:
    return (EPOCH + dt.timedelta(days=int(s))).isoformat()


# ------------------------------------------------------------------ building + writing

def build(lines: pd.DataFrame, m, days: list[str], city_set: set[str] | None = None) -> list[dict]:
    """Current indent lines (all cities) -> rows for the tab (only `city_set`, only `days`)."""
    from core import indents
    from core.production_calc import batching, with_po
    from pages_src.production import _po_quantities

    cs = city_set if city_set is not None else cities()
    cur = indents.current_rows(lines)
    if cur.empty:
        return []
    cur = cur[cur["city"].map(_cf).isin(cs) & cur["delivery_date"].astype(str).str[:10].isin(days)]
    if cur.empty:
        return []
    po_qty, po_ids, extras = _po_quantities(cur)
    out = []
    for day, part in cur.groupby("delivery_date", sort=True):
        v = with_po(batching(part, m), po_qty, po_ids, [e for e in extras if e["day"] == day])
        v.insert(0, "Delivery date", str(day)[:10])
        fac, by_sku = {}, {}
        for ci, c, s, n, f in zip(part["city"], part["customer"], part["store"], part["customer_sku_name"],
                                  part.get("facility", [""] * len(part))):
            fac[(_cf(c), _cf(s))] = by_sku[(_cf(c), _cf(s), _cf(n))] = config.facility_of(ci, f)
        v["Facility"] = [by_sku.get((_cf(c), _cf(s), _cf(n))) or fac.get((_cf(c), _cf(s)))   # 11 Dec: by SKU first
                         or config.facility_of(ci)
                         for ci, c, s, n in zip(v["City"], v["Customer"], v["Delivery point"],
                                                v["Customer SKU Name"])]
        out += to_rows(v)
    return out


_KEPT: dict[tuple, tuple] = {}         # one entry per ops sheet: (what the rows were made from, the rows)


def _print(df: pd.DataFrame) -> str:
    """A short fingerprint of a table's contents."""
    if df is None or df.empty:
        return ""
    return hashlib.md5(pd.util.hash_pandas_object(df.astype(str), index=False).to_numpy().tobytes()).hexdigest()


def build_kept(lines: pd.DataFrame, m, days: list[str], city_set: set[str]) -> list[dict]:
    """`build`, worked out again only when something it uses changed (26 Dec): this city's indent rows for these
    days, their POs, the PO name links or the masters. A save in one city no longer recalculates the other six.
    The ops tab itself is still read and compared on every sync."""
    from core import indents, masters
    cur = indents.current_rows(lines)
    if cur.empty:
        return []
    cur = cur[cur["city"].map(_cf).isin(city_set) & cur["delivery_date"].astype(str).str[:10].isin(days)]
    if cur.empty:
        return []
    po = indents.read_po_freeze()
    if po is not None and "indent_id" in po.columns:
        po = po[po["indent_id"].astype(str).isin(set(cur["indent_id"].astype(str)))]
    made_from = (tuple(days), _print(cur), _print(po), repr(indents.po_item_links()), masters.stamp())
    slot = tuple(sorted(city_set))
    got = _KEPT.get(slot)
    if got is None or got[0] != made_from:
        got = _KEPT[slot] = (made_from, build(cur, m, days, city_set))
    return [{**r, "values": list(r["values"])} for r in got[1]]


def _a1(row: int, col: int) -> str:
    from gspread.utils import rowcol_to_a1
    return rowcol_to_a1(row, col)


def has_facility(head: list) -> bool:
    """True when the tab's header row has the Facility column after City (column C)."""
    return len(head) > FAC and _cf(head[FAC]) == "facility"


def widen(rows: list[list]) -> list[list]:
    """Old layout (A-M, no Facility) -> the 14 values used here (blank facility)."""
    out = []
    for r in rows:
        r = list(r)
        out.append(r[:FAC] + [""] + r[FAC:] if len(r) > FAC else r)
    return out


def shift_formula(f: str, old: int, new: int) -> str:
    """A row formula moved to another row: every reference to its own row follows ('=Q10+R10' on row 10 ->
    '=Q25+R25' on row 25). References to other rows, and fixed rows ('$10'), stay as they are."""
    import re
    return re.sub(r"(?<![A-Za-z0-9_$])(\$?[A-Za-z]{1,3})%d(?![0-9])" % int(old), r"\g<1>%d" % int(new), str(f))


def carried(block: list[list], first_row: int, rows: list[int]) -> dict:
    """The team's own columns of the rows above (`block`, as formulas, its first row = `first_row`) ->
    {(row, column offset): formula} for the new `rows`: the formulas of the last row that has any, each on
    the new row. Typed values are never copied."""
    for i in range(len(block) - 1, -1, -1):
        cells = {j: c for j, c in enumerate(block[i]) if isinstance(c, str) and c.startswith("=")}
        if cells:
            src = first_row + i
            return {(r, j): shift_formula(c, src, r) for r in rows for j, c in cells.items()}
    return {}


def _carry_formulas(ws, start: int, end: int, col: int) -> int:
    """20 Dec (user): rows the app adds also get the team's formulas (Total Returns, FF Qty ...) from the
    rows above, in the columns after the app's own (`col` = the first of them, 1-based). Only cells that hold
    a formula above are written; nothing typed is touched. Never stops the sync."""
    try:
        lo = max(2, start - 60)
        if start <= lo:
            return 0
        width = max(int(getattr(ws, "col_count", 0) or 0), col)
        block = retried("dispatch", ws.get, f"{_a1(lo, col)}:{_a1(start - 1, width)}",
                        value_render_option="FORMULA")
        cells = carried(block or [], lo, list(range(start, end + 1)))
        if not cells:
            return 0
        data = [{"range": _a1(r, col + j), "values": [[f]]} for (r, j), f in sorted(cells.items())]
        retried("dispatch", ws.batch_update, data, value_input_option="USER_ENTERED")
        return len(data)
    except Exception as e:  # noqa: BLE001
        print(f"[dispatch] formulas not carried down: {type(e).__name__}: {e}", flush=True)
        return 0


def write(ws, p: dict, fac: bool = True) -> int:
    """Apply a plan to the worksheet: values with USER_ENTERED (dates become dates), only the app's
    columns (A-N with the Facility column, A-M on a tab that has none yet)."""
    last = "N" if fac else "M"
    cut = (lambda v: v) if fac else (lambda v: v[:FAC] + v[FAC + 1:])
    data, fmts = [], []
    for row, vals, status in p["update"]:
        data.append({"range": f"A{row}:{last}{row}", "values": [cut(vals)]})
        fmts.append((row, row, status))
    with tab_scope(current_tabs(), "w"):     # measurement only (counts as writes to this ops tab)
        if p["append"]:
            start = p["append_at"]
            end = start + len(p["append"]) - 1
            if ws.row_count < end:
                retried("dispatch", ws.add_rows, end - ws.row_count + 50)
            data.append({"range": f"A{start}:{last}{end}", "values": [cut(v) for v, _ in p["append"]]})
            fmts += [(start + i, start + i, s) for i, (_, s) in enumerate(p["append"])]
        if not data:
            return 0
        retried("dispatch", ws.batch_update, data, value_input_option="USER_ENTERED")
        retried("dispatch", ws.batch_format,
                [{"range": f"A{a}:{last}{b}",
                  "format": {"backgroundColor": dict(zip(("red", "green", "blue"), COLOURS.get(s, WHITE)))}}
                 for a, b, s in fmts])
        if p["append"]:
            _carry_formulas(ws, p["append_at"], p["append_at"] + len(p["append"]) - 1, (14 if fac else 13) + 1)
    return len(data)


def _sync_one(client, tgt: dict, lines: pd.DataFrame, m, today: dt.date) -> str:
    frm = str(tgt.get("from") or start_date()).strip()[:10]
    days = [(today + dt.timedelta(days=k)).isoformat() for k in range(-days_back(), 2)]
    if tgt.get("all_days"):          # every delivery date from the start date to tomorrow
        try:
            first = dt.date.fromisoformat(frm)
            days = [(first + dt.timedelta(days=k)).isoformat() for k in range((today - first).days + 2)]
        except ValueError:
            pass
    days = [d for d in days if d >= frm]
    if not days:
        return "before the start date"
    cs = {_cf(c) for c in (tgt.get("cities") or [])}
    new = build_kept(lines, m, days, cs)

    def apply(ws):          # reads the tab afresh every time: only the handle is cached, never its rows
        head = retried("dispatch", ws.get, "A1:N1")
        fac = has_facility(head[0] if head else [])
        existing = retried("dispatch", ws.get, "A2:N" if fac else "A2:M",
                           value_render_option="UNFORMATTED_VALUE",
                           date_time_render_option="SERIAL_NUMBER")
        if not fac:
            existing = widen(existing)
            for x in new:  # no Facility column on this tab: nothing to compare or write there
                x["values"][FAC] = ""
        p = plan(existing, new, {serial(d) for d in days}, cs)
        n = write(ws, p, fac)
        return f"{len(p['update'])} updated, {len(p['append'])} added" if n else "up to date"

    # 17 Dec: the tab's handle is kept (core/handles.py) instead of opening the sheet twice per sync; an error
    # with a kept handle opens it afresh and tries once more (a renamed / deleted tab or lost access still fails)
    return handles.run(_handle_key(client, tgt), lambda: _worksheet(client, tgt), apply)


def _handle_key(client, tgt: dict) -> tuple:
    return ("dispatch", id(client), str(tgt.get("id") or sheet_id()), int(tgt.get("gid") or tab_gid() or 0),
            str(tgt.get("tab") or tab_name()))


def sync(backend=None, lines: pd.DataFrame | None = None, m=None, today: dt.date | None = None) -> str:
    """Bring every ops tab in `targets()` up to date (last `days_back()` days + tomorrow). Never raises."""
    if config.trial_copy():          # the trial app never writes to the ops sheets
        return "skipped: trial copy"
    try:
        from core import indents, masters
        b = backend or indents.get_backend()
        client = getattr(b, "client", None)
        if client is None:
            return "skipped: no Google connection"
        today = today or config.now_ist().date()
        lines = lines if lines is not None else indents.prepare(b.read(indents.INDENT_LINES))
        m = m if m is not None else masters.load_masters()
        out = []
        for tgt in targets():
            if not str(tgt.get("id") or "").strip():
                continue
            label = (tgt.get("cities") or ["?"])[0]
            try:
                # 17 Dec: a sheet listed in `account_2_sheets` goes through the second service account (core/accounts.py)
                use = accounts.client_for(str(tgt.get("id") or sheet_id()), client)
                with tab_scope(f"Ops:{label}", "r"):    # measurement only; write() counts its own as writes
                    out.append(f"{label}: {_sync_one(use, tgt, lines, m, today)}")
            except Exception as e:  # noqa: BLE001 - one tab failing must not stop the others
                out.append(f"{label} error {type(e).__name__}: {e}")
        return "ok: " + " | ".join(out) if out else "skipped: no targets"
    except Exception as e:  # noqa: BLE001 - only a copy for the ops team; the next save tries again
        return f"error {type(e).__name__}: {e}"
