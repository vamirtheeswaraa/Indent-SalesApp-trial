"""Pre-production actual and Batching plan (22 Nov; owners only while being tried).

Flow, per delivery date + city + customer (stores clubbed like Production by customer,
cold rooms apart):
1. Pre-production actual: the ground team picks the country of each SKU (that gives the
   counts / sizes and the box weight) and records the boxes taken out of storage at each
   count. They can come back any number of times (a "take-out round", e.g. more 90C boxes
   after grading loss). When the customer's stock is all out, they FREEZE the customer.
2. Batching plan (frozen customers only): per count, the good pieces (or kg) used from
   those boxes. The app works out what was left in the boxes (back to stock), the extra
   over the indent (allowed up to `batching_extra_pct`, default 10 %) and a status.

Tabs (append-only, created on first save): Preprod_Actual, Preprod_Freeze, Batching_Plan.
Country / spec / box kg come from the Batching_Master tab; until it has the SKU, from the
New tab (Spec-Origin + Spec-Size) and Mapping Whole (Spec-Origin, Spec-Size, Box Kgs).
The pure functions below take DataFrames so they can be tested without the sheet.
"""
from __future__ import annotations

import math
import re
import uuid

import pandas as pd

from core import config
from core.lots import lot_size
from core.models import fmt_num, to_number
from core.schema import (BATCHING_MASTER, BATCHING_PLAN, PREPROD_ACTUAL, PREPROD_FREEZE, RETURN_GRADING,
                         RETURN_USE)

ANY = "Any"
ANY_SIZE = "Any size"     # Blueberry: one tray box, no per-mm split
REASONS = ["First take-out", "More for grading loss", "Short in first take-out", "Other"]
FROZEN, OPEN, NOT_STARTED = "Frozen", "Open", "Not started"


def _c(v) -> str:
    return " ".join(str(v or "").split())


def _k(v) -> str:
    return _c(v).casefold()


def extra_limit_pct() -> float:
    """How much more than the indent may be batched (secret `batching_extra_pct`, default 10)."""
    try:
        return float(config.get("batching_extra_pct", 10))
    except (TypeError, ValueError):
        return 10.0


def max_allowed(need: float, pct: float | None = None) -> float:
    pct = extra_limit_pct() if pct is None else pct
    return math.floor(need * (1 + pct / 100) + 1e-9)


# ------------------------------------------------------------------ spec / units

def parse_spec(spec: str) -> list[str]:
    """'90, 100, 110' / '22C, 24C' / '90C | 100C' -> ['90', '100', '110'] (counts kept as plain
    numbers); sizes that are not counts stay as written: '1C, 2C, 65mm' -> ['1C', '2C', '65mm']."""
    out = []
    for part in re.split(r"[,|;/]+", str(spec or "")):
        p = _c(part)
        if not p or p == "-":
            continue
        m = re.fullmatch(r"(\d{2,3})\s*[cC]?", p)
        p = m.group(1) if m and int(m.group(1)) >= 10 else p
        if p.casefold() not in {x.casefold() for x in out}:
            out.append(p)
    return out


def is_count(spec_item: str) -> bool:
    return bool(re.fullmatch(r"\d{2,3}", str(spec_item))) and int(spec_item) >= 10


def spec_label(spec_item: str) -> str:
    return f"{spec_item}C" if is_count(spec_item) else str(spec_item)


def _box_kg(v) -> float | None:
    n = to_number(re.sub(r"[^\d.]", "", str(v or "")) or 0)
    return n or None


def _per_tray() -> float:
    """Punnets in one tray (Blueberry 12, secret `punnets_per_tray`)."""
    return float(next(iter(config.punnets_per_tray().values()), 12))


def berry_trays(sku_name: str, lot: str = "") -> float:
    """Trays in one pack of a Blueberry box / tray line ('1Box - Blueberry' -> 1); 0 for punnet packs."""
    size = lot_size(sku_name) or ""
    if "tray" in size.casefold() or "box" in size.casefold():
        nums = re.findall(r"\d+(?:\.\d+)?", size.split()[0]) if size.split() else []
        return float(nums[0]) if nums and "kg" not in size.casefold() else 1.0
    return 1.0 if str(lot or "").strip().casefold() in ("tray", "box") else 0.0


