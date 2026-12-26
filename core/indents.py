"""Build, validate, submit, correct and freeze indents (spec 5.6, 5.7, 8).

Indent_Lines is append-only. The current version of an indent is the row
group with the highest `version` for that `indent_id`.

Concurrency: the id / version is computed right before writing, then the tab
is read again. If someone else wrote the same (indent_id, version) earlier,
the app removes only the rows it has just written and either retries with
the next number (new indent) or reports a conflict (correction / freeze).
"""
from __future__ import annotations

import json

import re
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from core import changelog, config, rowindex, who
from core.lots import lot_size, normalize_lot, tray_lot
from core.masters import Masters
from core.models import IndentHeader, IndentLine, IndentSnapshot, fmt_num, to_number
from core.models import clean_remark
from core.schema import (CHANGE_LOG, DRAFTS, INDENT_LINES, LOTS, PO_END, PO_FREEZE, PO_KIND, PO_REMOVED,
                         STATUS_CANCELLED, STATUS_FROZEN, STATUS_LOCKED, STATUS_SUBMITTED, TABS)
from core.sheets import SheetError, get_backend


class ConflictError(SheetError):
    """Someone else changed the indent between load and save."""


class FrozenError(SheetError):
    """The indent is frozen with a PO and cannot be changed."""


class NothingChangedError(SheetError):
    pass


class CutoffError(SheetError):
    """The edit window of the indent has closed."""


class DuplicateError(SheetError):
    """An indent already exists for this store and delivery date."""

    def __init__(self, msg: str, indent_id: str):
        super().__init__(msg)
        self.indent_id = indent_id


def _norm(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def find_duplicate(df: pd.DataFrame, header: IndentHeader, exclude_id: str = "") -> str | None:
    """The indent already placed for the same store (city + customer + store)
    and delivery date, if any. Only current versions count."""
    if df is None or df.empty or not (header.delivery_date and header.store):
        return None
    cur = current_rows(df)
    m = cur[(cur["delivery_date"].astype(str) == header.delivery_date)
            & (cur["store"].map(_norm) == _norm(header.store))
            & (cur["customer"].map(_norm) == _norm(header.customer))
            & (cur["city"].map(_norm) == _norm(header.city))
            & (cur["indent_id"] != exclude_id)]
    if not m.empty and "customer_city" in m.columns:   # 5 Dec: Zepto Mumbai and Zepto Ahmedabad are two indents
        want = _norm(config.customer_city_of(header.city, header.customer_city))
        m = m[[_norm(config.customer_city_of(c, x)) == want for c, x in zip(m["city"], m["customer_city"])]]
    if not m.empty and "facility" in m.columns and config.facility_split(header.city):   # 11 Dec: per facility
        want = _norm(config.facility_of(header.city, header.facility))
        m = m[[_norm(config.facility_of(header.city, x)) == want for x in m["facility"]]]
    if not m.empty and "status" in m.columns:    # 6 Dec (user): once its PO is frozen, a new indent may be placed
        m = m[m["status"].astype(str).str.strip() != "Frozen"]
    return None if m.empty else str(m["indent_id"].iloc[0])


def duplicate_message(indent_id: str, header: IndentHeader) -> str:
    return (f"An indent for {header.store} on {header.delivery_date} is already placed "
            f"({indent_id}). Its PO is not uploaded yet, so edit that one instead; a new indent can be placed once its PO is frozen.")


# ----------------------------------------------------------- time rules

def _ist(iso: str) -> datetime:
    dt = datetime.fromisoformat(str(iso))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=config.IST)
    return dt.astimezone(config.IST)


def cutoff_hour(customer: str = "") -> int:
    """Edit cutoff hour on the delivery day: the customer's own (secret `customer_cutoff_hours`) or
    the general `edit_cutoff_hour` (11 PM)."""
    return config.customer_cutoff_hours().get(str(customer or "").strip().casefold(),
                                              config.edit_cutoff_hour())


def edit_deadline(delivery_date: str, customer: str = "") -> datetime:
    """An indent can be edited / deleted until its cutoff hour IST on its
    DELIVERY date (`edit_cutoff_days` = 0): 11:00 PM for every customer."""
    d = date.fromisoformat(str(delivery_date)[:10]) + timedelta(days=config.edit_cutoff_days())
    return datetime(d.year, d.month, d.day, cutoff_hour(customer), tzinfo=config.IST)


def can_edit(delivery_date: str, now: datetime | None = None, customer: str = "") -> bool:
    try:
        return (now or config.now_ist()) < edit_deadline(delivery_date, customer)
    except (TypeError, ValueError):
        return False


def deadline_text(delivery_date: str, customer: str = "") -> str:
    try:
        return edit_deadline(delivery_date, customer).strftime("%d %b %Y, %I:%M %p")
    except (TypeError, ValueError):
        return ""


def delivery_bounds(keep: str | None = None) -> tuple[date, date]:
    """Allowed delivery dates: today (T) and tomorrow (T+1). When correcting an
    indent, its saved date (`keep`) stays allowed even if it has passed."""
    today = config.now_ist().date()
    # 26 Dec (user): no backdating, today .. D+2 (6-25 Dec: yesterday was allowed too; IN-798 was placed at
    # 12:49 AM for the day before). Secret `delivery_days_back` (default 0) brings past days back.
    back = int(config.get("delivery_days_back", 0) or 0)
    lo, hi = today - timedelta(days=back), today + timedelta(days=max(2, config.delivery_days_ahead()))
    if keep:
        try:
            lo = min(lo, date.fromisoformat(keep))
        except ValueError:
            pass
    return lo, hi


def default_day(days: list[str]) -> str:
    """The delivery day a new indent opens on: today, from 8 PM tomorrow (`config.next_day_from_hour`)."""
    now = config.now_ist()
    want = now.date() + timedelta(days=1 if now.hour >= config.next_day_from_hour() else 0)
    return next((x for x in days if x >= want.isoformat()), days[-1] if days else "")


def date_allowed(delivery_date: str, keep: str | None = None, customer: str = "") -> bool:
    """T or T+1, and not after that date's cutoff (11 PM). A correction
    may keep its own date (its cutoff is checked separately)."""
    if keep and delivery_date == keep:
        return True
    lo, hi = delivery_bounds()
    d = str(delivery_date)[:10]
    if not lo.isoformat() <= d <= hi.isoformat():
        return False
    # a past day inside the window (yesterday) may still get a new indent; today / later: before the cutoff
    return d < config.now_ist().date().isoformat() or can_edit(delivery_date, customer=customer)


def date_rule_text() -> str:
    lo, hi = delivery_bounds()
    base = (f"today ({lo:%d %b}) or tomorrow ({hi:%d %b})" if (hi - lo).days == 1
            else f"{lo:%d %b} to {hi:%d %b}")
    return base + f", before {config.edit_cutoff_hour() % 12 or 12}:00 " \
        + ("PM" if config.edit_cutoff_hour() >= 12 else "AM") + " on the delivery day"


def creator_of(df: pd.DataFrame, indent_id: str) -> str:
    sub = df[df["indent_id"] == indent_id]
    if sub.empty:
        return ""
    return str(sub.sort_values(["version", "_row"]).iloc[0]["submitted_by"])


def created_at(df: pd.DataFrame, indent_id: str) -> str:
    sub = df[df["indent_id"] == indent_id]
    if sub.empty:
        return ""
    return sub.sort_values(["version", "_row"]).iloc[0]["submitted_at"]


# ------------------------------------------------------------------ reading

CACHE_SECONDS = 60   # other users' changes show within a minute; your own saves clear it at once


# 17 Dec: cached reads are keyed by the tab's write version (core/sheets.py `tab_version`): a write to a tab
# (by anyone, through the app) makes the next read of THAT tab fresh; other tabs keep their copy. Changes typed
# straight into the Google Sheet still show within CACHE_SECONDS, as before.
@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False, max_entries=200)
def _cached_tab_v(tab: str, version: int) -> pd.DataFrame:
    return get_backend().read(tab)


