"""Inter-city indents (5 Dec 2026, user-approved previews).

An indent placed in one city (PTP Mumbai) can be for a customer in another city (Zepto Ahmedabad):
Create indent stores that city in Indent_Lines.customer_city. Sales never pick a facility.

- Take from: the warehouse picks, per Batching sheet line, which stock facility (R Cold / Unit 5 / Hiravati,
  `config.stock_facilities`) the stock is taken from. Lines of one indent can come from different facilities.
  Tab Take_From, last row per delivery date + city + customer + store + SKU + variety wins.
- Inter-city transfer: the supplying city sends the lines of inter-city indents, either one vehicle per
  facility, or everything moved to the hub (the city's first stock facility) and one vehicle. A vehicle never
  picks up from two facilities. Tab Transfer_Lines (one row per item; the last status per transfer wins:
  sent / cancelled).
- Receive transfer: the receiving city counts what came in (received, damaged). Tab Transfer_Receipts.
"""
from __future__ import annotations

import pandas as pd

from core import config
from core.models import to_number
from core.schema import TAKE_FROM, TRANSFER_LINES, TRANSFER_RECEIPTS

ONE_PER_FACILITY = "One vehicle per facility"
TO_HUB = "Move all to the hub, one vehicle"
MODES = (ONE_PER_FACILITY, TO_HUB)
SENT, CANCELLED = "sent", "cancelled"
CHOOSE = "Choose…"