def need_unit(sku_name: str, lot: str, parent: str = "") -> tuple[str, float]:
    """What the indent qty is counted in for batching: ('pcs', pieces per pack), ('kg', kg per pack) or
    ('packs', 1) when neither is known (gram packs, boxes). Every Blueberry is ('punnets', 1): 12 a tray."""
    from core.production_calc import _kg_per_lot, _pcs_per_lot
    if _c(parent).casefold() in config.punnets_per_tray():
        tray = berry_trays(sku_name, lot)
        if tray:                       # '1Box / 1Tray - Blueberry': 1 tray = 12 punnets (user 27 Nov)
            return "punnets", tray * _per_tray()
        return "punnets", 1.0          # every Blueberry: punnets, 12 a tray at any size (user 23 Nov)
    size = lot_size(sku_name) or _c(lot)
    pcs = _pcs_per_lot(size)
    if pcs:
        return "pcs", float(pcs)
    if str(lot or "").strip().casefold() == "pcs" and not size.strip():
        return "pcs", 1.0
    kg = _kg_per_lot(size, lot)
    if kg:
        return "kg", float(kg)
    return "packs", 1.0


def box_pack(sku_name: str, lot: str = "") -> bool:
    """The pack itself is a box ('1Box - Apple …', '18Kg Box - Apple …', lot Box). 10 Dec (user, Mumbai): a tray
    pack ('1Tray - Avocado …') is a box too; Blueberry trays are handled before this (12 punnets)."""
    size = (lot_size(sku_name) or "").casefold()
    return "box" in size or "tray" in size or _c(lot).casefold() in ("box", "tray")


def box_qty_city(city) -> bool:
    """10 Dec (user, Mumbai: Bigbasket, Reliance …): box SKUs are ordered in boxes, so the estimate shows
    the indent qty as boxes (Need '15 box', ≈ 15 Box) instead of packs / kilos. Secret `box_qty_cities`
    (words of the city), default ["Mumbai"]."""
    v = config.get("box_qty_cities", ["Mumbai"])
    v = [v] if isinstance(v, str) else list(v or [])
    c = _c(city).casefold()
    return bool(c) and any(_c(w).casefold() in c for w in v if _c(w))


def per_box(spec_item: str, unit: str, box_kg: float | None) -> float | None:
    """What one box at this count / size holds, in the line's unit (None = not known)."""
    if unit == "pcs":
        return float(spec_item) if is_count(spec_item) else None
    if unit == "kg":
        return box_kg
    if unit == "punnets":
        return _per_tray()            # any size: 12 punnets a tray
    return None


# ------------------------------------------------------------------ demand

def demand(lines: pd.DataFrame, by_variety: bool = False, by_point: bool = False) -> pd.DataFrame:
    """Indent lines (current version, one date) -> one row per city + customer group + SKU name:
    city, group, customer, customer_sku_name, parent_sku, variety, qty, unit, per, need, indents.
    `by_variety` (estimates, 24 Nov): the same SKU with two varieties (WH1 Gala, WH2 Queen) -> two rows.
    `by_point` (27 Dec, user: "I don't want it clubbed"): one group per delivery point, "Amazon · LH1", "Amazon · LH2"."""
    from core.lot_summary import point_col
    from core.production_calc import customer_group
    cols = ["city", "group", "customer", "customer_sku_name", "parent_sku", "variety", "qty", "unit", "per",
            "need", "indents", "remarks"]
    if lines is None or lines.empty:
        return pd.DataFrame(columns=cols)
    df = lines.copy()
    df["qty"] = df["qty"].map(to_number)
    df = df[df["qty"] > 0]
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["group"] = [point_col(_c(c), _c(s)).replace("\n", " · ") if by_point else customer_group(c, s)
                   for c, s in zip(df["customer"], df["store"])]
    df["_name"] = df["customer_sku_name"].map(_c)
    df["_key"] = df["_name"].str.casefold()
    if by_variety and "variety" in df.columns:
        df["_key"] = df["_key"] + "|" + df["variety"].map(_c).str.casefold()
    rows = []
    for (city, group, _), g in df.groupby(["city", "group", "_key"], sort=False):
        first = g.iloc[0]
        unit, per = need_unit(first["_name"], first.get("lot", ""), first.get("parent_sku", ""))
        if unit != "punnets" and box_qty_city(city) and box_pack(first["_name"], first.get("lot", "")):
            unit, per = "box", 1.0          # 10 Dec (user): Mumbai box SKUs are counted in boxes
        qty = float(g["qty"].sum())
        rows.append({"city": _c(city), "group": group, "customer": _c(first["customer"]),
                     "customer_sku_name": first["_name"], "parent_sku": _c(first.get("parent_sku")),
                     "variety": _c(first.get("variety")), "qty": qty, "unit": unit, "per": per,
                     "need": round(qty * per, 3), "indents": ", ".join(sorted(set(g["indent_id"]))),
                     "remarks": (" | ".join(dict.fromkeys(_c(x) for x in g["remarks"]
                                                          if _c(x) and _c(x).lower() not in ("nan", "none")))
                                 if "remarks" in g.columns else "")})
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values(["city", "group", "parent_sku", "customer_sku_name"],
                           key=lambda s: s.astype(str).str.casefold()).reset_index(drop=True)