def _cached_tab(tab: str) -> pd.DataFrame:
    from core.sheets import tab_version
    return _cached_tab_v(tab, tab_version(tab))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False, max_entries=20)
def _cached_lines_v(version: int) -> pd.DataFrame:
    return prepare(get_backend().read(INDENT_LINES))


@st.cache_resource(ttl=CACHE_SECONDS, show_spinner=False, max_entries=4)
def _city_day_v(version: int) -> dict[str, tuple[str, str]]:
    """{indent: (city, delivery date) of its last row} (26 Dec: asked once per indent, was a scan of every row)."""
    df = _cached_lines_v(version)
    return {str(i): (str(c), str(d)[:10]) for i, c, d in zip(df["indent_id"], df["city"], df["delivery_date"])}


@st.cache_resource(ttl=CACHE_SECONDS, show_spinner=False, max_entries=4)
def _item_links_v(version: int) -> dict[str, dict[str, str]]:
    from core import sheet_views
    from core.schema import PO_ITEM_MAP
    return sheet_views.item_map(_cached_tab_v(PO_ITEM_MAP, version))


def _cached_lines() -> pd.DataFrame:
    from core.sheets import tab_version
    return _cached_lines_v(tab_version(INDENT_LINES))


def read_lines(fresh: bool = False) -> pd.DataFrame:
    return prepare(get_backend().read(INDENT_LINES)) if fresh else _cached_lines()


def read_change_log() -> pd.DataFrame:
    return _cached_tab(CHANGE_LOG)


def live_pos(po: pd.DataFrame | None) -> pd.DataFrame | None:
    """PO_Freeze without the POs removed after a freeze (7 Dec): they stay in the sheet, never counted."""
    if po is None or po.empty or "kind" not in po.columns:
        return po
    return po[po["kind"].astype(str).str.strip().str.lower() != PO_REMOVED]


def read_po_freeze() -> pd.DataFrame:
    return live_pos(_cached_tab(PO_FREEZE))


def clear_cache() -> None:
    """Called after every save. 17 Dec: a save through the app already refreshes the tabs it wrote (their
    version went up), so this no longer throws away every cached tab for every user; see `refresh_all` for
    the Refresh button."""
    return None


def refresh_all() -> None:
    """Forget every cached tab (Refresh button; tests that change the files behind the app's back)."""
    _cached_tab_v.clear()
    _cached_lines_v.clear()
    _city_day_v.clear()
    _item_links_v.clear()


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df = df[df["indent_id"].astype(str).str.strip() != ""]
    df["version"] = pd.to_numeric(df["version"], errors="coerce").fillna(0).astype(int)
    for c in ("qty", "price", "amount"):
        df[c] = df[c].map(to_number)
    df["remarks"] = (df["remarks"].map(clean_remark) if "remarks" in df.columns else "")
    df["lot"] = df["lot"].map(normalize_lot)  # rows saved as "gms" read as "Pack"
    cust = df["customer"] if "customer" in df.columns else [""] * len(df)
    df["lot"] = [tray_lot(lot, n, c) for lot, n, c in zip(df["lot"], df["customer_sku_name"], cust)]  # Box -> Tray
    if "facility" not in df.columns:
        df["facility"] = ""
    df["facility"] = df["facility"].fillna("").astype(str)
    if "customer_city" not in df.columns:      # 5 Dec: blank = the indent's own city
        df["customer_city"] = ""
    df["customer_city"] = df["customer_city"].fillna("").astype(str)
    return df


def current_rows(df: pd.DataFrame, include_cancelled: bool = False) -> pd.DataFrame:
    """Only the rows of the current (highest) version of each indent.
    Cancelled (deleted) indents are left out unless asked for."""
    if df.empty:
        return df
    top = df.groupby("indent_id")["version"].transform("max")
    cur = df[df["version"] == top]
    if not include_cancelled:
        cur = cur[cur["status"] != STATUS_CANCELLED]
    return cur


def last_order(df: pd.DataFrame, city: str, customer: str, store: str, before: str) -> list[dict]:
    """21 Nov: the items (qty > 0, in order) of this store's latest indent delivered
    before `before` (ISO date), current version, not cancelled. [] if none."""
    if df is None or df.empty:
        return []
    k = lambda v: " ".join(str(v or "").split()).casefold()   # noqa: E731
    cur = current_rows(df)
    cur = cur[(cur["city"].map(k) == k(city)) & (cur["customer"].map(k) == k(customer))
              & (cur["store"].map(k) == k(store)) & (cur["delivery_date"].astype(str) < str(before))]
    if cur.empty:
        return []
    last = cur.sort_values(["delivery_date", "_row"]).iloc[-1]
    rows = cur[cur["indent_id"] == last["indent_id"]].sort_values("_row")
    out, seen = [], set()
    for r in rows.itertuples():
        name = str(r.customer_sku_name)
        if to_number(r.qty) <= 0 or k(name) in seen:
            continue
        seen.add(k(name))
        out.append({"parent_sku": str(r.parent_sku), "customer_sku_name": name,
                    "variety": str(r.variety or ""), "lot": str(r.lot or "")})
    return out


def summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per indent (current version) for the My indents table."""
    cols = ["indent_id", "version", "status", "delivery_date", "city", "customer", "store",
            "expected_time", "lines", "total_amount", "last_edited_at", "last_edited_by",
            "created_by", "created_at", "can_edit", "facility", "customer_city"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    if "customer_city" not in df.columns:
        df = df.assign(customer_city="")
    first = (df.sort_values(["indent_id", "version", "_row"])
               .groupby("indent_id").first()[["submitted_by", "submitted_at"]]
               .rename(columns={"submitted_by": "created_by", "submitted_at": "created_at"}))
    cur = current_rows(df, include_cancelled=True)
    agg = (cur.sort_values("_row").groupby("indent_id")
              .agg(version=("version", "first"), status=("status", "first"),
                   delivery_date=("delivery_date", "first"), city=("city", "first"),
                   customer=("customer", "first"), store=("store", "first"),
                   expected_time=("expected_time", "first"), facility=("facility", "first"),
                   customer_city=("customer_city", "first"),
                   lines=("customer_sku_name", "count"), total_amount=("amount", "sum"),
                   last_edited_at=("submitted_at", "first"),
                   last_edited_by=("submitted_by", "first")))
    out = agg.join(first).reset_index()
    out["total_amount"] = out["total_amount"].round(2)
    out["facility"] = [config.facility_of(c, f) for c, f in zip(out["city"], out["facility"])]
    out["can_edit"] = (pd.Series([can_edit(d, customer=c) for d, c in zip(out["delivery_date"], out["customer"])],
                                 index=out.index, dtype=bool)
                       & ~out["status"].isin([STATUS_FROZEN, STATUS_LOCKED, STATUS_CANCELLED]))
    return open_first(out[cols])


STATUS_ORDER = {STATUS_SUBMITTED: 0, STATUS_LOCKED: 0, STATUS_FROZEN: 1, STATUS_CANCELLED: 2}


def open_first(df: pd.DataFrame, then: list[str] | None = None,
               ascending: list[bool] | None = None) -> pd.DataFrame:
    """Open (Submitted) indents on top, then PO-frozen, then deleted; within
    each group by `then` (default: most recently edited first)."""
    if df is None or df.empty:
        return df
    then = then or ["last_edited_at"]
    ascending = ascending if ascending is not None else [False] * len(then)
    out = df.assign(_rank=df["status"].map(STATUS_ORDER).fillna(0))
    return out.sort_values(["_rank"] + then, ascending=[True] + ascending).drop(columns="_rank") \
              .reset_index(drop=True)


def visible_to(summ: pd.DataFrame, user) -> pd.DataFrame:
    """Indents this user may see and work on: owner all; a sales user with
    cities every indent in those cities; otherwise the ones they created."""
    if summ is None or summ.empty or getattr(user, "sees_all_cities", user.is_owner):
        return summ
    if user.cities:
        norm = lambda col: summ[col].astype(str).map(lambda v: " ".join(v.split()).casefold())  # noqa: E731
        out = summ[norm("city").isin({c.casefold() for c in user.cities})]
        if user.stores:
            out = out[norm("store").loc[out.index].isin({x.casefold() for x in user.stores})]
        return out
    if getattr(user, "is_warehouse", False):
        return summ                      # warehouse without cities: every city
    return summ[summ["created_by"].astype(str).str.lower() == user.email]


def scope_text(user) -> str:
    if getattr(user, "sees_all_cities", user.is_owner) or (getattr(user, "is_warehouse", False) and not user.cities):
        return "all indents"
    if user.cities:
        return ("indents of " + ", ".join(user.stores) if user.stores
                else "all indents in " + ", ".join(user.cities))
    return "indents you created"


def versions(df: pd.DataFrame, indent_id: str) -> pd.DataFrame:
    sub = df[df["indent_id"] == indent_id]
    if sub.empty:
        return pd.DataFrame(columns=["version", "status", "submitted_at", "submitted_by", "lines", "amount",
                                     "change_note"])
    if "change_note" not in sub.columns:
        sub = sub.assign(change_note="")
    g = (sub.sort_values("_row").groupby("version")
            .agg(status=("status", "first"), submitted_at=("submitted_at", "first"),
                 submitted_by=("submitted_by", "first"), lines=("customer_sku_name", "count"),
                 amount=("amount", "sum"), change_note=("change_note", "first")).reset_index())
    g["amount"] = g["amount"].round(2)
    return g.sort_values("version", ascending=False).reset_index(drop=True)


_SNAP_COLS = ("version", "_row", "delivery_date", "city", "customer", "store", "expected_time", "facility",
              "customer_city", "parent_sku", "customer_sku_name", "variety", "lot", "qty", "price", "remarks",
              "status", "submitted_at", "submitted_by")


def snapshot(df: pd.DataFrame, indent_id: str, version: int | None = None) -> IndentSnapshot | None:
    sub = rowindex.records(df, ("indent_id",), str, (str(indent_id),), _SNAP_COLS)
    if not sub:
        return None
    v = int(max(x["version"] for x in sub)) if version is None else int(version)
    sub = sorted((x for x in sub if x["version"] == v), key=lambda x: x["_row"])
    if not sub:
        return None
    r = sub[0]
    header = IndentHeader(delivery_date=r["delivery_date"], city=r["city"], customer=r["customer"],
                          store=r["store"], expected_time=r["expected_time"],
                          facility=str(r.get("facility", "") or ""),
                          customer_city=str(r.get("customer_city", "") or ""))
    lines = [IndentLine(parent_sku=x["parent_sku"], customer_sku_name=x["customer_sku_name"],
                        variety=x["variety"], lot=x["lot"], qty=to_number(x["qty"]),
                        price=to_number(x["price"]), remarks=clean_remark(x.get("remarks", "")))
             for x in sub if str(x["customer_sku_name"]).strip()]
    return IndentSnapshot(indent_id=indent_id, version=v, status=r["status"] or STATUS_SUBMITTED,
                          submitted_at=r["submitted_at"], submitted_by=r["submitted_by"],
                          header=header, lines=lines)


# --------------------------------------------------------------- validation

def validate(header: IndentHeader, lines: list[IndentLine], m: Masters,
             check_date: bool = False, keep_date: str | None = None,
             zero_ok: set[str] | None = None) -> list[str]:
    """zero_ok: SKU names (casefolded) already saved on the indent; their qty
    may be set to 0 (items are never removed from a saved indent)."""
    zero_ok = {n.strip().casefold() for n in (zero_ok or set())}
    errors: list[str] = []
    missing = header.missing()
    if missing:
        errors.append("Delivery details missing: " + ", ".join(missing) + ".")
    if check_date and header.delivery_date and not date_allowed(header.delivery_date, keep_date,
                                                                header.customer):
        errors.append(f"Delivery date must be {date_rule_text()}."
                      + (f" {header.customer} orders for {header.delivery_date} closed at "
                         f"{deadline_text(header.delivery_date, header.customer)}."
                         if cutoff_hour(header.customer) != config.edit_cutoff_hour() else ""))
    start, end = config.delivery_window()
    if header.expected_time and not start <= header.expected_time <= end:
        errors.append(f"Expected delivery time must be between {start} and {end}.")
    if header.city and header.customer and header.store:
        direct = config.is_direct_facility(header.facility) and header.store == header.facility
        if not direct and header.store not in m.stores_for(header.city, header.customer):
            errors.append(f"Store '{header.store}' is not mapped to {header.customer} in {header.city}.")
    if not lines:
        errors.append("Add at least one item.")
    seen: set[str] = set()
    for line in lines:
        name = line.customer_sku_name
        k = name.strip().casefold()
        # 9 Dec (user): the same SKU may be on the indent once per variety (Apple boxes in several varieties)
        dk = (k, str(line.variety or "").strip().casefold() if m.needs_variety(line.parent_sku) else "")
        if dk in seen:
            errors.append(f"'{name}'" + (f" ({line.variety})" if dk[1] else "") + " is added more than once.")
        seen.add(dk)
        valid_names = {n.casefold() for n in m.sku_names(header.city, header.customer, line.parent_sku)}
        if k not in valid_names:
            errors.append(f"'{name}' is not mapped under {line.parent_sku} for "
                          f"{header.customer} in {header.city}.")
        varieties = m.varieties_for(line.parent_sku)
        fixed = m.variety_from_name(line.parent_sku, name)
        if fixed and line.variety != fixed:
            errors.append(f"Variety for '{name}' must be {fixed} (it is in the SKU name).")
        elif varieties and line.variety not in varieties:
            errors.append(f"Choose a variety for '{name}'.")
        if line.lot not in LOTS:
            errors.append(f"Choose a lot for '{name}'.")
        if to_number(line.qty) < 0 or (to_number(line.qty) == 0 and k not in zero_ok):
            errors.append(f"Qty for '{name}' must be greater than 0." if k not in zero_ok
                          else f"Qty for '{name}' cannot be negative.")
        elif not float(to_number(line.qty)).is_integer():
            errors.append(f"Qty for '{name}' must be a whole number (no decimals).")
        if to_number(line.price) <= 0:
            errors.append(f"Price for '{name}' must be greater than 0.")
    return errors


# ------------------------------------------------------------------ writing


ID_PREFIX = "IN-"


def next_indent_id(existing_ids, city: str = "", on: date | None = None) -> str:
    """One running number for every indent, never reset by day or city:
    IN-001, IN-002, … IN-999, IN-1000 … (indents saved before this rule keep
    their old IND-yyyymmdd-CITY-nnnn numbers)."""
    nums = []
    for i in existing_ids:
        m = re.fullmatch(r"IN-(\d+)", str(i).strip())
        if m:
            nums.append(int(m.group(1)))
    return f"{ID_PREFIX}{max(nums, default=0) + 1:03d}"


def _who(user: str, creator: str) -> str:
    if not creator or user.lower() == creator.lower():
        return "same user"
    return f"other user; created by {creator}"


def _when(stamp: str) -> str:
    try:
        return _ist(stamp).strftime("%d %b %Y %H:%M")
    except ValueError:
        return stamp


def summarize_changes(changes: list[dict], limit: int = 900) -> str:
    parts = []
    for c in changes:
        t, sku, f = c["change_type"], c.get("customer_sku_name", ""), c.get("field", "")
        if t == "header_changed":
            parts.append(f"{f.replace('_', ' ')} {c['old_value']} → {c['new_value']}")
        elif t == "line_added":
            parts.append(f"added {sku}")
        elif t == "line_removed":
            parts.append(f"deleted {sku}")
        else:
            parts.append(f"{sku}: {f} {c['old_value']} → {c['new_value']}")
    text = "; ".join(parts)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def change_note(action: str, user: str, creator: str, stamp: str, detail: str = "") -> str:
    """One-cell history note written on every row of a version, e.g.
    'Edited by b@x (other user; created by a@x) on 15 Nov 2026 10:05: qty …'."""
    who = f"{action} by {user}" + ("" if action == "Created" else f" ({_who(user, creator)})")
    return f"{who} on {_when(stamp)}" + (f": {detail}" if detail else "")


def build_rows(indent_id: str, version: int, status: str, submitted_at: str, submitted_by: str,
               header: IndentHeader, lines: list[IndentLine], note: str = "",
               who_values: dict | None = None) -> list[dict]:
    rows = []
    for line in lines:
        rows.append({
            "indent_id": indent_id, "version": version, "status": status,
            "submitted_at": submitted_at, "submitted_by": submitted_by,
            **header.to_dict(),
            "parent_sku": line.parent_sku, "customer_sku_name": line.customer_sku_name,
            "variety": line.variety, "lot": line.lot, "lot_size": lot_size(line.customer_sku_name),
            "qty": to_number(line.qty), "price": to_number(line.price), "amount": line.amount,
            "change_note": note, "remarks": clean_remark(line.remarks),
            **(who_values or {}),
        })
    return rows


def _append_verified(backend, rows: list[dict], indent_id: str, version: int,
                     stamp: str, user: str) -> bool:
    """Append rows, then make sure nobody else wrote the same id+version.
    Returns False (after removing our rows) if we lost the race."""
    first, last = backend.append_dicts(INDENT_LINES, rows)
    df = prepare(backend.read(INDENT_LINES))
    same = df[(df["indent_id"] == indent_id) & (df["version"] == version)]
    earlier = same[same["_row"] < first]
    if earlier.empty:
        return True
    backend.delete_rows(INDENT_LINES, first, last)
    # The earlier rows may be our own write, repeated after a network retry.
    mine = (earlier["submitted_at"] == stamp).all() and (earlier["submitted_by"] == user).all()
    return bool(mine)


def submit_new(header: IndentHeader, lines: list[IndentLine], user: str, retro: bool = False) -> str:
    """retro=True (owner): the delivery date may be a closed day (cutoff passed)."""
    if not retro and not date_allowed(header.delivery_date, customer=header.customer):
        raise SheetError(f"The delivery date must be {date_rule_text()}.")
    backend = get_backend()
    for _ in range(3):
        df = prepare(backend.read(INDENT_LINES))
        dup = find_duplicate(df, header)
        if dup:
            raise DuplicateError(duplicate_message(dup, header), dup)
        now = config.now_ist()
        indent_id = next_indent_id(df["indent_id"], header.city, now.date())
        stamp = now.isoformat()
        rows = build_rows(indent_id, 1, STATUS_SUBMITTED, stamp, user, header, lines,
                          note=change_note("Created", user, user, stamp),
                          who_values=who.for_version(df, indent_id, user, stamp, created=True))
        if _append_verified(backend, rows, indent_id, 1, stamp, user):
            clear_cache()
            return indent_id
    clear_cache()
    raise SheetError("Could not reserve a unique indent number because others were saving at "
                     "the same moment. Your draft is safe; please press Submit again.")


def _check_editable(cur: IndentSnapshot | None, indent_id: str, base_version: int,
                    allow_locked: bool = False) -> None:
    if cur is None:
        raise SheetError(f"Indent {indent_id} was not found in the sheet.")
    if cur.status == STATUS_LOCKED and not allow_locked:
        raise FrozenError(f"{indent_id} is locked (processing started) and can no longer be changed.")
    if cur.status == STATUS_FROZEN:
        raise FrozenError(f"{indent_id} is frozen with a PO and can no longer be changed.")
    if cur.status == STATUS_CANCELLED:
        raise FrozenError(f"{indent_id} was deleted and can no longer be changed.")
    if cur.version != int(base_version):
        raise ConflictError(f"{indent_id} was changed by {cur.submitted_by} at {cur.submitted_at} "
                            f"(now version {cur.version}). Open it again from My indents and "
                            "re-apply your changes.")


LOCKED_FIELDS = ("city", "customer", "store", "delivery_date")


def submit_update(indent_id: str, base_version: int, header: IndentHeader,
                  lines: list[IndentLine], user: str, po_fix: bool = False) -> tuple[int, bool]:
    """Append version N+1 and its Change_Log rows.
    Saved indents keep their city, customer, store, delivery date and items
    (qty may go to 0). po_fix=True: a correction to match the customer's PO,
    allowed after the edit cutoff.
    Returns (new_version, change_log_saved)."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    _check_editable(cur, indent_id, base_version, allow_locked=po_fix)
    saved_date = cur.header.delivery_date
    if not po_fix and not can_edit(saved_date, customer=cur.header.customer):
        raise CutoffError(f"{indent_id} can no longer be edited: editing closed at "
                          f"{deadline_text(saved_date, cur.header.customer)} (delivery day cutoff).")
    locked = [f.replace("_", " ") for f in LOCKED_FIELDS
              if str(getattr(header, f, "")).strip() != str(getattr(cur.header, f, "")).strip()]
    if locked:
        raise SheetError(f"The {', '.join(locked)} of a saved indent cannot be changed.")
    kept = {x.customer_sku_name.strip().casefold() for x in lines}
    gone = [x.customer_sku_name for x in cur.lines if x.customer_sku_name.strip().casefold() not in kept]
    if gone:
        raise SheetError("Items cannot be removed from a saved indent; set their qty to 0 instead: "
                         + ", ".join(gone) + ".")
    if not date_allowed(header.delivery_date, keep=cur.header.delivery_date, customer=header.customer):
        raise SheetError(f"The delivery date must be {date_rule_text()}.")
    dup = find_duplicate(df, header, exclude_id=indent_id)
    if dup:
        raise DuplicateError(duplicate_message(dup, header), dup)
    changes = changelog.diff(cur.header, cur.lines, header, lines)
    if not changes:
        raise NothingChangedError("Nothing changed compared with the saved version.")
    new_v = cur.version + 1
    stamp = config.now_iso()
    creator = creator_of(df, indent_id)
    detail = ("to match PO: " if po_fix else "") + summarize_changes(changes)
    rows = build_rows(indent_id, new_v, STATUS_LOCKED if cur.status == STATUS_LOCKED else STATUS_SUBMITTED,
                      stamp, user, header, lines, note=change_note("Edited", user, creator, stamp, detail),
                      who_values=who.for_version(df, indent_id, user, stamp, edited=True))
    if not _append_verified(backend, rows, indent_id, new_v, stamp, user):
        clear_cache()
        raise ConflictError(f"Someone else saved {indent_id} at the same moment. "
                            "Open it again from My indents and re-apply your changes.")
    log_ok = True
    try:
        backend.append_dicts(CHANGE_LOG, changelog.to_rows(
            changes, indent_id=indent_id, from_version=cur.version, to_version=new_v,
            changed_by=user, changed_at=stamp))
    except SheetError:
        log_ok = False
    clear_cache()
    return new_v, log_ok


