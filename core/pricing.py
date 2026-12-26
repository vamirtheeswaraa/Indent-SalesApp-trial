"""Pricing (23 Dec, user; TRIAL, Creators only): the price on each PO and the demand behind it, day by day.

Customers whose POs carry prices: Zepto, Swiggy, Zomato, Flipkart (secret `pricing_customers`).

Prices: tab **PO_Prices**, one row per PO line, append-only. Written (1) by itself when a PO file is added in the
Upload PO window (`after_po`, background, never blocks the PO), (2) from PO files added on Pricing -> PO prices
(past POs, POs uploaded on the live app), (3) typed there for a PO that had no file. A PO saved again replaces
its earlier rows (newest save wins, `latest`); a PO removed from its indent no longer counts.
Every row carries its own city / customer / date, so it stays right when the hourly live copy resets the indents.

Demand: Indent_Lines (asked) and PO_Freeze (PO qty), which already hold every past day.
Days are delivery days. No Streamlit in this file."""
from __future__ import annotations

import re
import threading

import pandas as pd

from core import config, po_reader
from core.boxes import per_lot
from core.lots import lot_size
from core.schema import PO_END, PO_PRICES, PO_REMOVED

DEFAULT_CUSTOMERS = ["Zepto", "Swiggy", "Zomato", "Flipkart"]
KEYS = ["city", "customer", "parent_sku", "item"]


# ------------------------------------------------------------------ who / what

def on() -> bool:
    """The Pricing area: on the trial app only until the user asks for it on live (secret `pricing_on`)."""
    v = config.get("pricing_on", None)
    return config.trial_copy() if v is None else str(v).strip().lower() in {"1", "true", "yes", "on"}


def can_see(user) -> bool:
    """Creators only: not Owners, Sales or Warehouse."""
    return on() and bool(getattr(user, "is_full_owner", False))


def customers() -> list[str]:
    v = config.get("pricing_customers", DEFAULT_CUSTOMERS)
    return [v] if isinstance(v, str) else [str(x) for x in (v or [])]


def tracked(customer: str) -> str:
    """'Zepto (KWPL)' -> 'Zepto'; '' when this customer's prices are not tracked."""
    words = re.findall(r"[a-z0-9]+", str(customer or "").casefold())
    return next((c for c in customers() if words and words[0] == c.casefold()), "")