# ------------------------------------------------------------------ countries

def country_options(masters, bmaster: pd.DataFrame | None, city: str, customer: str, sku_name: str,
                    parent: str) -> dict[str, dict]:
    """{country: {'spec': [...], 'unit': 'Box'|'Tray', 'box_kg': float|None, 'source': str}}.
    1) Batching_Master rows for this SKU (city or blank city), 2) New tab rows (one per origin),
    3) Mapping Whole rows. Box kg also from Mapping Whole when the others have none."""
    trays = {p.casefold() for p in config.tray_parents()}
    unit_default = "Tray" if _k(parent) in trays else "Box"
    out: dict[str, dict] = {}

    def add(country, spec, unit, kg, source):
        country = _c(country) or ANY
        items = parse_spec(spec)
        if not items and country in out:
            return
        cur = out.get(country)
        if cur and cur["spec"]:
            if not cur["box_kg"] and kg:
                cur["box_kg"] = kg
            return
        out[country] = {"spec": items, "unit": _c(unit).title() or unit_default, "box_kg": kg, "source": source}

    def match(df, name_col="Customer SKU Name"):
        if df is None or df.empty or name_col not in df.columns:
            return pd.DataFrame()
        hit = df[(df["Customer"].map(_k) == _k(customer)) & (df[name_col].map(_k) == _k(sku_name))]
        if "City" in hit.columns and not hit.empty:
            exact = hit[hit["City"].map(_k) == _k(city)]
            hit = exact if not exact.empty else hit[hit["City"].map(_k) == ""]
        return hit

    mw_kg = {}
    sku = getattr(masters, "sku", None) if masters is not None else None
    mw = match(sku)
    for r in mw.to_dict("records") if not mw.empty else []:
        kg = _box_kg(r.get("Box-Kg"))
        if kg:
            mw_kg[_k(r.get("Spec-Origin")) or _k(ANY)] = kg

    bm = match(bmaster)
    for r in bm.to_dict("records") if not bm.empty else []:
        add(r.get("Country"), r.get("Spec"), r.get("Unit"), _box_kg(r.get("Box Kg"))
            or mw_kg.get(_k(r.get("Country"))), "Batching_Master")
    if not out:
        nb = match(getattr(masters, "prod_base", None) if masters is not None else None)
        for r in nb.to_dict("records") if not nb.empty else []:
            for origin in [o for o in re.split(r"[,/]+", str(r.get("Spec-Origin") or "")) if _c(o)] or [ANY]:
                add(origin, r.get("Spec-Size"), "", mw_kg.get(_k(origin)), "New tab")
    if not out:
        for r in mw.to_dict("records") if not mw.empty else []:
            add(r.get("Spec-Origin"), r.get("Spec-Size"), "", _box_kg(r.get("Box-Kg")), "Mapping Whole")
    if out and not any(v["box_kg"] for v in out.values()) and mw_kg:
        kg = next(iter(mw_kg.values()))
        for v in out.values():
            v["box_kg"] = kg
    return out


def suggestion(need: float, unit: str, opt: dict) -> str:
    """'90C 6 · 100C 5 Box' (all at one count), or '5 Box of 15 kg' for kg lines."""
    word = opt.get("unit") or "Box"
    if unit == "kg" and opt.get("box_kg"):
        return f"{math.ceil(need / opt['box_kg'] - 1e-9)} {word} of {fmt_num(opt['box_kg'])} kg"
    if unit == "punnets":             # any size: 12 punnets a tray
        trays = f"{math.ceil(need / _per_tray() - 1e-9)} {word}"
        sizes = ", ".join(spec_label(s) for s in opt.get("spec", []) if s != ANY_SIZE)
        return f"{trays} ({sizes})" if sizes else trays
    parts = [f"{spec_label(s)} {math.ceil(need / float(s) - 1e-9)}"
             for s in opt.get("spec", []) if unit == "pcs" and is_count(s)]
    if parts:
        return " · ".join(parts) + f" {word}"
    return ", ".join(spec_label(s) for s in opt.get("spec", [])) or "-"