class POMismatchError(SheetError):
    def __init__(self, message: str, rows: list[dict]):
        super().__init__(message)
        self.rows = rows


def po_compare(lines: list[IndentLine], po_qty: dict) -> list[dict]:
    """One row per indent item: indent qty, PO qty, difference, match."""
    by = {str(k).strip().casefold(): v for k, v in (po_qty or {}).items()}
    out = []
    for x in lines:
        raw = by.get(x.customer_sku_name.strip().casefold())
        po = None if raw in (None, "") or (isinstance(raw, float) and raw != raw) else to_number(raw)
        ind = to_number(x.qty)
        out.append({"customer_sku_name": x.customer_sku_name, "lot": x.lot, "indent_qty": ind,
                    "po_qty": po, "diff": None if po is None else po - ind,
                    "ok": po is not None and abs(po - ind) < 1e-9})
    return out


def po_lines_text(lines: list[IndentLine]) -> str:
    return "; ".join(f"{x.customer_sku_name} = {fmt_num(x.qty)} {x.lot}" for x in lines)


def po_window(indent_id: str) -> bool:
    """This indent uses the common PO window (`config.po_window`: its city, from that city's
    `po_window_from` on; Mumbai 7 Dec, every city 10 Dec): every customer may add several POs;
    Add and freeze closes it."""
    if not str(indent_id or "").strip():
        return False
    try:
        from core.sheets import tab_version
        last = _city_day_v(tab_version(INDENT_LINES)).get(str(indent_id))
        if last is None:
            return False
        city, day = last
        return config.po_window(city) and day >= config.po_window_from(city)
    except Exception:  # noqa: BLE001 - unknown indent / no sheet: the old rules
        return False