def k(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def _t(v) -> str:
    return "" if v is None or (isinstance(v, float) and v != v) else " ".join(str(v).split())


def point(city, store, customer_city="") -> str:
    """The delivery point as the Batching sheet shows it: the store, plus '→ <customer city>' when the customer is
    in another city (a facility can serve Zepto Mumbai and Zepto Ahmedabad on the same day)."""
    cc = config.customer_city_of(city, customer_city)
    s = _t(store)
    return s if k(cc) == k(city) else f"{s} → {cc}"


def tf_key(day, city, customer, store, sku, variety="") -> tuple:
    return (str(day or "")[:10], k(city), k(customer), k(store), k(sku), k(variety))


# ---------------------------------------------------------------- Take from
def read_take_from(backend=None) -> dict[tuple, str]:
    """{tf_key: facility}; the last row of a key wins ('' = cleared)."""
    from core import store_settings
    df = store_settings._read(backend, TAKE_FROM)
    out: dict[tuple, str] = {}
    if df.empty or "take_from" not in df.columns:
        return out
    for r in df.to_dict("records"):
        out[tf_key(r.get("delivery_date"), r.get("city"), r.get("customer"), r.get("store"),
                   r.get("customer_sku_name"), r.get("variety"))] = _t(r.get("take_from"))
    return out


def take_from_rows(changes: list[dict], user: str, stamp: str) -> list[dict]:
    """Rows for the Take_From tab from edited Batching lines (dicts with delivery_date, city, customer,
    store, customer_sku_name, variety, parent_sku, take_from)."""
    rows = []
    for c in changes:
        v = _t(c.get("take_from"))
        rows.append({"saved_at": stamp, "saved_by": user, "delivery_date": str(c.get("delivery_date", ""))[:10],
                     "city": _t(c.get("city")), "customer": _t(c.get("customer")), "store": _t(c.get("store")),
                     "customer_sku_name": _t(c.get("customer_sku_name")), "variety": _t(c.get("variety")),
                     "parent_sku": _t(c.get("parent_sku")), "take_from": "" if v == CHOOSE else v})
    return rows


def save_take_from(backend, changes: list[dict], user: str) -> int:
    rows = take_from_rows(changes, user, config.now_iso())
    if rows:
        backend.append_dicts(TAKE_FROM, rows)
        _clear()
    return len(rows)


def usual_take_from(take: dict, day_isos: list[str], city: str, parent_sku: str,
                    lines: pd.DataFrame | None = None) -> str:
    """Pre-Production Actual: the facility most lines of this fruit are taken from on these delivery days
    ('' when none is set). `lines` (current indent rows) give the parent of each SKU."""
    if not take:
        return ""
    want = {str(d)[:10] for d in day_isos}
    parents = {}
    if lines is not None and not lines.empty:
        for c, cu, n, p in zip(lines["city"], lines["customer"], lines["customer_sku_name"], lines["parent_sku"]):
            parents[(k(c), k(cu), k(n))] = k(p)
    counts: dict[str, int] = {}
    for key, fac in take.items():
        if not fac or key[0] not in want or key[1] != k(city):
            continue
        if parents.get((key[1], key[2], key[4])) != k(parent_sku):
            continue
        counts[fac] = counts.get(fac, 0) + 1
    return max(counts, key=lambda f: (counts[f], f)) if counts else ""


def add_city_and_source(view: pd.DataFrame, lines: pd.DataFrame, take: dict | None, day: str = "",
                        day_col: str = "Delivery date") -> pd.DataFrame:
    """Batching view: 'Customer city' and 'Take from' after 'Delivery point', only when a city on it has
    stock facilities (Mumbai). Take from = the warehouse's pick, blank until chosen."""
    if view is None or view.empty or not any(config.stock_facilities(c) for c in view["City"].unique()):
        return view
    cc = lines["customer_city"] if "customer_city" in lines.columns else [""] * len(lines)
    known = {(k(ci), k(c), k(point(ci, s, x))): config.customer_city_of(ci, x)
             for ci, c, s, x in zip(lines["city"], lines["customer"], lines["store"], cc)}
    out = view.copy()
    cities = [known.get((k(ci), k(c), k(s))) or ci for ci, c, s in zip(out["City"], out["Customer"],
                                                                          out["Delivery point"])]
    take = take or {}
    days = out[day_col] if day_col in out.columns else [day] * len(out)
    var = out["Variety"] if "Variety" in out.columns else [""] * len(out)
    src = [take.get(tf_key(d, ci, c, s, n, v), "") if config.stock_facilities(ci) else ""
           for d, ci, c, s, n, v in zip(days, out["City"], out["Customer"], out["Delivery point"],
                                        out["Customer SKU Name"], var)]
    at = list(out.columns).index("Delivery point") + 1
    out.insert(at, "Customer city", cities)
    out.insert(at + 1, "Take from", src)
    return out


# ---------------------------------------------------------------- Transfers
def intercity_lines(lines: pd.DataFrame, city: str) -> pd.DataFrame:
    """Current indent rows of this city whose customer is in another city (qty > 0)."""
    if lines is None or lines.empty or "customer_city" not in lines.columns:
        return pd.DataFrame(columns=list(lines.columns) if lines is not None else [])
    d = lines[(lines["city"].map(k) == k(city)) & (lines["qty"].map(to_number) > 0)]
    d = d[[bool(x) and k(x) != k(ci) for x, ci in zip(d["customer_city"], d["city"])]]
    return d.copy()


def with_source(rows: pd.DataFrame, take: dict) -> pd.DataFrame:
    out = rows.copy()
    out["take_from"] = [take.get(tf_key(d, ci, c, point(ci, s, x), n, v), "") for d, ci, c, s, x, n, v in
                        zip(out["delivery_date"], out["city"], out["customer"], out["store"], out["customer_city"],
                            out["customer_sku_name"], out["variety"])]
    return out


def groups(rows: pd.DataFrame, mode: str, hub: str) -> list[tuple[str, pd.DataFrame]]:
    """[(loading facility, rows)]: one per facility, or everything at the hub. Rows without a facility are
    left out (see missing())."""
    have = rows[rows["take_from"].astype(bool)] if not rows.empty else rows
    if have.empty:
        return []
    if mode == TO_HUB:
        return [(hub, have)]
    order = {f: i for i, f in enumerate(config.stock_facilities(str(have["city"].iloc[0])))}
    return sorted(((f, part) for f, part in have.groupby("take_from", sort=False)),
                  key=lambda x: (order.get(x[0], 99), x[0]))


def missing(rows: pd.DataFrame) -> pd.DataFrame:
    return rows[~rows["take_from"].astype(bool)] if not rows.empty else rows


def read_transfers(backend=None) -> pd.DataFrame:
    """Transfer_Lines rows of the latest save of each transfer, with its status."""
    from core import store_settings
    df = store_settings._read(backend, TRANSFER_LINES)
    if df.empty or "transfer_no" not in df.columns:
        return pd.DataFrame(columns=["transfer_no", "status"])
    df = df.copy()
    df["_i"] = range(len(df))
    last = df.groupby("transfer_no")["saved_at"].transform("max")
    df = df[df["saved_at"] == last]
    return df.sort_values("_i").drop(columns=["_i"]).reset_index(drop=True)


def next_no(existing: pd.DataFrame, from_city: str) -> str:
    """TR-MUM-001, TR-MUM-002 … per supplying city."""
    code = "".join(ch for ch in k(from_city).replace("ptp", "").upper() if ch.isalpha())[:3] or "TR"
    pre = f"TR-{code}-"
    nums = [int(str(t)[len(pre):]) for t in (existing.get("transfer_no", []) if not existing.empty else [])
            if str(t).startswith(pre) and str(t)[len(pre):].isdigit()]
    return f"{pre}{(max(nums) + 1) if nums else 1:03d}"


def transfer_rows(no: str, user: str, stamp: str, *, day: str, from_city: str, facility: str, to_city: str,
                  mode: str, items: list[dict], vehicle: str, driver: str, leaves_at: str,
                  status: str = SENT) -> list[dict]:
    return [{"transfer_no": no, "saved_at": stamp, "saved_by": user, "status": status, "delivery_date": day,
             "from_city": from_city, "from_facility": facility, "to_city": to_city, "mode": mode,
             "indent_id": _t(i.get("indent_id")), "customer": _t(i.get("customer")), "store": _t(i.get("store")),
             "customer_sku_name": _t(i.get("customer_sku_name")), "lot": _t(i.get("lot")),
             "indent_qty": to_number(i.get("indent_qty")), "send_qty": to_number(i.get("send_qty")),
             "vehicle": _t(vehicle), "driver": _t(driver), "leaves_at": _t(leaves_at)} for i in items]


def save_transfer(backend, **kw) -> str:
    """Append one transfer (new number); returns the number."""
    no = next_no(read_transfers(backend), kw["from_city"])
    backend.append_dicts(TRANSFER_LINES, transfer_rows(no, stamp=config.now_iso(), **kw))
    _clear()
    return no


def cancel_transfer(backend, current: pd.DataFrame, user: str) -> None:
    """Owner: the same lines again with status cancelled (history kept)."""
    stamp = config.now_iso()
    rows = []
    for r in current.to_dict("records"):
        r = {c: r.get(c, "") for c in ("transfer_no", "delivery_date", "from_city", "from_facility", "to_city",
                                       "mode", "indent_id", "customer", "store", "customer_sku_name", "lot",
                                       "indent_qty", "send_qty", "vehicle", "driver", "leaves_at")}
        rows.append({**r, "saved_at": stamp, "saved_by": user, "status": CANCELLED})
    if rows:
        backend.append_dicts(TRANSFER_LINES, rows)
        _clear()


def sent_keys(transfers: pd.DataFrame) -> set[tuple]:
    """(indent_id, sku key) already on a transfer that is not cancelled."""
    if transfers is None or transfers.empty or "indent_id" not in transfers.columns:
        return set()
    t = transfers[transfers["status"].map(k) == SENT]
    return {(str(i), k(n)) for i, n in zip(t["indent_id"], t["customer_sku_name"])}


def read_receipts(backend=None) -> dict[tuple, dict]:
    """{(transfer_no, sku key): {received, damaged, saved_at, saved_by}}; last row wins."""
    from core import store_settings
    df = store_settings._read(backend, TRANSFER_RECEIPTS)
    out: dict[tuple, dict] = {}
    if df.empty or "transfer_no" not in df.columns:
        return out
    for r in df.to_dict("records"):
        out[(str(r.get("transfer_no")), k(r.get("customer_sku_name")))] = {
            "received": to_number(r.get("received")), "damaged": to_number(r.get("damaged")),
            "saved_at": _t(r.get("saved_at")), "saved_by": _t(r.get("saved_by"))}
    return out


def receipt_rows(no: str, to_city: str, user: str, stamp: str, items: list[dict]) -> list[dict]:
    return [{"transfer_no": no, "saved_at": stamp, "saved_by": user, "to_city": to_city,
             "customer_sku_name": _t(i.get("customer_sku_name")), "sent": to_number(i.get("sent")),
             "received": to_number(i.get("received")), "damaged": to_number(i.get("damaged"))} for i in items]


def save_receipt(backend, no: str, to_city: str, user: str, items: list[dict]) -> int:
    rows = receipt_rows(no, to_city, user, config.now_iso(), items)
    if rows:
        backend.append_dicts(TRANSFER_RECEIPTS, rows)
        _clear()
    return len(rows)


def receipt_status(sent: float, received: float, damaged: float) -> str:
    good = received - damaged
    if abs(good - sent) < 1e-9:
        return "Match"
    if good < sent:
        return f"Short {sent - good:g}"
    return f"Extra {good - sent:g}"


def _clear() -> None:
    try:
        from core import indents
        indents.clear_cache()
    except Exception:  # noqa: BLE001
        pass