# ------------------------------------------------------------------ saved data

def _norm(df: pd.DataFrame | None, cols: list[str]) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)
    df = df.copy()
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return df


def _scope(df: pd.DataFrame, day: str, city: str, group: str | None = None) -> pd.DataFrame:
    if df.empty:
        return df
    m = (df["delivery_date"].map(_c) == _c(day)) & (df["city"].map(_k) == _k(city))
    if group is not None:
        m &= df["group"].map(_k) == _k(group)
    return df[m]


def taken(actual: pd.DataFrame | None, day: str, city: str, group: str) -> dict[str, dict]:
    """{sku key: {'country': str, 'boxes': {spec: n}}} summed over every take-out round."""
    df = _scope(_norm(actual, ["delivery_date", "city", "group", "customer_sku_name", "country", "spec",
                               "boxes"]), day, city, group)
    out: dict[str, dict] = {}
    for r in df.to_dict("records"):
        n = to_number(r.get("boxes"))
        if not n:
            continue
        d = out.setdefault(_k(r["customer_sku_name"]), {"country": _c(r.get("country")), "boxes": {}})
        if not d["country"]:
            d["country"] = _c(r.get("country"))
        s = _c(r.get("spec"))
        d["boxes"][s] = d["boxes"].get(s, 0) + n
    return out