def is_multi_po(customer: str, indent_id: str = "") -> bool:
    """Customers (Swiggy) that may send several POs for one indent; with `indent_id`, also every
    customer of an indent on the new PO window (Mumbai, 7 Dec)."""
    return str(customer or "").strip().casefold() in config.multi_po_customers() or po_window(indent_id)


def _status_row(backend, df, cur, new_status: str, user: str, action: str, detail: str) -> tuple[int, str]:
    """Append a copy of the current version with a new status (+ Change_Log row)."""
    new_v = cur.version + 1
    stamp = config.now_iso()
    rows = build_rows(cur.indent_id, new_v, new_status, stamp, user, cur.header, cur.lines,
                      note=change_note(action, user, creator_of(df, cur.indent_id), stamp, detail),
                      who_values=who.for_version(df, cur.indent_id, user, stamp))
    if not _append_verified(backend, rows, cur.indent_id, new_v, stamp, user):
        clear_cache()
        raise ConflictError(f"Someone else saved {cur.indent_id} at the same moment. Please try again.")
    try:
        backend.append_dicts(CHANGE_LOG, changelog.to_rows(
            [{"change_type": "header_changed", "customer_sku_name": "", "field": "status",
              "old_value": cur.status, "new_value": new_status}],
            indent_id=cur.indent_id, from_version=cur.version, to_version=new_v,
            changed_by=user, changed_at=stamp))
    except SheetError:
        pass
    return new_v, stamp


def _po_row(cur, version: int, kind: str, user: str, stamp: str, file_name: str = "", link: str = "",
            po_number: str = "", po_qty: dict | None = None) -> dict:
    qty = {k: float(v) for k, v in (po_qty or {}).items() if v is not None}
    return {"indent_id": cur.indent_id, "version": version, "po_file_name": file_name,
            "po_customer": cur.header.customer, "po_store": cur.header.store,
            "confirmed_by": user, "confirmed_at": stamp, "po_file_link": link,
            "po_number": po_number, "po_total_qty": sum(qty.values()),
            "po_lines": "; ".join(f"{k} = {fmt_num(v)}" for k, v in qty.items()),
            "kind": kind, "po_qty_json": json.dumps(qty, ensure_ascii=False)}


def lock(indent_id: str, base_version: int, user: str) -> int:
    """Freeze by hand (processing started): no more edits, still waiting for its PO."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    if cur is not None and cur.status == STATUS_LOCKED:
        raise FrozenError(f"{indent_id} is already locked.")
    _check_editable(cur, indent_id, base_version)
    new_v, _ = _status_row(backend, df, cur, STATUS_LOCKED, user, "Locked",
                           "frozen by hand: processing started")
    clear_cache()
    return new_v


def edit_po(indent_id: str, confirmed_at: str, po_qty: dict, po_number: str, user: str, reason: str = "") -> int:
    """2 Dec: correct an uploaded PO in place: its qty per SKU (items can be changed, added or cleared) and its
    PO number. The file and who uploaded it when stay as they were; every change goes to Change_Log as
    po_corrected (who, when, old -> new, reason). Returns the number of changes saved."""
    backend = get_backend()
    po = live_pos(backend.read(PO_FREEZE))
    hit = po[(po["indent_id"].astype(str) == str(indent_id))
             & (po["confirmed_at"].astype(str).str.strip() == str(confirmed_at).strip())
             & (po["kind"].astype(str).str.strip().str.lower() != PO_END)] if not po.empty else po
    if hit.empty:
        raise SheetError("That PO was not found any more. Reload the page and try again.")
    row = hit.iloc[-1]
    old = _qty_json(row.get("po_qty_json"))
    new = {" ".join(str(k).split()): float(v) for k, v in (po_qty or {}).items()
           if str(k).strip() and v is not None and not pd.isna(v)}
    old_no, new_no = str(row.get("po_number", "") or "").strip(), str(po_number or "").strip()
    changes = [(k, old.get(k), new.get(k)) for k in list(old) + [k for k in new if k not in old]
               if old.get(k) != new.get(k)]
    if not changes and old_no == new_no:
        return 0
    backend.update_cells(PO_FREEZE, int(row["_row"]), {
        "po_qty_json": json.dumps(new, ensure_ascii=False), "po_total_qty": sum(new.values()),
        "po_lines": "; ".join(f"{k} = {fmt_num(v)}" for k, v in new.items()), "po_number": new_no})
    stamp = config.now_iso()
    ver = row.get("version", "")
    note = f"PO {new_no or old_no or confirmed_at} corrected" + (f" · {reason.strip()}" if str(reason).strip() else "")
    log = [{"changed_at": stamp, "indent_id": indent_id, "from_version": ver, "to_version": ver, "changed_by": user,
            "change_type": "po_corrected", "customer_sku_name": k, "field": note,
            "old_value": "" if a is None else fmt_num(a), "new_value": "" if b is None else fmt_num(b)}
           for k, a, b in changes]
    if old_no != new_no:
        log.append({"changed_at": stamp, "indent_id": indent_id, "from_version": ver, "to_version": ver,
                    "changed_by": user, "change_type": "po_corrected", "customer_sku_name": "", "field": note,
                    "old_value": f"PO no {old_no}", "new_value": f"PO no {new_no}"})
    backend.append_dicts(CHANGE_LOG, log)
    clear_cache()
    who.touch_soon(backend, indent_id)
    return len(log)


def _po_hit(backend, indent_id: str, confirmed_at: str):
    """(all PO_Freeze rows of the indent that still count, the PO row saved at `confirmed_at`)."""
    po = live_pos(backend.read(PO_FREEZE))
    mine = po[po["indent_id"].astype(str) == str(indent_id)] if po is not None and not po.empty else pd.DataFrame()
    kind = mine["kind"].astype(str).str.strip().str.lower() if not mine.empty else pd.Series(dtype=str)
    hit = mine[(mine["confirmed_at"].astype(str).str.strip() == str(confirmed_at).strip()) & (kind != PO_END)] \
        if not mine.empty else mine
    if hit.empty:
        raise SheetError("That PO was not found any more. Reload the page and try again.")
    return mine, hit.iloc[-1]


def _log_po_removed(backend, indent_id: str, row, user: str, reason: str, what: str) -> None:
    no = str(row.get("po_number", "") or "").strip()
    note = f"PO {no or row.get('confirmed_at', '')} {what}" + (f" · {reason.strip()}" if str(reason).strip() else "")
    ver = row.get("version", "")
    old = _qty_json(row.get("po_qty_json"))
    rows = [{"changed_at": config.now_iso(), "indent_id": indent_id, "from_version": ver, "to_version": ver,
             "changed_by": user, "change_type": "po_removed", "customer_sku_name": k, "field": note,
             "old_value": fmt_num(v), "new_value": ""} for k, v in old.items()] or [
        {"changed_at": config.now_iso(), "indent_id": indent_id, "from_version": ver, "to_version": ver,
         "changed_by": user, "change_type": "po_removed", "customer_sku_name": "", "field": note,
         "old_value": f"PO no {no}", "new_value": ""}]
    try:
        backend.append_dicts(CHANGE_LOG, rows)
    except SheetError:
        pass


def remove_po(indent_id: str, confirmed_at: str, user: str, reason: str = "") -> bool:
    """7 Dec (user, Mumbai): a wrong PO is taken out after the freeze. Its row stays in PO_Freeze as
    `removed` (never counted) and the change log says who / when / why. When no PO is left, the End of POs
    mark goes too and the indent waits for its PO again (status Submitted). Returns True when it re-opened."""
    backend = get_backend()
    mine, row = _po_hit(backend, indent_id, confirmed_at)
    backend.update_cells(PO_FREEZE, int(row["_row"]), {"kind": PO_REMOVED})
    _log_po_removed(backend, indent_id, row, user, reason, "removed")
    kind = mine["kind"].astype(str).str.strip().str.lower()
    left = mine[(kind != PO_END) & (mine["_row"] != row["_row"])]
    reopened = False
    if left.empty:
        for r in mine[kind == PO_END].to_dict("records"):
            backend.update_cells(PO_FREEZE, int(r["_row"]), {"kind": PO_REMOVED})
        df = prepare(backend.read(INDENT_LINES))
        cur = snapshot(df, indent_id)
        if cur is not None and cur.status == STATUS_FROZEN:
            _status_row(backend, df, cur, STATUS_SUBMITTED, user, "PO removed",
                        "no PO left; waiting for the PO again" + (f" · {reason.strip()}" if reason.strip() else ""))
            reopened = True
    clear_cache()
    who.touch_soon(backend, indent_id)
    return reopened


def replace_po(indent_id: str, confirmed_at: str, po_file_name: str, user: str, po_file_link: str = "",
               po_qty: dict | None = None, po_number: str = "", reason: str = "") -> int:
    """7 Dec (user, Mumbai): a wrong PO of a frozen indent is replaced by the right one: the old row is
    kept as `removed`, the new PO is added, the indent stays as it is (Frozen). Returns the indent version."""
    backend = get_backend()
    _, row = _po_hit(backend, indent_id, confirmed_at)
    cur = snapshot(prepare(backend.read(INDENT_LINES)), indent_id)
    if cur is None:
        raise SheetError(f"Indent {indent_id} was not found in the sheet.")
    backend.append_dicts(PO_FREEZE, [_po_row(cur, cur.version, PO_KIND, user, config.now_iso(), po_file_name,
                                             po_file_link, po_number, po_qty)])
    backend.update_cells(PO_FREEZE, int(row["_row"]), {"kind": PO_REMOVED})
    _log_po_removed(backend, indent_id, row, user, reason, f"replaced by PO {po_number or po_file_name}")
    clear_cache()
    who.touch_soon(backend, indent_id)
    return cur.version


def can_add_po(customer: str, status: str, info: dict, indent_id: str = "") -> bool:
    """A multi-PO customer's indent that is already Frozen by a PO (not closed with End of POs) still takes more
    POs (30 Nov: Zepto / Zomato became multi-PO; their earlier indents were frozen by the first PO)."""
    return (is_multi_po(customer, indent_id) and status == STATUS_FROZEN and int(info.get("pos") or 0) > 0
            and not info.get("ended"))


def freeze(indent_id: str, base_version: int, po_file_name: str, user: str,
           po_file_link: str = "", po_qty: dict | None = None, po_number: str = "",
           po_has_extra: bool = False, replace: bool = False) -> tuple[int, bool]:
    """Record a customer's PO for the indent. A difference with the indent never
    blocks the upload; it is shown on the indent and in the hourly tracker.
    - Most customers: one PO, which freezes the indent (status Frozen).
    - Multi-PO customers (Swiggy): each PO is added; the indent stays open for
      more POs until End of POs (`end_pos`).
    Returns (indent version, frozen)."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    stamp = config.now_iso()
    if replace and cur is not None and cur.status == STATUS_FROZEN and not is_multi_po(cur.header.customer, indent_id):
        # owner: a wrong PO is replaced by a new upload; only the latest PO counts
        backend.append_dicts(PO_FREEZE, [_po_row(cur, cur.version, PO_KIND, user, stamp, po_file_name,
                                                 po_file_link, po_number, po_qty)])
        clear_cache()
        who.touch_soon(backend, indent_id)
        return cur.version, True
    if cur is not None and can_add_po(cur.header.customer, cur.status, po_info(read_po_freeze(), indent_id),
                                      indent_id):
        # one more PO for an indent the first PO already froze: added, the indent stays Frozen
        backend.append_dicts(PO_FREEZE, [_po_row(cur, cur.version, PO_KIND, user, stamp, po_file_name,
                                                 po_file_link, po_number, po_qty)])
        clear_cache()
        who.touch_soon(backend, indent_id)
        return cur.version, True
    _check_editable(cur, indent_id, base_version, allow_locked=True)
    extra = " (PO has items not on the indent)" if po_has_extra else ""
    if is_multi_po(cur.header.customer, indent_id):
        backend.append_dicts(PO_FREEZE, [_po_row(cur, cur.version, PO_KIND, user, stamp, po_file_name,
                                                 po_file_link, po_number, po_qty)])
        clear_cache()
        who.touch_soon(backend, indent_id)
        return cur.version, False
    new_v, stamp = _status_row(backend, df, cur, STATUS_FROZEN, user, "PO uploaded",
                               f"{po_file_name}; indent frozen{extra}")
    backend.append_dicts(PO_FREEZE, [_po_row(cur, new_v, PO_KIND, user, stamp, po_file_name,
                                             po_file_link, po_number, po_qty)])
    clear_cache()
    who.touch_soon(backend, indent_id)
    return new_v, True