def _s(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else " ".join(str(v).split())


def _n(v) -> float:
    x = pd.to_numeric(str(v).replace(",", ""), errors="coerce") if v not in (None, "") else 0.0
    return 0.0 if pd.isna(x) else float(x)


def po_key(number: str, file_name: str = "") -> str:
    """One PO, however its number was typed: 'PO-5691766' = '5691766'. No number -> the file name."""
    k = re.sub(r"[^a-z0-9]", "", str(number or "").casefold())
    k = re.sub(r"^po(?=\d)", "", k)
    return k or _s(file_name).casefold()


def base_unit(sku: str, lot: str = "") -> tuple[str, float]:
    """What the PO's price is for, to compare packs: '2PC - X' -> ('pc', 2), '250gm - X' -> ('kg', 0.25),
    '1Kg - X' -> ('kg', 1), a box / tray -> ('box', 1). Not known -> ('pack', 1)."""
    size = lot_size(sku) or ""
    text = f"{size} {lot}".casefold()
    if "box" in text or "tray" in text:
        return "box", 1.0
    if not size and str(lot).casefold() not in ("pcs", "kg"):
        return "pack", 1.0
    unit, n = per_lot(lot, size)
    if "punnet" in size.casefold() or re.fullmatch(r"\s*\d*\s*pack\s*", size.casefold() or "x"):
        return "pack", 1.0
    return ("pc" if unit == "pcs" else unit), (n or 1.0)


def line_price(x) -> float | None:
    """The unit price of a PO line; worked out from its value when the PO prints no unit price."""
    if x.unit_cost and x.unit_cost > 0:
        return round(float(x.unit_cost), 2)
    if x.value and x.value > 0 and x.qty:
        return round(float(x.value) / float(x.qty), 2)
    return None


# ------------------------------------------------------------------ PO lines -> our SKU names

def assign(lines: list, po_qty: dict, item_map: dict | None = None) -> list[str]:
    """Our SKU name of each PO line, from what the team already confirmed on the PO (`po_qty`: SKU -> qty):
    a saved link, the same words, or the same qty with a word in common. '' = left with the PO's own name."""
    links = {str(k).strip().casefold(): v for k, v in (item_map or {}).items()}
    names = [k for k, v in (po_qty or {}).items() if _n(v) > 0]
    pairs, sure = [], {}
    for i, x in enumerate(lines):
        hit = _s(links.get(x.code.strip().casefold()) or links.get(x.name.strip().casefold())).casefold()
        w1, p1 = po_reader.po_key(x.name)
        for n in names:
            w2, p2 = po_reader.our_key(n)
            share = len(w1 & w2) / max(len(w1 | w2), 1)
            same_qty = abs(_n(po_qty[n]) - float(x.qty)) < 0.01
            is_map, is_name = bool(hit) and _s(n).casefold() == hit, bool(w1) and w1 == w2 and (not p1 or not p2 or p1 == p2)
            is_own = _s(n).casefold() == _s(x.name).casefold()
            if is_map or is_name or is_own or share >= 0.5 or (same_qty and share > 0):
                pairs.append((100 * is_own + 60 * is_map + 40 * is_name + 30 * same_qty + 10 * share
                              + 5 * bool(p1 and p1 == p2), i, n))
                if is_map or is_name:
                    sure.setdefault(i, n)
    out, used = [""] * len(lines), set()
    for _, i, n in sorted(pairs, key=lambda p: (-p[0], p[1])):
        if not out[i] and n not in used:
            out[i] = n
            used.add(n)
    for i, n in sure.items():               # two PO lines of one item (they were added up)
        out[i] = out[i] or n
    return out


def rows_for(lines: list, skus: list[str], *, head: dict, info: dict, parents: list[str], by: str, at: str,
             source: str) -> list[dict]:
    """PO_Prices rows. head: delivery_date, city, customer, store, indent_id, po_number, po_file_name.
    info: {sku casefolded: {'parent_sku', 'variety', 'lot'}}. Lines without a price are left out."""
    out = []
    for x, sku in zip(lines, skus):
        price = line_price(x)
        if price is None or not x.qty or x.qty <= 0:
            continue
        i = info.get(_s(sku).casefold(), {})
        out.append({**head, "captured_at": at, "captured_by": by, "source": source, "po_item_code": x.code,
                    "po_item_name": x.name, "customer_sku_name": sku,
                    "parent_sku": i.get("parent_sku") or parent_of(sku or x.name, parents),
                    "variety": i.get("variety", ""), "lot": i.get("lot", ""), "qty": float(x.qty), "price": price,
                    "value": round(price * float(x.qty), 2)})
    return out


def parent_of(name: str, parents: list[str]) -> str:
    from core.master_add import PARENT_HINTS
    words = set(re.findall(r"[a-z]+", str(name or "").casefold()))
    words |= {w[:-3] + "y" for w in words if w.endswith("ies")} | {w[:-1] for w in words if w.endswith("s")}
    low = {p.casefold(): p for p in parents if p}
    for w, p in PARENT_HINTS.items():
        if set(w.split()) <= words and p.casefold() in low:
            return low[p.casefold()]
    norm = lambda p: {w[:-1] if w.endswith("s") else w for w in re.findall(r"[a-z]+", p.casefold())}  # noqa: E731
    hits = [p for p in parents if p and norm(p) and norm(p) <= words]
    return max(hits, key=len) if hits else ""


def sku_info(rows: pd.DataFrame, customer: str = "") -> dict[str, dict]:
    """{sku: parent / variety / lot} from the indents (this customer's when given)."""
    if rows is None or rows.empty:
        return {}
    if customer:
        rows = rows[rows["customer"].map(tracked) == (tracked(customer) or customer)]
    return {_s(r["customer_sku_name"]).casefold(): {k: _s(r.get(k)) for k in ("parent_sku", "variety", "lot")}
            for r in rows[["customer_sku_name", "parent_sku", "variety", "lot"]].drop_duplicates().to_dict("records")}


def after_po(cur, read, po_number: str, po_qty: dict, user: str, file_name: str, item_map: dict | None = None) -> None:
    """A PO file was just added to an indent: keep its prices. In the background; a failure never touches the PO."""
    try:
        cust = tracked(cur.header.customer)
        if not on() or not cust or read is None or not read.lines:
            return
        from core.sheets import get_backend
        backend, h = get_backend(), cur.header
        info = {_s(x.customer_sku_name).casefold(): {"parent_sku": x.parent_sku, "variety": x.variety, "lot": x.lot}
                for x in cur.lines}
        lines, at = list(read.lines), config.now_iso()
        head = {"delivery_date": h.delivery_date, "city": h.city, "customer": cust, "store": h.store,
                "indent_id": cur.indent_id, "po_number": _s(po_number), "po_file_name": file_name}

        def job():
            try:
                from core import indents
                parents = sorted({_s(p) for p in indents.read_lines()["parent_sku"]} - {""})
                rows = rows_for(lines, assign(lines, po_qty, item_map), head=head, info=info, parents=parents,
                                by=user, at=at, source="Upload PO")
                backend.append_dicts(PO_PRICES, rows)
            except Exception as e:  # noqa: BLE001
                print(f"[pricing] prices of {head['po_number']} not kept: {type(e).__name__}: {e}")
        if backend.mode == "local":
            job()
        else:
            threading.Thread(target=job, daemon=True).start()
    except Exception as e:  # noqa: BLE001
        print(f"[pricing] skipped: {type(e).__name__}: {e}")


# ------------------------------------------------------------------ reading

COLS = ["delivery_date", "city", "customer", "store", "indent_id", "po_number", "po_file_name", "parent_sku",
        "variety", "lot", "item", "customer_sku_name", "po_item_name", "qty", "price", "value", "source",
        "captured_at", "captured_by", "key", "unit", "per", "unit_price"]


def latest(raw: pd.DataFrame, po_all: pd.DataFrame | None = None) -> pd.DataFrame:
    """PO_Prices ready to use: the newest save of each PO, without POs that were removed from their indent."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=COLS)
    df = raw.copy()
    df["key"] = [po_key(a, b) for a, b in zip(df["po_number"], df["po_file_name"])]
    df["qty"], df["price"] = df["qty"].map(_n), df["price"].map(_n)
    df = df[(df["key"] != "") & (df["price"] > 0) & (df["qty"] > 0)]
    if df.empty:
        return pd.DataFrame(columns=COLS)
    df["captured_at"] = df["captured_at"].astype(str)
    df = df[df["captured_at"] == df.groupby(["customer", "key"])["captured_at"].transform("max")]
    if po_all is not None and not po_all.empty and "kind" in po_all.columns:
        kind = po_all["kind"].astype(str).str.strip().str.lower()
        cust = po_all["po_customer"].map(tracked)
        ks = [(c, po_key(a, b)) for c, a, b in zip(cust, po_all["po_number"], po_all["po_file_name"])]
        gone = {k for k, x in zip(ks, kind) if x == PO_REMOVED} - {k for k, x in zip(ks, kind)
                                                                 if x not in (PO_REMOVED, PO_END)}
        df = df[[(c, k) not in gone for c, k in zip(df["customer"], df["key"])]]
    df["value"] = (df["qty"] * df["price"]).round(2)
    df["item"] = [_s(a) or _s(b) for a, b in zip(df["customer_sku_name"], df["po_item_name"])]
    units = [base_unit(a, b) for a, b in zip(df["item"], df["lot"])]
    df["unit"], df["per"] = [u for u, _ in units], [n for _, n in units]
    df["unit_price"] = df["price"] / df["per"]
    df["parent_sku"] = df["parent_sku"].map(_s).replace("", "Other")
    df["delivery_date"] = df["delivery_date"].astype(str).str[:10]
    return df.reindex(columns=COLS).reset_index(drop=True)


def po_table(po: pd.DataFrame, rows: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Every PO of the tracked customers, one row each, with its indent's city / date and whether its prices are in.
    `po` = PO_Freeze without removed POs, `rows` = the indents' current rows."""
    cols = ["delivery_date", "city", "customer", "store", "indent_id", "po_number", "file", "qty", "items", "value",
            "status", "key", "qty_json", "at"]
    if po is None or po.empty or rows is None or rows.empty:
        return pd.DataFrame(columns=cols)
    from core.indents import _qty_json
    heads = rows.drop_duplicates("indent_id").set_index("indent_id")
    val = prices.groupby(["customer", "key"])["value"].sum().to_dict() if not prices.empty else {}
    out = []
    for r in po.to_dict("records"):
        cust, iid = tracked(r.get("po_customer")), _s(r.get("indent_id"))
        if not cust or _s(r.get("kind")).lower() in (PO_END, PO_REMOVED) or iid not in heads.index:
            continue
        h, f = heads.loc[iid], _s(r.get("po_file_name"))
        k, qty = po_key(r.get("po_number"), f), _qty_json(r.get("po_qty_json"))
        typed = not f or f.casefold().startswith("no po file")
        if not any(qty.values()):
            continue                                  # only 0s, typed to close the indent
        v = val.get((cust, k))
        out.append({"delivery_date": _s(h["delivery_date"])[:10], "city": _s(h["city"]), "customer": cust,
                    "store": _s(h["store"]), "indent_id": iid, "po_number": _s(r.get("po_number")),
                    "file": "" if typed else f, "qty": sum(qty.values()), "items": sum(1 for q in qty.values() if q),
                    "value": v, "status": "Prices in" if v is not None else ("Type prices" if typed else "Add file"),
                    "key": k, "qty_json": qty, "at": _s(r.get("confirmed_at"))})
    return pd.DataFrame(out, columns=cols).sort_values(["delivery_date", "at"], ascending=False, ignore_index=True)


def demand(rows: pd.DataFrame, pos: pd.DataFrame) -> pd.DataFrame:
    """Asked (indent) and PO qty per delivery day, city, customer and item, in packs and in the base unit
    (pcs / kg / boxes). A PO-only item is there with asked 0. `po_in` = that indent has a PO."""
    cols = ["delivery_date", *KEYS, "variety", "unit", "per", "asked", "po", "po_in"]
    if rows is None or rows.empty:
        return pd.DataFrame(columns=cols)
    r = rows[rows["customer"].map(tracked) != ""]
    got: dict[str, dict] = {}
    for p in pos.to_dict("records") if pos is not None else []:
        d = got.setdefault(p["indent_id"], {})
        for k, q in p["qty_json"].items():
            nm = _s(k)
            d[nm.casefold()] = (nm, d.get(nm.casefold(), (nm, 0.0))[1] + q)
    parents = sorted({_s(x) for x in r["parent_sku"]} - {""})
    out = []
    for iid, g in r.groupby("indent_id", sort=False):
        left, first = dict(got.get(iid, {})), g.iloc[0]
        base = {"delivery_date": _s(first["delivery_date"])[:10], "city": _s(first["city"]),
                "customer": tracked(first["customer"]), "po_in": iid in got}
        for x in g.to_dict("records"):
            nm = _s(x["customer_sku_name"])
            _, q = left.pop(nm.casefold(), (nm, 0.0))   # same name twice (two varieties): on the first line
            if _n(x["qty"]) or q:
                u, n = base_unit(nm, _s(x["lot"]))
                out.append({**base, "parent_sku": _s(x["parent_sku"]) or "Other", "item": nm,
                            "variety": _s(x["variety"]), "unit": u, "per": n, "asked": _n(x["qty"]), "po": q})
        for nm, q in left.values():
            if q:
                u, n = base_unit(nm)
                out.append({**base, "parent_sku": parent_of(nm, parents) or "Other", "item": nm, "variety": "",
                            "unit": u, "per": n, "asked": 0.0, "po": q})
    return pd.DataFrame(out, columns=cols)


def pick(df: pd.DataFrame, a: str, b: str, city: str = "", customer: str = "", parent: str = "") -> pd.DataFrame:
    if df.empty:
        return df
    m = (df["delivery_date"] >= a) & (df["delivery_date"] <= b)
    for col, v in (("city", city), ("customer", customer), ("parent_sku", parent)):
        if v and col in df.columns:
            m &= df[col] == v
    return df[m]


def daily(df: pd.DataFrame, by: list[str], price: str = "price", weight: float | str = "qty") -> pd.DataFrame:
    """Per `by` + day: the qty-weighted average price, the lowest and highest (POs of one day can differ), qty, value."""
    if df.empty:
        return pd.DataFrame(columns=[*by, "delivery_date", "avg", "lo", "hi", "qty", "value"])
    d = df.assign(_w=df[weight] * (df["per"] if price == "unit_price" else 1.0), _p=df[price])
    d["_v"] = d["_w"] * d["_p"]
    g = d.groupby([*by, "delivery_date"], sort=False).agg(lo=("_p", "min"), hi=("_p", "max"), qty=("_w", "sum"),
                                                          value=("_v", "sum")).reset_index()
    g["avg"] = g["value"] / g["qty"]
    return g


def moves(day: pd.DataFrame, by: list[str]) -> list[dict]:
    """One dict per `by`: its days {date: row}, the latest and the previous price and the change between them."""
    out = []
    for key, g in day.sort_values("delivery_date").groupby(by, sort=True):
        recs = g.to_dict("records")
        last, prev = recs[-1], recs[-2] if len(recs) > 1 else None
        out.append({**dict(zip(by, key if isinstance(key, tuple) else (key,))), "days": {r["delivery_date"]: r for r in recs},
                    "last": last, "prev": prev,
                    "change": round(last["avg"] - prev["avg"], 2) if prev else None,
                    "lo": min(r["lo"] for r in recs), "hi": max(r["hi"] for r in recs),
                    "qty": sum(r["qty"] for r in recs), "value": sum(r["value"] for r in recs)})
    return out