def rounds(actual: pd.DataFrame | None, day: str, city: str, group: str) -> pd.DataFrame:
    """Take-out history: one row per round (time, by, reason, what)."""
    df = _scope(_norm(actual, ["round_id", "saved_at", "saved_by", "delivery_date", "city", "group",
                               "customer_sku_name", "spec", "boxes", "reason"]), day, city, group)
    cols = ["Round", "Saved", "By", "Reason", "Boxes taken out"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for i, (_, g) in enumerate(df.groupby("round_id", sort=False), start=1):
        what = {}
        for r in g.to_dict("records"):
            what.setdefault(_c(r["customer_sku_name"]), []).append(
                f"{spec_label(_c(r['spec']))} {fmt_num(to_number(r['boxes']))}")
        first = g.iloc[0]
        out.append({"Round": i, "Saved": _c(first["saved_at"])[11:16] or _c(first["saved_at"]),
                    "By": _c(first["saved_by"]), "Reason": _c(first["reason"]),
                    "Boxes taken out": " · ".join(f"{k}: {', '.join(v)}" for k, v in what.items())})
    return pd.DataFrame(out, columns=cols)


def freeze_state(freeze: pd.DataFrame | None, day: str, city: str, group: str) -> tuple[bool, str, str]:
    """(frozen, at, by) - the last freeze / unfreeze row wins."""
    df = _scope(_norm(freeze, ["delivery_date", "city", "group", "action", "at", "by"]), day, city, group)
    if df.empty:
        return False, "", ""
    last = df.iloc[-1]
    return _k(last["action"]) == "freeze", _c(last["at"]), _c(last["by"])


def used_saved(plan: pd.DataFrame | None, day: str, city: str, group: str) -> dict[tuple[str, str], float]:
    """{(sku key, spec): used} - the last saved value per SKU + spec."""
    df = _scope(_norm(plan, ["delivery_date", "city", "group", "customer_sku_name", "spec", "used"]),
                day, city, group)
    out = {}
    for r in df.to_dict("records"):
        if _c(r["spec"]) != ITEM:
            out[(_k(r["customer_sku_name"]), _c(r["spec"]))] = to_number(r.get("used"))
    return out


ITEM = "_item"     # Batching_Plan row that carries one item's GT Qty and Dump (spec column)


def item_saved(plan: pd.DataFrame | None, day: str, city: str, group: str) -> dict[str, tuple]:
    """{sku key: (gt_qty, dump, mt_grade, sample)} - the last saved values per item (None = not entered)."""
    df = _scope(_norm(plan, ["delivery_date", "city", "group", "customer_sku_name", "spec", "gt_qty", "dump",
                             "mt_grade", "sample"]), day, city, group)
    out = {}
    for r in df.to_dict("records"):
        if _c(r["spec"]) == ITEM:
            vals = [_c(r.get(c)) for c in ("gt_qty", "dump", "mt_grade", "sample")]
            out[_k(r["customer_sku_name"])] = tuple(to_number(v) if v else None for v in vals)
    return out


def back_to_box(left: float | None, gt: float | None, dump: float | None, mt: float | None = None,
                sample: float | None = None) -> float | None:
    """Left over = taken out - used; MT Grade, GT Qty, Dump and Sample come off it; the rest goes back to the box.
    None when the left over is not known (sizes that are not counts, no box kg)."""
    if left is None:
        return None
    return round(left - (gt or 0) - (dump or 0) - (mt or 0) - (sample or 0), 3)


# ------------------------------------------------------------------ statuses

def actual_status(need: float, hold: float | None, boxes: float) -> str:
    if not boxes:
        return NOT_STARTED
    if hold is None:
        return "Taken"            # holding not known (no count / box kg): just taken
    return "Enough" if hold + 1e-9 >= need else "Not enough"


def batch_status(need: float, used: float, any_entry: bool, pct: float | None = None) -> str:
    if not any_entry:
        return "Pending"
    if used > max_allowed(need, pct) + 1e-9:
        return "Over limit"
    return "Covered" if used + 1e-9 >= need else "Short"


# ------------------------------------------------------------------ writing

def _read(tab: str) -> pd.DataFrame:
    from core import store_settings
    return store_settings._read(None, tab)


def read_all() -> dict[str, pd.DataFrame]:
    return {t: _read(t) for t in (BATCHING_MASTER, PREPROD_ACTUAL, PREPROD_FREEZE, BATCHING_PLAN, RETURN_GRADING,
                                  RETURN_USE)}


def save_round(backend, day: str, city: str, group: str, entries: list[dict], reason: str, user: str) -> int:
    """entries: [{customer_sku_name, parent_sku, country, spec, boxes}] (boxes > 0 only are saved)."""
    rid, stamp = uuid.uuid4().hex[:10], config.now_iso()
    rows = [{"round_id": rid, "saved_at": stamp, "saved_by": user, "delivery_date": day, "city": city,
             "group": group, "customer_sku_name": e["customer_sku_name"], "parent_sku": e.get("parent_sku", ""),
             "country": e.get("country", ""), "spec": e["spec"], "boxes": e["boxes"], "reason": reason}
            for e in entries if to_number(e.get("boxes")) > 0]
    if rows:
        backend.append_dicts(PREPROD_ACTUAL, rows)
        _clear()
    return len(rows)


def set_frozen(backend, day: str, city: str, group: str, frozen: bool, user: str) -> None:
    backend.append_dicts(PREPROD_FREEZE, [{"delivery_date": day, "city": city, "group": group,
                                           "action": "freeze" if frozen else "unfreeze",
                                           "at": config.now_iso(), "by": user}])
    _clear()


def save_plan(backend, day: str, city: str, group: str, rows: list[dict], user: str) -> int:
    """rows: [{customer_sku_name, country, spec, boxes, used, unit}]."""
    stamp = config.now_iso()
    out = [{"saved_at": stamp, "saved_by": user, "delivery_date": day, "city": city, "group": group, **r}
           for r in rows]
    if out:
        backend.append_dicts(BATCHING_PLAN, out)
        _clear()
    return len(out)


def _clear() -> None:
    from core import indents
    try:
        indents.clear_cache()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ estimate (new sheet)

_CNT_UNIT = r"(counts?|cnt|ct|c|mm|m)"
_SEG_FULL = re.compile(rf"^\s*(\d+(?:\.\d+)?)\s*{_CNT_UNIT}?\s*\.?\s*$", re.I)      # '30', '30 count', '16mm'
_SEG_HEAD = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(counts?|cnt|ct|c|mm)\b", re.I)     # '26C - 160 g ++'


def spec_part(remark) -> list[tuple[str, str]]:
    """10 Dec (user, Bangalore): the spec is typed first, then '/' and the free remark ('30 count / shiny',
    '24 C /26C - 160 g'). The leading '/' parts that are a count or size -> [(number, unit)]; [] when the
    remark does not start with one. Words after the spec are never read as counts."""
    out: list[tuple[str, str]] = []
    for seg in str(remark or "").split("/"):
        m = _SEG_FULL.match(seg) or _SEG_HEAD.match(seg)
        if not m:
            break
        out.append((m.group(1), (m.group(2) or "").lower()))
    return out


def spec_text(remark) -> str:
    """The spec typed at the start of a remark, written our way: '30 count / shiny' -> '30C', '24 C /26C' ->
    '24C, 26C', '16 MM' -> '16mm'. '' when the remark does not start with a spec."""
    out = []
    for n, u in spec_part(remark):
        label = f"{n}C" if u in ("c", "ct", "cnt", "count", "counts") else f"{n}mm" if u == "mm" \
            else f"{n}{u.upper()}"
        if label not in out:
            out.append(label)
    return ", ".join(out)


def spec_first_city(city) -> bool:
    """Cities that type 'spec / remark' (secret `remark_spec_first_cities`, default Bangalore)."""
    try:
        words = config.get("remark_spec_first_cities", ["Bangalore"]) or []
    except Exception:  # noqa: BLE001
        words = ["Bangalore"]
    words = [words] if isinstance(words, str) else list(words)
    return any(str(w).strip().casefold() in str(city).casefold() for w in words if str(w).strip())


def typed_counts(remark, spec_first: bool = False, parent: str = "") -> list[str]:
    """6 Dec (user): the numbers typed on the indent line ('120/125', '16 C', '33/36') = the counts / sizes
    the customer wants that day. Weights ('200 g', '1 kg'), percentages and quantities ('240 Box', '10 trays')
    are not counts. spec_first (10 Dec, Bangalore): when the remark starts with a spec ('30 count / ...'),
    only that spec is read."""
    if spec_first:
        lead = list(dict.fromkeys(n for n, _ in spec_part(remark)))
        if lead:
            return lead
    from core import spec_read
    got = spec_read.read(remark, spec_read.mapped_counts(parent) if parent else None, parent).counts
    return [n for n in got if 8 <= float(n) <= 400]


def typed_city(city) -> bool:
    """7 Dec (user): cities where the count typed on the indent line is THE count to send, for kg and punnet
    lines too. 7 Dec night (user): Bangalore as well, so every city now (secret `remark_optional_cities`,
    default none, can leave a city out). A line with nothing typed keeps its mapped spec."""
    try:
        optional = config.get("remark_optional_cities", []) or []
    except Exception:  # noqa: BLE001
        optional = []
    optional = [optional] if isinstance(optional, str) else list(optional)
    return not any(str(w).strip().casefold() in str(city).casefold() for w in optional if str(w).strip())


REMARK_MUST = ["Chennai"]              # 12 Dec (user): cities where the spec / remark is always a must


def _list(key: str, default) -> list:
    try:
        v = config.get(key, default)
    except Exception:  # noqa: BLE001
        v = default
    v = default if v is None else v
    return [v] if isinstance(v, str) else list(v)


REMARK_FROM: dict = {}                 # {city word: 'YYYY-MM-DD'}: a must only from that delivery date on
REMARK_FREE: list = []                 # 24 Dec (user): every city types it, Bangalore too (it was free from 9 Dec)


def remark_must(city, delivery_date="") -> bool:
    """Is the remark (Cux expected quality / variety / spec) a must on this indent? Every city, Bangalore too
    (24 Dec, user), except the cities of secret `remark_not_required_cities` (default none) and of
    `remark_optional_cities`. A city in secret `remark_required_from` ({city word: 'YYYY-MM-DD'},
    default none) is a must from that delivery date on."""
    c = str(city).casefold()
    if any(str(w).strip().casefold() in c for w in _list("remark_required_cities", REMARK_MUST) if str(w).strip()):
        return True       # 12 Dec (user): Chennai always types the spec, whatever the other settings say
    if not typed_city(city):
        return False
    try:
        start = config.get("remark_required_from", REMARK_FROM) or {}
        free = config.get("remark_not_required_cities", REMARK_FREE) or []
    except Exception:  # noqa: BLE001
        start, free = REMARK_FROM, REMARK_FREE
    for word, day in dict(start).items():
        if str(word).strip() and str(word).strip().casefold() in c:
            return str(delivery_date or "")[:10] >= str(day)[:10]
    free = [free] if isinstance(free, str) else list(free)
    return not any(str(w).strip().casefold() in c for w in free if str(w).strip())


def with_remark(opts: dict, remark, unit: str = "", strict: bool = False, spec_first: bool = False,
                parent: str = "") -> dict:
    """The country options narrowed to the counts typed on the indent line. A typed count the mapping does
    not have is still used as typed ('120' -> 120C), so a box estimate can always be given."""
    want = typed_counts(remark, spec_first, parent)
    if not want or (unit in ("kg", "punnets") and not strict):
        return opts
    out = {}
    for k, o in (opts or {}).items():
        keep = [x for x in o.get("spec", []) if re.sub(r"[^\d.]", "", str(x)) in want]
        if keep:
            out[k] = {**o, "spec": keep}
    if out:
        return out
    typed = list(want)      # counts are kept as plain numbers here ('24'); spec_label shows 24C
    if opts:
        return {k: {**o, "spec": typed} for k, o in opts.items()}
    return {ANY: {"spec": typed}}


MM_PIECES = {"mandarin": {55: 97, 60: 89, 65: 71}}      # 7 Dec (user): pieces in a box by size in mm (China)


def pack_kg_of(sku_name) -> float | None:
    """7 Dec (user): the weight of one pack from the SKU name ('250gm - ...' -> 0.25, '1Kg - ...' -> 1)."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(kg|gms?|grams?|g)\b", str(sku_name or ""), flags=re.I)
    if not m:
        return None
    n = float(m.group(1))
    return n if m.group(2).lower() == "kg" else n / 1000


def mm_pieces(parent, spec_item) -> float | None:
    """Pieces in a box for a size in mm, where the team has given it (Mandarin)."""
    try:
        size = int(float(re.sub(r"[^\d.]", "", str(spec_item)) or 0))
    except ValueError:
        return None
    return MM_PIECES.get(_c(parent).casefold(), {}).get(size)


def box_range(need: float, unit: str, opts: dict[str, dict], parent: str = "",
              pack_kg: float | None = None) -> str:
    """Rough boxes over every allowed country / count: '≈ 14–17 Box', '≈ 10 Tray', '-' when not known.
    Blueberry-style punnets: punnets ÷ punnets per tray."""
    if unit == "punnets" or (_c(parent).casefold() in config.punnets_per_tray() and unit != "kg"):
        return f"≈ {math.ceil(need / _per_tray() - 1e-9)} Tray"     # every Blueberry punnet, 12 a tray
    if unit == "box":                       # 10 Dec: ordered in boxes -> the boxes are the qty
        return f"≈ {math.ceil(need - 1e-9)} Box"
    if unit == "packs" and pack_kg:          # 7 Dec (user): gram packs -> kilos -> boxes of the box weight
        need, unit = need * pack_kg, "kg"
    vals, word = [], "Box"
    for o in opts.values():
        word = o.get("unit") or word
        if unit == "kg":
            if o.get("box_kg"):
                vals.append(math.ceil(need / o["box_kg"] - 1e-9))
            continue
        for s in o.get("spec", []):
            pb = per_box(s, unit, o.get("box_kg")) or (mm_pieces(parent, s) if unit == "pcs" else None)
            if pb:
                vals.append(math.ceil(need / pb - 1e-9))
    if not vals:
        return "-"
    lo, hi = min(vals), max(vals)
    return f"≈ {lo} {word}" if lo == hi else f"≈ {lo}–{hi} {word}"


def estimate_rows(dem: pd.DataFrame, opts_for) -> list[tuple[str, pd.DataFrame]]:
    """One table per city + customer group: Parent SKU, Customer SKU Name, Need, Countries,
    Counts allowed, Box kg, ≈ Boxes. `opts_for(row)` gives that SKU's country options."""
    out = []
    for (city, group), g in dem.groupby(["city", "group"], sort=False):
        rows = []
        for r in g.to_dict("records"):
            o = with_remark(opts_for(r), r.get("remarks", ""), r["unit"], typed_city(city), spec_first_city(city),
                            r["parent_sku"])     # 6 Dec: typed counts win
            specs = list(dict.fromkeys(spec_label(s) for v in o.values() for s in v.get("spec", [])))
            kgs = sorted({v["box_kg"] for v in o.values() if v.get("box_kg")})
            rows.append({"Parent SKU": r["parent_sku"], "Customer SKU Name": r["customer_sku_name"],
                         "Indent qty": fmt_num(r["qty"]),
                         "Need": f"{fmt_num(r['need'])} {r['unit']}",
                         "Countries": ", ".join(dict.fromkeys(v.get("country") or k for k, v in o.items()
                                                              if k != ANY)) or "-",
                         "Counts allowed": ", ".join(specs) or "-",
                         "Box kg": ", ".join(fmt_num(k) for k in kgs) or "-",
                         "≈ Boxes": box_range(r["need"], r["unit"], o, r["parent_sku"],
                                              pack_kg_of(r["customer_sku_name"]))})
        out.append((f"{group} · {city}", pd.DataFrame(rows)))
    return out


# ------------------------------------------------------------------ consolidated estimate (24 Nov)

NO_VARIETY = "Variety not chosen"


def _split_counts(need: float, spec: list[str]) -> dict[str, float]:
    """The pieces of one SKU shared evenly over its allowed counts: {count: pcs}."""
    counts = [s for s in spec if is_count(s)]
    return {c: need / len(counts) for c in counts} if counts else {}


def consolidated(dem: pd.DataFrame, opts_for, needs_variety) -> list[tuple[str, str, pd.DataFrame]]:
    """All customers clubbed, no customer names: (city, fruit, table) with one row per variety ·
    box: Need, SKUs · customers, Counts, ≈ Boxes (range: every piece at the biggest count .. at the
    smallest allowed count, like Estimate (new sheet)). A SKU uses its first country option. Lines whose
    variety is still not chosen are kept apart ('Variety not chosen')."""
    groups: dict[tuple, dict] = {}
    for r in dem.to_dict("records"):
        parent, unit, need = _c(r["parent_sku"]), r["unit"], float(r["need"] or 0)
        if needs_variety(parent) and not _c(r.get("variety")):
            key, opt = (r["city"], parent, NO_VARIETY, None, unit), {}
        else:
            o = with_remark(opts_for(r), r.get("remarks", ""), unit, typed_city(r["city"]), spec_first_city(r["city"]),
                            parent)
            label, opt = next(iter(o.items())) if o else (ANY, {})
            if label == ANY:
                opt = {}
            grade = _c(opt.get("grade")) or _c(r.get("variety")) or parent
            if "shimla" in _c(r["customer_sku_name"]).casefold():     # 7 Dec (user): Shimla apple = India
                grade = "India"
            key = (r["city"], parent, grade, opt.get("box_kg"), unit)
        g = groups.setdefault(key, {"need": 0.0, "lo": 0.0, "hi": 0.0, "known": True, "skus": set(),
                                    "cust": set(), "word": opt.get("unit") or "Box", "spec": []})
        g["need"] += need
        g["skus"].add(_c(r["customer_sku_name"]).casefold())
        g["cust"].add(r["group"])
        for sp in opt.get("spec", []):
            if sp not in g["spec"]:
                g["spec"].append(sp)
        if unit == "punnets" or (parent.casefold() in config.punnets_per_tray() and unit != "kg"):
            g["word"] = "Tray"
            g["lo"] += need / _per_tray()
            g["hi"] += need / _per_tray()
            continue
        if unit == "box":                          # 10 Dec: ordered in boxes
            g["word"] = "Box"
            g["lo"] += need
            g["hi"] += need
            continue
        pk = pack_kg_of(r["customer_sku_name"]) if unit == "packs" else None
        if pk and opt.get("box_kg"):               # 7 Dec (user): gram packs: kilos / box kg
            g["lo"] += need * pk / float(opt["box_kg"])
            g["hi"] += need * pk / float(opt["box_kg"])
            continue
        per = [pb for pb in ((per_box(sp, unit, opt.get("box_kg")) or (mm_pieces(parent, sp) if unit == "pcs" else None))
                             for sp in opt.get("spec", [])) if pb]
        if unit == "kg" and opt.get("box_kg") and not per:
            per = [float(opt["box_kg"])]
        if not per:
            g["known"] = False
            continue
        g["lo"] += need / max(per)
        g["hi"] += need / min(per)
    tables: dict[tuple, list] = {}
    for (city, parent, grade, kg, unit), g in groups.items():
        word, no_var = g["word"], grade == NO_VARIETY
        lo, hi = math.ceil(g["lo"] - 1e-9), math.ceil(g["hi"] - 1e-9)
        if no_var or not g["known"] or g["hi"] == 0:
            boxes = "Pick the variety on the indent" if no_var else "-"
            lo = hi = 0
        else:
            boxes = f"≈ {lo} {word}" if lo == hi else f"≈ {lo}–{hi} {word}"
        box = "-" if no_var else (f"{fmt_num(_per_tray())} punnets" if word == "Tray" and not kg
                                  else f"{fmt_num(kg)} kg {word.lower()}" if kg else word)
        tables.setdefault((city, parent), []).append({
            "Variety": grade, "Box": box,
            "Need": f"{fmt_num(round(g['need'], 2))} {unit}",
            "SKUs · customers": f"{len(g['skus'])} · {len(g['cust'])}",
            "Counts": ", ".join(spec_label(sp) for sp in sorted(
                (x for x in g["spec"] if x != ANY_SIZE),
                key=lambda x: (float(re.sub(r"[^\d.]", "", x) or 1e9), x))) or "-",
            "≈ Boxes": boxes, "_lo": lo, "_hi": hi, "_last": no_var})
    out = []
    for (city, parent), rows in sorted(tables.items(), key=lambda x: (x[0][0], x[0][1].casefold())):
        df = pd.DataFrame(rows).sort_values(["_last", "Variety"]).drop(columns=["_last"])
        out.append((city, parent, df.reset_index(drop=True)))
    return out