def end_pos(indent_id: str, base_version: int, user: str) -> int:
    """Multi-PO customers: no more POs are coming for this indent -> freeze it."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    info = po_info(read_po_freeze(), indent_id)
    if cur is not None and can_add_po(cur.header.customer, cur.status, info, indent_id):
        # already Frozen by an earlier PO and still open for more: only close it
        backend.append_dicts(PO_FREEZE, [_po_row(cur, cur.version, PO_END, user, config.now_iso())])
        clear_cache()
        who.touch_soon(backend, indent_id)
        return cur.version
    _check_editable(cur, indent_id, base_version, allow_locked=True)
    n = info["pos"]
    new_v, stamp = _status_row(backend, df, cur, STATUS_FROZEN, user, "End of POs",
                               f"{n} PO(s) received; indent frozen")
    backend.append_dicts(PO_FREEZE, [_po_row(cur, new_v, PO_END, user, stamp)])
    clear_cache()
    who.touch_soon(backend, indent_id)
    return new_v


def _qty_json(raw) -> dict:
    try:
        d = json.loads(str(raw or "") or "{}")
        return {str(k): float(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def _po_when(stamp: str) -> str:
    """'2026-12-15T13:21:00+05:30' -> '15 Dec 1:21 PM'."""
    try:
        return datetime.fromisoformat(str(stamp)).strftime("%-d %b %-I:%M %p")
    except ValueError:
        return str(stamp or "")[:16]


def po_duplicate(po: pd.DataFrame | None, indent_id: str, po_number: str = "", file_name: str = "",
                 skip_at: str = "", same_indent: bool = True) -> str:
    """15 Dec (user): the same PO number, or the same PO file, cannot be added twice, on this indent or on
    another one. Removed POs do not count; `skip_at` = the PO being replaced. Returns the reason ('' = fine)."""
    if po is None or po.empty or "indent_id" not in po.columns:
        return ""
    no = "".join(str(po_number or "").split()).casefold()
    fn = str(file_name or "").strip()
    fn = "" if not fn or fn.casefold().startswith("no po file") else fn.casefold()
    if not no and not fn:
        return ""
    rows = live_pos(po)
    kind = rows["kind"].astype(str).str.strip().str.lower() if "kind" in rows.columns else pd.Series(
        [""] * len(rows), index=rows.index)
    rows = rows[kind != PO_END]
    for r in reversed(rows.to_dict("records")):
        if skip_at and str(r.get("confirmed_at", "")).strip() == str(skip_at).strip():
            continue
        if not same_indent and str(r.get("indent_id")) == str(indent_id):
            continue      # a one-PO customer's re-upload replaces its own PO
        r_no = "".join(str(r.get("po_number", "") or "").split()).casefold()
        r_fn = str(r.get("po_file_name", "") or "").strip().casefold()
        same_no = bool(no) and r_no == no
        same_fn = bool(fn) and r_fn == fn
        if not (same_no or same_fn):
            continue
        what = f"PO {po_number.strip()}" if same_no else f"The file {file_name.strip()}"
        where = "this indent" if str(r.get("indent_id")) == str(indent_id) else f"{r.get('indent_id')}"
        by = str(r.get("confirmed_by", "") or "").split("@")[0]
        return (f"{what} is already added on {where} ({_po_when(r.get('confirmed_at', ''))}"
                + (f" by {by}" if by else "") + "). The same PO cannot be added twice; "
                "to change it, an owner can replace or remove that PO.")
    return ""


def po_list(po: pd.DataFrame | None, indent_id: str) -> list[dict]:
    """24 Nov: every PO uploaded for one indent, oldest first: number, at, by, qty per SKU."""
    if po is None or po.empty or "indent_id" not in po.columns:
        return []
    out = []
    for r in po[po["indent_id"].astype(str) == str(indent_id)].to_dict("records"):
        if str(r.get("kind", "") or "").strip().lower() == PO_END:
            continue
        out.append({"number": str(r.get("po_number") or "").strip(), "at": str(r.get("confirmed_at") or ""),
                    "by": str(r.get("confirmed_by") or ""), "qty": _qty_json(r.get("po_qty_json"))})
    return out


def po_progress(lines: list, earlier: list[dict], this_po: dict | None = None) -> list[dict]:
    """One row per indent item (then items only on a PO): indent qty, qty on each earlier PO, this PO,
    pending = indent − all POs (negative = more than the indent)."""
    def k(s):
        return " ".join(str(s).split()).casefold()
    this = {k(a): float(b) for a, b in (this_po or {}).items()}
    pos = [{k(a): b for a, b in p["qty"].items()} for p in earlier]
    rows, seen = [], set()
    names = [(x.customer_sku_name, float(x.qty)) for x in lines]
    for p in earlier:
        names += [(a, None) for a in p["qty"]]
    names += [(a, None) for a in (this_po or {})]
    for name, ind in names:
        key = k(name)
        if key in seen:
            continue
        seen.add(key)
        got = [p.get(key) for p in pos]
        done = sum(g or 0 for g in got) + this.get(key, 0.0)
        pend = (ind or 0) - done
        rows.append({"name": name, "indent": ind, "pos": got, "this": this.get(key), "done": done, "pending": pend})
    return rows


def po_info(po: pd.DataFrame | None, indent_id: str) -> dict:
    """POs of one indent: count, End of POs pressed?, PO qty per SKU (sum of all
    POs for multi-PO customers, else the latest PO; None when no PO has qty per
    item), PO numbers."""
    out = {"pos": 0, "ended": False, "qty": None, "numbers": []}
    if po is None or po.empty or "indent_id" not in po.columns:
        return out
    rows = rowindex.records(po, ("indent_id",), str, (str(indent_id),),
                            ("kind", "po_customer", "po_number", "po_qty_json"))
    pos = [r for r in rows if str(r.get("kind", "")).strip().lower() != PO_END]
    out["ended"] = len(pos) < len(rows)
    if len(pos) > 1 and not is_multi_po(str(pos[-1].get("po_customer", "")), indent_id):
        pos = pos[-1:]                           # one-PO customers: a re-upload replaces the PO
    out["pos"] = len(pos)
    out["numbers"] = [str(r["po_number"]) for r in pos if str(r.get("po_number") or "").strip()]
    if any(str(r.get("po_qty_json", "")).strip() for r in pos):
        tot: dict[str, float] = {}
        for r in pos:
            for k, v in _qty_json(r["po_qty_json"]).items():
                tot[k] = tot.get(k, 0.0) + v
        out["qty"] = tot
    return out


def po_parts(po: pd.DataFrame | None, indent_id: str) -> list[dict]:
    """2 Dec: the POs of one indent one by one (the same POs po_info counts: every PO of a multi-PO
    customer, else the latest): [{"number", "at" (confirmed_at), "qty" {sku: qty}}], oldest first."""
    if po is None or po.empty or "indent_id" not in po.columns:
        return []
    rows = rowindex.rows(po, ("indent_id",), str, (str(indent_id),))
    kind = rows["kind"].astype(str).str.strip().str.lower() if "kind" in rows.columns else pd.Series(
        [""] * len(rows), index=rows.index)
    pos = rows[kind != PO_END]
    if len(pos) > 1 and not is_multi_po(str(pos["po_customer"].iloc[-1]) if "po_customer" in pos.columns else "",
                                        indent_id):
        pos = pos.iloc[[-1]]
    return [{"number": str(r.get("po_number", "") or "").strip(), "at": str(r.get("confirmed_at", "") or "").strip(),
             "qty": _qty_json(r.get("po_qty_json", ""))} for r in pos.to_dict("records")]


def latest_po() -> dict[str, dict]:
    """Per indent: its latest uploaded PO row, plus `_pos` (how many POs) and
    `po_number` = all PO numbers joined (multi-PO customers)."""
    try:
        po = read_po_freeze()
    except SheetError:
        return {}
    if po is None or po.empty or "indent_id" not in po.columns:
        return {}
    out: dict[str, dict] = {}
    ended: set[str] = set()
    for r in po.to_dict("records"):
        if str(r.get("kind", "") or "").strip().lower() == PO_END:
            ended.add(str(r.get("indent_id", "")))
            continue
        iid = str(r.get("indent_id", ""))
        prev = out.get(iid)
        nums = ([prev["po_number"]] if prev and prev.get("po_number") else []) + \
            ([str(r.get("po_number", "") or "").strip()] if str(r.get("po_number", "") or "").strip() else [])
        out[iid] = {**r, "_pos": (prev["_pos"] if prev else 0) + 1, "po_number": ", ".join(nums)}
    for iid in ended & set(out):
        out[iid]["_ended"] = True          # End of POs was pressed: no more POs for this indent
    return out


def _nkey(s: str) -> str:
    return " ".join(str(s or "").split()).casefold()


def _rematch(by: dict, lines: list[IndentLine], item_map: dict | None = None) -> None:
    """PO names that are not exactly an indent item (e.g. a PO saved with the
    customer's own name) are matched to a still-unmatched indent item: first by
    PO_Item_Map (a link approved by an owner, e.g. 'Avocada Jumbo (PCS) - FK - Grade A'
    = '1Pc - Avocado Jumbo - FK'), then by the same words (core.po_reader), so old
    POs compare correctly too."""
    from core import po_reader
    names = {_nkey(x.customer_sku_name): x.customer_sku_name for x in lines}
    free = [n for k, n in names.items() if k not in by]
    for k in [k for k in list(by) if k not in names]:
        target = (item_map or {}).get(k)
        if target and _nkey(target) in names and _nkey(target) not in by:
            name, v = by.pop(k)
            hit = names[_nkey(target)]
            by[_nkey(hit)] = (hit, v)
            if hit in free:
                free.remove(hit)
    for k in [k for k in list(by) if k not in names]:
        if not free:
            break
        name, v = by[k]
        hit, _ = po_reader.find_in_indent(name, free)
        if hit and _nkey(hit) not in by:
            del by[k]
            by[_nkey(hit)] = (hit, v)
            free.remove(hit)


def po_item_links() -> dict[str, dict[str, str]]:
    """PO_Item_Map per customer: {customer: {PO name/code (normalised): our SKU}}."""
    from core.schema import PO_ITEM_MAP
    from core.sheets import tab_version
    try:
        return _item_links_v(tab_version(PO_ITEM_MAP))      # shared: read it, never change it
    except Exception:  # noqa: BLE001 - no map tab yet: plain matching
        return {}


def po_vs_indent(lines: list[IndentLine], info: dict, item_map: dict | None = None,
                 customer: str = "") -> list[dict]:
    """Indent qty vs PO qty, per item (same Customer SKU Name, spaces/case ignored,
    or linked in PO_Item_Map). An indent item that is not on the PO has po_qty None
    (never shown as 0); PO-only items come last with indent_qty None.
    item_map: this customer's links; when not given, read for `customer`."""
    if info["qty"] is None:
        return []
    if item_map is None and customer:
        item_map = po_item_links().get(customer.strip().casefold(), {})
    by = {_nkey(k): (k, v) for k, v in info["qty"].items()}
    _rematch(by, lines, item_map)
    out = []
    for x in lines:
        hit = by.pop(_nkey(x.customer_sku_name), None)
        ind = to_number(x.qty)
        po = None if hit is None else hit[1]
        out.append({"customer_sku_name": x.customer_sku_name, "lot": x.lot, "indent_qty": ind,
                    "po_qty": po, "diff": (po or 0.0) - ind,
                    "ok": (po is None and abs(ind) < 1e-9) or (po is not None and abs(po - ind) < 1e-9)})
    for name, v in by.values():
        out.append({"customer_sku_name": name, "lot": "", "indent_qty": None, "po_qty": v, "diff": v,
                    "ok": abs(v) < 1e-9})
    return out


__all__ = ["find_duplicate", "DuplicateError", "edit_deadline", "can_edit", "deadline_text", "delivery_bounds", "default_day", "date_allowed", "created_at", "CutoffError", "read_lines", "current_rows", "summary", "versions", "snapshot", "validate",
           "submit_new", "submit_update", "freeze", "lock", "end_pos", "po_info", "po_vs_indent", "is_multi_po", "po_window", "can_add_po", "remove_po", "replace_po", "live_pos",
           "next_indent_id", "build_rows",
           "ConflictError", "FrozenError", "NothingChangedError", "fmt_num"]


def owner_delete_days() -> int:
    try:
        return max(0, int(config.get("owner_delete_days", 2)))
    except (TypeError, ValueError):
        return 2


def owner_can_delete(delivery_date: str) -> bool:
    """Owners may delete an indent until 2 days after its delivery date (T-2),
    even after the edit cutoff and even when a PO was uploaded."""
    try:
        d = date.fromisoformat(str(delivery_date)[:10])
    except ValueError:
        return False
    return d >= config.now_ist().date() - timedelta(days=owner_delete_days())


def cancel(indent_id: str, base_version: int, user: str, owner: bool = False) -> int:
    """'Delete' an indent: append a copy of the current version with status
    Cancelled. It disappears from production, the store/date becomes free,
    and every earlier version stays in the sheet. owner=True: allowed until
    2 days after the delivery date, also after the cutoff and after a PO."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    if owner:
        if cur is None:
            raise SheetError(f"Indent {indent_id} was not found in the sheet.")
        if cur.status == STATUS_CANCELLED:
            raise FrozenError(f"{indent_id} is already deleted.")
        if cur.version != int(base_version):
            raise ConflictError(f"{indent_id} was changed by {cur.submitted_by} meanwhile. Please try again.")
        if not owner_can_delete(cur.header.delivery_date):
            raise CutoffError(f"{indent_id} is older than {owner_delete_days()} days after its delivery "
                              "date and can no longer be deleted.")
    else:
        _check_editable(cur, indent_id, base_version)
        if not can_edit(cur.header.delivery_date, customer=cur.header.customer):
            raise CutoffError(f"{indent_id} can no longer be deleted: editing closed at "
                              f"{deadline_text(cur.header.delivery_date, cur.header.customer)}.")
    new_v = cur.version + 1
    stamp = config.now_iso()
    rows = build_rows(indent_id, new_v, STATUS_CANCELLED, stamp, user, cur.header, cur.lines,
                      note=change_note("Deleted", user, creator_of(df, indent_id), stamp,
                                       "whole indent deleted (Cancelled)"
                                       + (" by the owner; it had a PO" if cur.status == STATUS_FROZEN else "")),
                      who_values=who.for_version(df, indent_id, user, stamp))
    if not _append_verified(backend, rows, indent_id, new_v, stamp, user):
        clear_cache()
        raise ConflictError(f"Someone else saved {indent_id} at the same moment. Please try again.")
    try:
        backend.append_dicts(CHANGE_LOG, changelog.to_rows(
            [{"change_type": "header_changed", "customer_sku_name": "", "field": "status",
              "old_value": cur.status, "new_value": STATUS_CANCELLED}],
            indent_id=indent_id, from_version=cur.version, to_version=new_v,
            changed_by=user, changed_at=stamp))
    except SheetError:
        pass
    clear_cache()
    return new_v


def move_date(indent_id: str, base_version: int, new_date: str, user: str) -> int:
    """Owner: change an indent's delivery date (e.g. a retro order that was placed
    for the wrong day), ignoring the cutoff. Same status; a new version and a
    Change_Log row are written. Refused if that store already has an indent that day."""
    backend = get_backend()
    df = prepare(backend.read(INDENT_LINES))
    cur = snapshot(df, indent_id)
    if cur is None or cur.status == STATUS_CANCELLED:
        raise SheetError(f"{indent_id} was not found or is deleted.")
    if cur.version != int(base_version):
        raise ConflictError(f"{indent_id} was changed meanwhile. Please try again.")
    old = cur.header.delivery_date
    if str(new_date) == str(old):
        raise NothingChangedError("That is already the delivery date.")
    header = IndentHeader(**{**cur.header.to_dict(), "delivery_date": str(new_date)})
    dup = find_duplicate(df, header, exclude_id=indent_id)
    if dup:
        raise DuplicateError(duplicate_message(dup, header), dup)
    new_v = cur.version + 1
    stamp = config.now_iso()
    rows = build_rows(indent_id, new_v, cur.status, stamp, user, header, cur.lines,
                      note=change_note("Date moved", user, creator_of(df, indent_id), stamp,
                                       f"delivery date {old} -> {new_date} (owner)"),
                      who_values=who.for_version(df, indent_id, user, stamp, edited=True))
    if not _append_verified(backend, rows, indent_id, new_v, stamp, user):
        clear_cache()
        raise ConflictError(f"Someone else saved {indent_id} at the same moment. Please try again.")
    try:
        backend.append_dicts(CHANGE_LOG, changelog.to_rows(
            [{"change_type": "header_changed", "customer_sku_name": "", "field": "delivery_date",
              "old_value": old, "new_value": str(new_date)}],
            indent_id=indent_id, from_version=cur.version, to_version=new_v, changed_by=user, changed_at=stamp))
    except SheetError:
        pass
    clear_cache()
    return new_v


RESET_TABS = (INDENT_LINES, CHANGE_LOG, PO_FREEZE, DRAFTS)


def backup_and_clear(user: str) -> dict:
    """Start fresh: copy every indent tab to Backup_<time>_<tab>, then leave
    only the header row in Indent_Lines, Change_Log, PO_Freeze and Drafts.
    Returns {tab: rows cleared}. Numbering starts again at IN-001."""
    backend = get_backend()
    stamp = config.now_ist().strftime("%Y%m%d_%H%M")
    present = set(backend.list_tabs())
    done = {}
    for tab in RESET_TABS:
        if tab not in present:
            continue
        values = backend._get_values([tab]).get(tab, [])
        rows = max(0, len([r for r in values[1:] if any(str(c).strip() for c in r)]))
        done[tab] = rows
        if not rows:
            continue
        backend.replace_tab(f"Backup_{stamp}_{tab}", values)
        header = [str(h) for h in values[0]] if values and any(values[0]) else list(TABS[tab])
        backend.replace_tab(tab, [header])
        backend._headers[tab] = header
    clear_cache()
    return done


# ------------------------------------------------ sheet views (19 Nov)

def _with_views(fn):
    """After a successful save, rebuild the Indent_vs_PO / Indent_Changes tabs
    (in the background; never fails the save)."""
    import functools

    @functools.wraps(fn)
    def run(*a, **k):
        out = fn(*a, **k)
        try:
            from core import sheet_views
            sheet_views.refresh_soon()
        except Exception:  # noqa: BLE001 - only a view
            pass
        return out
    return run


for _name in ("submit_new", "submit_update", "freeze", "end_pos", "lock", "cancel", "move_date", "edit_po", "remove_po", "replace_po"):
    globals()[_name] = _with_views(globals()[_name])
del _name
