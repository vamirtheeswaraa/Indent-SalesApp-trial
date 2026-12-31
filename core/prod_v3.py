"""New trial of Pre-Production Actual + Production Detail Process (25 Dec, user: "a new trial, don't change the old").

Built from the v3 test page of 21 Dec. Own tabs (PreProd_V3, Process_V3): the old pages, the production tabs and
the Production Summary never read them.

Lines (Pre-Production Actual, new):
  * Unused Vendor Lot: boxes, origin, variety, spec, brand, box kg, pcs/box. Full boxes that come back untouched
    are typed later on the saved line (returned_boxes); net boxes = boxes - returned.
  * Returns / MT Ready Leftover: only the customer pack and how many (no origin / spec / boxes). A kg pack can be
    counted by Customer Packs (packs x kg) or Vendor Lots (lots x lot kg).

Processing (Production Detail Process, new), one card per line:
  * Returns: back to MT same pack (auto = what is left), converted to other packs, GT, Dump. Counted in the pack's
    unit (pcs / kg / punnets).
  * MT Ready Leftover: same pack, GT, Dump.
  * Vendor lot: MT by customer pack (kg), back to vendor lot (boxes + kg), GT (kg + pcs), Dump (kg + pcs).
  Sum check: never over 102 %; Submit needs 95 %, and a comment below 100 %.
"""
from __future__ import annotations

import json
import math
import re
import uuid

import pandas as pd

from core import config
from core.schema import PREPROD_V3, PROCESS_V3

VENDOR, RETURNS, LEFTOVER = "Unused Vendor Lot", "Returns", "MT Ready Leftover"
TYPES = [VENDOR, LEFTOVER, RETURNS]          # 25 Dec (user): Unused Vendor Lot, MT Ready Leftover, Returns
SHORT = {RETURNS: "Returns", LEFTOVER: "MT Leftover", VENDOR: "Vendor lot"}
HIGH, LOW, MIN_SUBMIT = 1.02, 0.97, 0.95
UNIT_WORD = {"pcs": "pcs", "kg": "kg", "punnet": "punnets", "pack": "packs", "box": "boxes"}


def _t(v) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return " ".join(str(v).split())


def num(v) -> float:
    try:
        n = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0
    return n if n == n and not math.isinf(n) else 0.0


# ---- packs ---------------------------------------------------------------------------------------------------
def pack_info(pack) -> tuple[str, float]:
    """('pcs', 2) for 2PC, ('kg', 0.25) for 250gm, ('kg', 1) for 1Kg, ('box', 0) for any box ('1Box',
    '14.5 Kg Box'), ('punnet', 1) for a punnet, ('pack', 1) for anything else (e.g. '200-250gm': counted in packs)."""
    p = _t(pack)
    if re.fullmatch(r"1 tray", p, flags=re.I):         # 25 Dec: Blueberry's tray = 12 punnets (punnet fruit only)
        return "punnet", float(max(config_punnets(), 1))
    if re.search(r"\b(box|tray)(es|s)?\b|(box|tray)$", p, flags=re.I):      # a tray is a box too
        return "box", 0.0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(pc|pcs|piece|pieces)", p, flags=re.I)
    if m:
        return "pcs", float(m.group(1))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*kgs?", p, flags=re.I)
    if m:
        return "kg", float(m.group(1))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(g|gm|gms|gram|grams)", p, flags=re.I)
    if m:
        return "kg", float(m.group(1)) / 1000
    if re.search(r"punnet", p, flags=re.I):
        return "punnet", 1.0
    return "pack", 1.0


def _order(p: str):
    u, q = pack_info(p)
    return ({"pcs": 0, "kg": 1, "punnet": 2, "pack": 2, "box": 3}[u], q, p.casefold())


def sort_packs(packs) -> list[str]:
    return sorted(dict.fromkeys(p for p in packs if _t(p)), key=_order)


def config_punnets() -> int:
    from core import config
    return max(config.punnets_per_tray().values() or [12])


def punnet_fruit(parent) -> bool:
    from core import config
    return _t(parent).casefold() in config.punnets_per_tray()


# 25 Dec (user): the customer lots each fruit really uses, as in the production sheets ("Manual" tabs, Cux Lot +
# unit; full-box weights left out). A fruit listed here gets only these; others fall back to its SKU names.
CUSTOMER_LOTS = {
    "Apple": ["1PC", "2PC", "3PC", "4PC", "5PC", "6PC", "500gm", "750gm", "1Kg"],
    "Avocado": ["1PC", "2PC", "5PC", "4Kg"],
    "Dragon Fruit": ["1PC"], "Grapefruit": ["1PC"], "Lemon": ["1PC"], "Pear": ["2PC"],
    "Grapes": ["200gm", "250gm"], "Longan": ["100gm", "110gm", "200gm", "250gm"], "Litchi": ["200gm", "250gm"],
    "Kiwi": ["1PC", "2PC", "3PC", "6PC"],
    "Mandarin": ["1PC", "2PC", "3PC", "250gm", "500gm"],
    "Orange": ["1PC", "2PC", "4PC"],
    "Plum": ["250gm", "500gm"],
}
_LOT_ALIASES = {"avocados": "avocado", "dragon": "dragon fruit", "dragonfruit": "dragon fruit",
                "grape fruit": "grapefruit", "lichi": "litchi"}


def customer_lots(parent) -> list[str]:
    from core import config
    table = config.get("customer_lots", CUSTOMER_LOTS)
    try:
        table = {str(k).strip().casefold(): list(v) for k, v in dict(table).items()}
    except (TypeError, ValueError):
        return []
    key = _t(parent).casefold()
    return [str(x) for x in table.get(_LOT_ALIASES.get(key, key)) or []]


def box_pack(parent) -> str:
    """25 Dec (user): Avocado and Blueberry come in trays, every other fruit in boxes."""
    from core import config
    return "1Tray" if _t(parent).casefold() in {x.casefold() for x in config.tray_parents()} else "1Box"


def customer_packs(sku: pd.DataFrame, city: str, parent: str) -> list[str]:
    """The customer packs of a fruit in a city: the lot of each of its SKU names (2PC, 1Kg, 250gm, 1 Punnet)."""
    from core import lots
    from core.processed import pack_label
    if punnet_fruit(parent):        # 25 Dec (user): Blueberry is only 1 Punnet or 1 Tray (12 punnets)
        return ["1 Punnet", "1 Tray"]
    fixed = customer_lots(parent)
    if fixed:
        return sort_packs(fixed)
    if sku is None or sku.empty or "Parent SKU" not in sku.columns:
        return []
    d = sku[(sku["City"].astype(str) == city)
            & (sku["Parent SKU"].astype(str).str.strip().str.casefold() == _t(parent).casefold())]
    col = next((c for c in ("Customer SKU Name", "customer_sku_name") if c in d.columns), None)
    if col is None:
        return []
    out = []
    for name in d[col].astype(str):
        lab = re.sub(r"\s+(?=(g|gm|gms|kg)\b)", "", pack_label(lots.lot_size(name)), flags=re.I)
        # 25 Dec (user): a weight range (200-250gm) is not a customer lot
        if lab and pack_info(lab)[0] != "box" and not re.search(r"\d\s*(-|to)\s*\d", lab, re.I):
            out.append(lab)
    return sort_packs(out)


def sold_in_pieces(parent: str) -> bool:
    """Is the fruit packed in PC packs? Then a vendor lot needs its pieces per box (26 Dec)."""
    return any(pack_info(p)[0] == "pcs" for p in customer_lots(parent))


ORIGIN_PCS = {"mandarin": {"china": 100}}       # 26 Dec (user): a China Mandarin box is 100 pieces, any mm size


def origin_pcs(parent, origin) -> int | None:
    """Pieces in one vendor box when the size does not say it, by fruit + origin (secret `origin_pcs_per_box`
    {fruit: {origin: n}}). Origins the user has not given a number for stay typed by hand."""
    from core.prod_actual import pkey
    try:
        table = {pkey(f): {_t(o).casefold(): int(n) for o, n in dict(v).items()}
                 for f, v in dict(config.get("origin_pcs_per_box", ORIGIN_PCS) or {}).items()}
    except (TypeError, ValueError):
        table = ORIGIN_PCS
    n = table.get(pkey(parent), {}).get(_t(origin).casefold())
    return n if n and n > 0 else None


def _fill_pcs(df: pd.DataFrame) -> pd.DataFrame:
    """Vendor lots saved without Pcs/box read with their origin's number (nothing is written)."""
    if df.empty or not {"stock_type", "parent_sku", "origin", "pcs_per_box"} <= set(df.columns):
        return df
    df = df.copy()
    df["pcs_per_box"] = [p if num(p) or _t(s) != VENDOR else (str(origin_pcs(f, o) or "") or p) for p, s, f, o in
                         zip(df["pcs_per_box"], df["stock_type"], df["parent_sku"], df["origin"])]
    return df


def box_unit(parent) -> str:
    """25 Dec (user): a customer pack that is a whole box / tray: Avocado trays are counted in pieces, boxes in kg."""
    return "pcs" if box_pack(parent) == "1Tray" else "kg"


def box_per(r: dict) -> float:
    return num(r.get("pcs_per_box")) if box_unit(r.get("parent_sku")) == "pcs" else num(r.get("box_kg"))


def line_base(r: dict) -> tuple[float, str]:
    """(how much came back / was left over, unit) of a Returns / Leftover line."""
    u, q = pack_info(r.get("cux_pack"))
    if u == "box":                                   # 25 Dec: the customer's pack is the box / tray itself
        return num(r.get("cux_packs")) * box_per(r), box_unit(r.get("parent_sku"))
    if _t(r.get("count_by")) == "vendor_lots":      # 25 Dec (user): any pack can be counted in vendor lots
        if u == "kg":
            return num(r.get("boxes_moved")) * num(r.get("box_kg")), "kg"
        return num(r.get("boxes_moved")) * num(r.get("pcs_per_box")), u if u != "box" else "pack"
    return num(r.get("cux_packs")) * (q or 1), u if u != "box" else "pack"


def net_boxes(r: dict) -> float:
    return max(0.0, num(r.get("boxes_moved")) - num(r.get("returned_boxes")))


def errors(e: dict, facilities: list[str] | None = None, points: list[str] | None = None) -> list[str]:
    """What is still to fill before Add. points = the customer's delivery points to pick from (none = not asked)."""
    miss = []
    if facilities and not _t(e.get("facility")):
        miss.append("Dispatch Facility")
    if not _t(e.get("parent_sku")):
        miss.append("Fruit")
    if _t(e.get("stock_type")) == VENDOR:
        if not num(e.get("boxes_moved")):
            miss.append("Number of boxes")
        if not _t(e.get("origin")):
            miss.append("Origin")
        if not _t(e.get("size")):
            miss.append("Spec size")
        if not num(e.get("box_kg")):
            miss.append("Box kg")
        from core.processed import PIECE_ONLY
        from core.prod_actual import pkey
        if pkey(e.get("parent_sku")) in PIECE_ONLY and not num(e.get("pcs_per_box")):
            miss.append("Pcs/box")
    else:
        if _t(e.get("stock_type")) == RETURNS and not _t(e.get("customer")):
            miss.append("Customer name")           # 28 Dec (user)
        elif _t(e.get("stock_type")) == RETURNS and not _t(e.get("customer_point")) and points:
            miss.append("Customer delivery point")
        if not _t(e.get("cux_pack")):
            miss.append("Customer pack")
        elif pack_info(e.get("cux_pack"))[0] == "box":
            if not num(e.get("cux_packs")):
                miss.append("No. of boxes / trays")
            if not box_per(e):
                miss.append("Pcs per tray" if box_unit(e.get("parent_sku")) == "pcs" else "Kg per box")
        elif _t(e.get("count_by")) == "vendor_lots":
            if not num(e.get("boxes_moved")):
                miss.append("No. of vendor lots")
            if pack_info(e.get("cux_pack"))[0] == "kg":
                if not num(e.get("box_kg")):
                    miss.append("Vendor lot kg")
            elif not num(e.get("pcs_per_box")):
                miss.append("Per vendor lot")
        elif not num(e.get("cux_packs")):
            miss.append("No. of customer packs")
    if not _t(e.get("executive")):
        miss.append("Executive name")
    if not _t(e.get("table_no")):
        miss.append("Table number")
    return miss


def cust_label(r: dict) -> str:
    """'Zepto - Nelamangala' / 'Zomato · BLR7': customer and delivery point, the name only once."""
    c, p = _t(r.get("customer")), _t(r.get("customer_point"))
    if not p:
        return c
    same = "".join(ch for ch in c.casefold() if ch.isalnum())
    return p if same and "".join(ch for ch in p.casefold() if ch.isalnum()).startswith(same) else f"{c} · {p}"


def describe(r: dict) -> str:
    """'Apple · NZ · Fuji · 90C · 10 boxes' / 'Mandarin · 5PC · 40 packs = 200 pcs'."""
    fruit = _t(r.get("parent_sku"))
    if _t(r.get("stock_type")) == VENDOR:
        bits = [fruit, _t(r.get("origin")), _t(r.get("variety")), _t(r.get("size")), _t(r.get("brand")),
                f"{num(r.get('boxes_moved')):g} boxes"]
        return " · ".join(b for b in bits if b)
    base, u = line_base(r)
    if _t(r.get("count_by")) == "vendor_lots":
        per = (f"{num(r.get('box_kg')):g} kg" if pack_info(r.get("cux_pack"))[0] == "kg"
               else f"{num(r.get('pcs_per_box')):g} {UNIT_WORD[u]}")
        q = f"{num(r.get('boxes_moved')):g} vendor lots × {per}"
    else:
        q = f"{num(r.get('cux_packs')):g} packs"
    return f"{fruit} · {_t(r.get('cux_pack'))} · {q} = {base:,.4g} {UNIT_WORD[u]}"


# ---- storage -------------------------------------------------------------------------------------------------
def _backend(backend=None):
    if backend is not None:
        return backend
    from core.sheets import get_backend
    return get_backend()


def read_lines(backend=None, deleted: bool = False) -> pd.DataFrame:
    """The saved lines; deleted ones only when asked for (the "Auto Returns" tab keeps them)."""
    from core import store_settings
    df = store_settings._read(backend, PREPROD_V3)
    if df is None or df.empty or "entry_id" not in df.columns:
        return pd.DataFrame(columns=["entry_id"])
    df = df.drop_duplicates("entry_id", keep="last")
    if "deleted" in df.columns and not deleted:
        df = df[df["deleted"].astype(str).str.strip().str.lower() != "yes"]
    return _fill_pcs(df)


def day_lines(df: pd.DataFrame, day: str, city: str, facility: str = "") -> list[dict]:
    if df is None or df.empty or "production_date" not in df.columns:
        return []
    d = df[(df["production_date"].astype(str).str[:10] == day) & (df["city"].astype(str) == city)]
    if facility:
        d = d[d["facility"].astype(str) == facility]
    return d.to_dict("records")


def add_line(backend, entry: dict, user: str) -> dict:
    row = {**{k: "" for k in ("origin", "variety", "brand", "size", "box_kg", "pcs_per_box", "boxes_moved",
                              "returned_boxes", "cux_pack", "cux_packs", "count_by")},
           **entry, "entry_id": uuid.uuid4().hex[:10], "saved_at": config.now_iso(), "saved_by": user,
           "deleted": ""}
    _backend(backend).append_dicts(PREPROD_V3, [row])
    _clear()
    _publish(backend, {_t(row.get("city"))})
    return row


def change_lines(backend, changes: dict[str, dict], user: str) -> int:
    """Correct saved lines (returned boxes, executive, table, delete) found by entry_id."""
    if not changes:
        return 0
    b = _backend(backend)
    b._header(PREPROD_V3)
    values = b.read_values(PREPROD_V3)
    if not values:
        return 0
    head = [str(h).strip().casefold() for h in values[0]]
    col = head.index("entry_id") if "entry_id" in head else 0
    stamp = {"changed_at": config.now_iso(), "changed_by": user}      # 26 Dec: who corrected / deleted it
    n = 0
    for row_no, r in enumerate(values[1:], start=2):
        eid = str(r[col]).strip() if len(r) > col else ""
        if eid in changes:
            b.update_cells(PREPROD_V3, row_no, {**changes[eid], **stamp})
            n += 1
    _clear()
    _publish(b, None)
    return n


def read_process(backend=None) -> pd.DataFrame:
    from core import store_settings
    return store_settings._read(backend, PROCESS_V3)


def latest(df: pd.DataFrame) -> dict[str, dict]:
    """{entry_id: {'status', 'comment', 'detail', 'saved_at', 'saved_by'}} from the newest save of each line."""
    if df is None or df.empty or "entry_id" not in df.columns:
        return {}
    out = {}
    for r in df.drop_duplicates("entry_id", keep="last").to_dict("records"):
        try:
            det = json.loads(str(r.get("detail") or "{}"))
        except ValueError:
            det = {}
        out[_t(r.get("entry_id"))] = {"status": _t(r.get("status")) or "draft", "comment": _t(r.get("comment")),
                                      "detail": det if isinstance(det, dict) else {},
                                      "saved_at": _t(r.get("saved_at")), "saved_by": _t(r.get("saved_by"))}
    return out


def process_who(df: pd.DataFrame) -> dict[str, list[tuple[str, str]]]:
    """{entry_id: [(saved_at, saved_by) of every Production Detail save, oldest first]}."""
    out: dict[str, list[tuple[str, str]]] = {}
    if df is None or df.empty or "entry_id" not in df.columns:
        return out
    for r in df[["entry_id", "saved_at", "saved_by"]].astype(str).itertuples(index=False):
        out.setdefault(_t(r[0]), []).append((_t(r[1]), _t(r[2])))
    return {k: sorted(v) for k, v in out.items()}


def stamp_text(at, by) -> tuple[str, str]:
    """('Vinay KN', '28 Dec, 10:05 AM') from a saved time and e-mail; ('', '') when there is none."""
    from core import who
    if not _t(at)[:1].isdigit():
        return "", ""
    try:
        t = pd.Timestamp(_t(at))
        t = t.tz_convert("Asia/Kolkata") if t.tzinfo else t
        when = t.strftime("%d %b, %I:%M %p")
    except (TypeError, ValueError):
        when = _t(at)[:16]
    return who.name_of(_t(by)) if _t(by) else "", when


def save_process(backend, line: dict, detail: dict, comment: str, status: str, user: str) -> None:
    _backend(backend).append_dicts(PROCESS_V3, [{
        "save_id": uuid.uuid4().hex[:10], "saved_at": config.now_iso(), "saved_by": user,
        "production_date": _t(line.get("production_date"))[:10], "city": _t(line.get("city")),
        "entry_id": _t(line.get("entry_id")), "stock_type": _t(line.get("stock_type")), "status": status,
        "comment": _t(comment), "detail": json.dumps(detail, separators=(",", ":"))}])
    _clear()
    _publish(backend, {_t(line.get("city"))})


def _publish(backend, cities) -> None:
    """25 Dec (user): a save here also refreshes Production_Tracking_2 and the city's production tabs
    ("Auto" / "Auto New", "Auto Returns"; live only), in the background, at most once a minute."""
    try:
        from core import processed2 as p2
        p2.publish_soon(_backend(backend), cities)
    except Exception:  # noqa: BLE001
        pass


def _clear() -> None:
    try:
        from core import indents
        indents.clear_cache()
    except Exception:  # noqa: BLE001
        pass


# ---- maths ---------------------------------------------------------------------------------------------------
def conv_amount(c: dict) -> float:
    """One converted row in the return's unit: packs x pack size, or boxes x per box."""
    if not _t(c.get("pack")):
        return 0.0
    u, q = pack_info(c.get("pack"))
    v = num(c.get("n"))
    return v * num(c.get("per")) if u == "box" else v * (q or 1)


def calc_pack(line: dict, d: dict) -> dict:
    """Returns / MT Leftover. d = {'same': packs or None (None = auto: what is left), 'conv': [...], 'gt', 'dump'}.
    Everything is in the pack's unit (pcs / kg / punnets)."""
    base, u = line_base(line)
    q = pack_info(line.get("cux_pack"))[1] or 1
    if pack_info(line.get("cux_pack"))[0] == "box":
        q = box_per(line) or 1
    conv = sum(conv_amount(c) for c in d.get("conv") or []) if _t(line.get("stock_type")) == RETURNS else 0.0
    gt, dump = num(d.get("gt")), num(d.get("dump"))
    typed = d.get("same") not in (None, "")
    same_packs = num(d.get("same")) if typed else 0.0      # 25 Dec (user): typed only, no auto fill
    same = same_packs * q
    out = same + conv + gt + dump
    entered = typed or conv or gt or dump
    return {"unit": u, "base": base, "same": same, "same_packs": same_packs, "auto": False, "conv": conv,
            "gt": gt, "dump": dump, "out": out if entered else 0.0,
            "sum": (out / base if base else None) if entered else None,
            "eff": ((same + conv) / base if base else None) if entered else None}


def mt_kg(line: dict, pack: str, v) -> float | None:
    """Kg in v customer packs from a vendor lot; None when pieces can't be weighed (no Pcs/box)."""
    u, q = pack_info(pack)
    a, pcs, v = num(line.get("box_kg")), num(line.get("pcs_per_box")), num(v)
    if u == "box":
        return v * a
    if u == "kg":
        return v * q
    per = a / pcs if a and pcs else 0.0
    if not per:
        return None
    return v * q * per


def calc_vendor(line: dict, d: dict) -> dict:
    """Vendor lot. d = {'rows': [{'pack', 'n'}], 'left_box', 'left_kg', 'left_pcs', 'gt_box', 'gt_kg', 'gt_pcs',
    'dump_kg', 'dump_pcs'}. 28 Dec (user): back to vendor lot and GT are each boxes + kg + pcs. 'back' = '' | 'all'
    (everything went back: nothing used, no percentages) | 'over' (more went back than was taken)."""
    a, pcs = num(line.get("box_kg")), num(line.get("pcs_per_box"))
    net = net_boxes(line)
    used = net * a
    per = a / pcs if a and pcs else 0.0
    mt = sum(mt_kg(line, r.get("pack"), r.get("n")) or 0.0 for r in d.get("rows") or [] if _t(r.get("pack")))
    left = num(d.get("left_box")) * a + num(d.get("left_kg")) + num(d.get("left_pcs")) * per
    gt = num(d.get("gt_box")) * a + num(d.get("gt_kg")) + num(d.get("gt_pcs")) * per
    dump = num(d.get("dump_kg")) + num(d.get("dump_pcs")) * per
    base = used - left
    back = ""
    if left > 0 and abs(base) < 0.005:
        base, back = 0.0, "all"
    elif left > 0 and base < 0:
        back = "over"
    out = mt + gt + dump
    return {"unit": "kg", "back": back, "net": net, "used": used, "left": left, "base": base, "mt": mt, "gt": gt, "dump": dump,
            "out": out, "sum": out / base if base > 0 and out else None, "eff": mt / base if base > 0 and out else None}


def calc(line: dict, d: dict) -> dict:
    return calc_vendor(line, d) if _t(line.get("stock_type")) == VENDOR else calc_pack(line, d)


def state(c: dict) -> str:
    """'empty' | 'low' | 'ok' | 'over'."""
    if c.get("sum") is None or not c.get("out"):
        return "empty"
    if c["sum"] > HIGH + 1e-9:
        return "over"
    return "ok" if c["sum"] >= LOW else "low"


def submit_block(c: dict, comment: str, line: dict | None = None) -> str:
    """'' when the line can be submitted, else why not."""
    if line is not None and _t(line.get("stock_type")) == VENDOR and c.get("used", 1) <= 0:
        return ""                                    # every box went back full: nothing to process
    if c.get("back") == "over":
        return "MT Left over is more than what was taken."
    if c.get("back") == "all":                       # 28 Dec (user): the whole lot back in its boxes is a fine entry
        return "Everything is MT Left over, so MT, GT and Dump must be 0." if c["out"] > 0 else ""
    s = state(c)
    if s == "empty":
        return "Enter the numbers first."
    if s == "over":
        return f"Can't submit: {round(c['sum'] * 100)}%. It can't be more than 102%."
    if c["sum"] < MIN_SUBMIT - 1e-9:
        return f"Submit needs at least 95% (now {round(c['sum'] * 100)}%). Save still works."
    if round(c["sum"] * 100) < 100 and not _t(comment):
        return f"Below 100% ({round(c['sum'] * 100)}%): add a comment to submit."
    return ""


def pct(v) -> str:
    return "–" if v is None else f"{v * 100:.1f}%"


# ---- 25 Dec (user): the new pages feed Production Summary and the production "Auto" tabs --------------------
def _vendor_as_old(r: dict) -> dict:
    """A vendor-lot line in the shape of a Production_Actual row (net boxes = taken - returned untouched)."""
    return {"entry_id": f"v3-{_t(r.get('entry_id'))}", "saved_at": _t(r.get("saved_at")),
            "saved_by": _t(r.get("saved_by")), "production_date": _t(r.get("production_date"))[:10],
            "city": _t(r.get("city")), "parent_sku": _t(r.get("parent_sku")), "origin": _t(r.get("origin")),
            "variety": _t(r.get("variety")), "brand": _t(r.get("brand")), "size": _t(r.get("size")),
            "box_kg": _t(r.get("box_kg")), "pcs_per_box": _t(r.get("pcs_per_box")),
            "table_no": _t(r.get("table_no")), "boxes_moved": f"{net_boxes(r):g}", "stock_type": VENDOR,
            "executive": _t(r.get("executive")), "taken_from": _t(r.get("facility")), "lot_no": "", "loose_pcs": "",
            "changed_at": _t(r.get("changed_at")), "changed_by": _t(r.get("changed_by"))}


def _process_as_old(r: dict, saved: dict) -> list[dict]:
    """The newest Production Detail save of a vendor lot as a Processed_Table snapshot (mt rows + table row)."""
    from core import processed2 as p2
    old = _vendor_as_old(r)
    d = saved.get("detail") or {}
    base = {"save_id": f"v3-{_t(r.get('entry_id'))}", "saved_at": saved.get("saved_at") or "",
            "saved_by": saved.get("saved_by") or "", "production_date": old["production_date"], "city": old["city"],
            "item_key": p2.item_key(old), "table_no": old["table_no"], "parent_sku": old["parent_sku"],
            "variety": old["variety"], "size": old["size"], "origin": old["origin"], "brand": old["brand"],
            "status": "submitted" if saved.get("status") == "submitted" else "draft", "executive": old["executive"]}
    out = []
    for ln in d.get("rows") or []:
        pack, n = _t(ln.get("pack")), num(ln.get("n"))
        if not pack or not n:
            continue
        unit = p2.lot_unit(pack)
        if unit in ("PC", "Pack") and pack_info(pack)[0] != "punnet" and "tray" not in pack.lower():
            out.append({**base, "kind": "mt", "cux_lot": pack, "mt_packs": n, "mt_loose_kg": 0.0})
        else:
            out.append({**base, "kind": "mt", "cux_lot": pack, "mt_packs": 0.0,
                        "mt_loose_kg": mt_kg(r, pack, n) or 0.0})
    out.append({**base, "kind": "table", "cux_lot": "",
                **{f: num(d.get(f)) for f in ("left_box", "left_kg", "left_pcs", "gt_box", "gt_kg", "gt_pcs",
                                              "dump_kg", "dump_pcs")},
                "comment": saved.get("comment") or ""})
    return out


def as_old(backend=None, lots: pd.DataFrame | None = None, saved: pd.DataFrame | None = None):
    """(lots, saved) of the old pages with the new pages' vendor lots added in the same shape, so Production
    Summary, Production_Tracking_2 and the city "Auto" tabs read both. Returns / MT Leftover are left out (they
    go to the separate "Auto Returns" tab). Never raises: on an error the old data comes back unchanged."""
    from core import processed2 as p2
    from core import prod_actual as pa
    b = _backend(backend)
    lots = pa.read(b) if lots is None else lots
    saved = p2.read(b) if saved is None else saved
    try:
        lines = read_lines(b)
        if lines.empty or "stock_type" not in lines.columns:
            return lots, saved
        vend = lines[lines["stock_type"].astype(str) == VENDOR].to_dict("records")
        if not vend:
            return lots, saved
        proc = latest(read_process(b))
        new_lots = pd.DataFrame([_vendor_as_old(r) for r in vend])
        snaps = [x for r in vend if _t(r.get("entry_id")) in proc
                 for x in _process_as_old(r, proc[_t(r.get("entry_id"))])]
        lots2 = pd.concat([lots, new_lots], ignore_index=True) if lots is not None and not lots.empty else new_lots
        if snaps:
            new_saved = pd.DataFrame(snaps)
            saved = pd.concat([saved, new_saved], ignore_index=True) if saved is not None and not saved.empty \
                else new_saved
        return lots2, saved
    except Exception:  # noqa: BLE001
        return lots, saved


RETURNS_TAB = "Auto Returns"
SHEET_UNIT = {"pcs": "Pcs", "kg": "KG", "punnet": "Punnets", "pack": "Packs", "box": "Boxes"}


def returns_cols(city_word: str = "") -> list:
    """26 Dec (user): the tab in the look of the Mumbai "Auto" tab (core/auto_style.py)."""
    from core import auto_sheet
    from core import auto_style as sty
    facs = list(dict.fromkeys(auto_sheet.facility_name(f) for f in config.facilities(city_word)))
    chips = {f: sty.FACILITY[i % len(sty.FACILITY)] for i, f in enumerate(facs)}
    c = sty.Col
    # 29 Dec (user-approved preview): the customer right after the classification, and six more columns of what
    # Inventory Taken / Production Detail already record (per box, vendor lots, MT packs, converted into, GT %, Dump %)
    return [c("Production Date", width=103, kind="date"), c("City", width=95),
            c("Production Facility", width=129, chips=chips),
            c("Production prod Classification", width=175, chips={t: sty.TYPE[t] for t in (RETURNS, LEFTOVER)}),
            c("Customer Name", width=111), c("Customer Delivery Point", width=161),
            c("Parent SKU Name", width=103, chips=sty.FRUIT), c("Cux Lot", width=70),
            c("Kg / Pcs per\nBox or Lot", width=84), c("Qty\n(Cux lots)", width=70),
            c("Qty\n(Vendor Lots)", width=80), c("Unit", width=80, chips=sty.UNIT),
            c("Came back /\nleft over", width=84), c("MT Ready\n(Cux Lots)", sty.AMBER, 80),
            c("Back to MT\n(same pack)", width=84), c("Converted into\n(pack x qty)", sty.AMBER, 121),
            c("Converted to\nother packs", sty.AMBER, 84),
            c("GT Stock", sty.GT, 75), c("Dump", sty.DUMP, 75), c("Sum 0 Check", sty.CALC, 77, "pct"),
            c("MT Efficiency %", sty.GREEN, 91, "pct", bands=True), c("GT %", sty.CALC, 70, "pct"),
            c("Dump %", sty.CALC, 70, "pct"), c("Status", width=95, chips=sty.STATUS),
            c("Prod -Exec name", width=111), c("Prod - Table #", width=85),
            c("Operations team Comments", width=161), *sty.WHO]


RETURNS_HEAD = ["Production Date", "City", "Production Facility", "Production prod Classification", "Customer Name",
                "Customer Delivery Point", "Parent SKU Name", "Cux Lot", "Kg / Pcs per\nBox or Lot", "Qty\n(Cux lots)",
                "Qty\n(Vendor Lots)", "Unit", "Came back /\nleft over", "MT Ready\n(Cux Lots)",
                "Back to MT\n(same pack)", "Converted into\n(pack x qty)", "Converted to\nother packs", "GT Stock", "Dump",
                "Sum 0 Check", "MT Efficiency %", "GT %", "Dump %", "Status", "Prod -Exec name", "Prod - Table #",
                "Operations team Comments", "Entered at", "Entered by", "Last updated at", "Last updated by"]
AT = {h.split("\n")[0] if h.count("\n") and not h.startswith("Qty") else h: i for i, h in enumerate(RETURNS_HEAD)}
R_TYPE, R_CUST, R_POINT, R_FRUIT, R_PACK, R_QTY = (AT[k] for k in (
    "Production prod Classification", "Customer Name", "Customer Delivery Point", "Parent SKU Name", "Cux Lot",
    "Qty\n(Cux lots)"))
R_UNIT, R_BASE, R_SAME, R_CONV, R_GT, R_DUMP, R_SUM, R_STATUS = (AT[k] for k in (
    "Unit", "Came back /", "Back to MT", "Converted to", "GT Stock", "Dump", "Sum 0 Check", "Status"))


def _per_lot(r: dict) -> tuple[str, float | str]:
    """29 Dec: ('18 kg' / '22 pcs' of one box / tray / vendor lot, how many vendor lots). A line counted in
    customer packs has neither."""
    kind = pack_info(r.get("cux_pack"))[0]
    if kind == "box":
        per, u = box_per(r), box_unit(r.get("parent_sku"))
        return (f"{per:g} {u}" if per else ""), ""
    if _t(r.get("count_by")) != "vendor_lots":
        return "", ""
    per = num(r.get("box_kg")) if kind == "kg" else num(r.get("pcs_per_box"))
    return (f"{per:g} {UNIT_WORD[kind]}" if per else ""), round(num(r.get("boxes_moved")), 2)


def returns_rows(backend=None, city_word: str = "") -> list[list]:
    """25 Dec (user): Returns and MT Ready Leftover lines, one row each, for the "Auto Returns" tab.
    26 Dec: a line deleted in the app stays, Status "Deleted"; who / when at the end (names, not e-mails).
    Last updated = the newest of the Production Detail save and a correction / delete on Inventory Taken."""
    from core import auto_sheet, who
    from core import auto_style as sty
    b = _backend(backend)
    lines = read_lines(b, deleted=True)
    if lines.empty or "stock_type" not in lines.columns:
        return []
    proc = latest(read_process(b))
    out = []
    recs = lines[lines["stock_type"].astype(str).isin([RETURNS, LEFTOVER])].to_dict("records")
    recs.sort(key=lambda r: (_t(r.get("production_date")), _t(r.get("city")), _t(r.get("saved_at"))))
    for r in recs:
        if city_word and city_word.casefold() not in _t(r.get("city")).casefold():
            continue
        s = proc.get(_t(r.get("entry_id")), {})
        base, unit = line_base(r)
        c = calc_pack(r, s.get("detail") or {})
        gone = _t(r.get("deleted")).lower() == "yes"
        status = "Deleted" if gone else {"submitted": "Submitted", "draft": "In process"}.get(s.get("status"),
                                                                                               "Not started")
        upd = max((s.get("saved_at") or "", s.get("saved_by") or ""), (_t(r.get("changed_at")), _t(r.get("changed_by"))))
        table = _t(r.get("table_no"))
        per, lots = _per_lot(r)
        done = c["sum"] is not None                  # something is saved on Production Detail
        into = ", ".join(f"{_t(x.get('pack'))} x {num(x.get('n')):g}" for x in (s.get("detail") or {}).get("conv") or []
                         if _t(x.get("pack")) and num(x.get("n"))) if c["conv"] else ""
        out.append([sty.serial(r.get("production_date"), day_only=True), _t(r.get("city")),
                    auto_sheet.facility_name(r.get("facility")), _t(r.get("stock_type")),
                    _t(r.get("customer")), _t(r.get("customer_point")),
                    auto_sheet.sheet_name(r.get("parent_sku")), _t(r.get("cux_pack")), per,
                    "" if lots != "" else round(num(r.get("cux_packs")), 2), lots, SHEET_UNIT.get(unit, unit),
                    round(base, 2), round(c["same_packs"], 2) if done else "", round(c["same"], 2), into,
                    round(c["conv"], 2), round(c["gt"], 2), round(c["dump"], 2),
                    round(c["sum"], 4) if done else "", round(c["eff"], 4) if c["eff"] is not None else "",
                    round(c["gt"] / base, 4) if done and base else "",
                    round(c["dump"] / base, 4) if done and base else "", status,
                    _t(r.get("executive")), int(table) if table.isdigit() else table, s.get("comment") or "",
                    sty.serial(r.get("saved_at")), who.name_of(_t(r.get("saved_by"))),
                    sty.serial(upd[0]), who.name_of(upd[1])])
    return out


def pack_category(rows: list[list]) -> list[dict]:
    """28 Dec (user): the overall Returns / MT Leftover table of Category efficiency, from `returns_rows` lines of one type:
    one row per fruit + unit (pieces and kilos are never added), every pack, customer, table and day clubbed. The shares are
    of the lines that have something saved; the others only add to the quantity."""
    from core import auto_sheet
    ours = {auto_sheet.sheet_name(p): p for p in CUSTOMER_LOTS}       # the sheet says "Avocados", the page "Avocado"
    groups: dict[tuple, dict] = {}
    for r in rows:
        g = groups.setdefault((ours.get(r[R_FRUIT], r[R_FRUIT]), r[R_UNIT]), {"packs": [], "cust": [], "n": 0.0, "base": 0.0, "used": 0.0, "mt": 0.0,
                                             "gt": 0.0, "dump": 0.0, "st": {}})
        for k, v in (("packs", r[R_PACK]), ("cust", r[R_CUST])):
            if v and v not in g[k]:
                g[k].append(v)
        g["n"] += num(r[R_QTY])
        g["base"] += num(r[R_BASE])
        st = r[R_STATUS]
        g["st"][st] = g["st"].get(st, 0) + 1
        if r[R_SUM] == "":              # nothing saved on Production Detail yet
            continue
        g["used"] += num(r[R_BASE])
        g["mt"] += num(r[R_SAME]) + num(r[R_CONV])
        g["gt"] += num(r[R_GT])
        g["dump"] += num(r[R_DUMP])

    def pct(v, g):
        return v / g["used"] if g["used"] else None
    return [{"Fruit": k[0], "Customers": ", ".join(sorted(g["cust"], key=str.casefold)), "Packs clubbed": ", ".join(sort_packs(g["packs"])),
             "Packs": g["n"], "Quantity": f"{g['base']:,.4g} {k[1].lower()}", "eff": pct(g["mt"], g), "gt": pct(g["gt"], g),
             "dump": pct(g["dump"], g), "Status": " · ".join(f"{n} {w.lower()}" for w, n in g["st"].items())}
            for k, g in sorted(groups.items(), key=lambda x: (x[0][0].casefold(), x[0][1]))]


def gt_boxes(days, city: str, lots: pd.DataFrame, saved: pd.DataFrame, lines: pd.DataFrame, proc: dict) -> list[dict]:
    """29 Dec (user): the GT stock made in production, in vendor boxes: one row per fruit + variety + origin + count + box
    size (days, tables and brands clubbed). `lines` / `proc` = the new pages, line by line (NOT through
    `as_old`: there two entries of one item on one table keep only the last save); `lots` / `saved` = the OLD pages' own rows.
    Returns and MT leftover: a 1Box / 1Tray pack has its own box size but no count; the other packs
    have neither, so they stay loose (never guessed). GT that was sold is not recorded anywhere, so this is GT made."""
    import re
    from core import processed2 as p2
    by: dict[tuple, float] = {}

    def add(fruit, variety, origin, count, per, unit, gt):
        if gt > 1e-9:
            k = (_t(fruit), _t(variety), _t(origin), _t(count), round(per, 3), unit)
            by[k] = by.get(k, 0.0) + gt
    if lots is not None and not lots.empty and "production_date" in lots.columns:
        d, done = lots.copy(), p2.latest(saved)
        d["production_date"] = d["production_date"].astype(str).str[:10]
        d = d[d["production_date"].isin(days) & (d["city"].astype(str) == city)]
        for day, grp in d.groupby("production_date", sort=False):
            for key, it in p2.items(grp).items():
                s = done.get(f"{day}|{city}|{key}")
                if s:
                    add(it.get("parent_sku"), it.get("variety"), it.get("origin"), it.get("size"), num(it.get("box_kg")), "kg",
                        p2.total(it, s["lines"], s["tbl"])["gt_kg"])
    for r in lines.to_dict("records") if lines is not None and not lines.empty else []:
        s = proc.get(_t(r.get("entry_id")))
        if not s or _t(r.get("production_date"))[:10] not in days or r.get("city") != city:
            continue
        c = calc(r, s.get("detail") or {})
        if r.get("stock_type") == VENDOR:
            add(r.get("parent_sku"), r.get("variety"), r.get("origin"), r.get("size"), num(r.get("box_kg")), "kg", c["gt"])
            continue
        boxed = pack_info(r.get("cux_pack"))[0] == "box" and c["unit"] in ("kg", "pcs")
        add(r.get("parent_sku"), "", "", "", num(r.get("box_kg" if c["unit"] == "kg" else "pcs_per_box")) if boxed else 0.0,
            c["unit"], c["gt"])

    def order(k):
        m = re.search(r"\d+", k[3])
        return (k[0].casefold(), not k[4], not k[3], k[1].casefold(), k[2].casefold(), int(m.group()) if m else 0, k[4])
    out = []
    for k in sorted(by, key=order):
        g, per = by[k], k[4]
        full = int(g / per + 1e-6) if per else None
        out.append({"fruit": k[0], "variety": k[1], "origin": k[2], "count": k[3], "per": per, "unit": k[5], "gt": round(g, 2),
                    "boxes": full, "loose": max(0.0, round(g - (full or 0) * per, 2))})
    return out


def piece_kg(lots: pd.DataFrame, city: str, last: str) -> dict[tuple, float]:
    """30 Dec (user): {(fruit, 'pcs' | 'punnet'): average kg of one}, from the vendor lots opened in the city in the 7 days up to
    `last` (every city's when it had none of the fruit). `lots` = the old pages' and the new pages' lots (`as_old`)."""
    from datetime import date, timedelta
    first, out = (date.fromisoformat(last) - timedelta(days=6)).isoformat(), {}
    for own in (True, False):
        sums: dict[tuple, list] = {}
        for r in lots.to_dict("records"):
            kg, n, fruit = num(r.get("box_kg")), num(r.get("boxes_moved")), _t(r.get("parent_sku"))
            if (_t(r.get("stock_type")) not in ("", VENDOR) or not kg or n <= 0 or (own and r.get("city") != city)
                    or not first <= _t(r.get("production_date"))[:10] <= last):
                continue
            unit, per = ("punnet", config_punnets()) if punnet_fruit(fruit) else ("pcs", num(r.get("pcs_per_box")))
            if per > 4:                                 # a slip such as "2C" is not a box
                x = sums.setdefault((fruit, unit), [0.0, 0.0])
                x[0] += kg * n
                x[1] += per * n
        for k, (kg, n) in sums.items():
            out.setdefault(k, kg / n)
    return out


def gt_returns(rows: list[dict], one: dict[tuple, float]) -> list[dict]:
    """30 Dec (user): the `gt_boxes` rows of the returns (GT of MT Leftover counted in), one per fruit, in total kg. `about` = pieces were
    weighed with the average; `left` = what has no known weight (kept apart, never counted as 0 kg)."""
    by: dict[str, dict] = {}
    for r in rows:
        g = by.setdefault(r["fruit"], {"fruit": r["fruit"], "kg": 0.0, "units": {}, "left": {}, "one": 0.0, "total": 0.0, "about": False})
        if r["unit"] == "kg":
            g["kg"] += r["gt"]
            g["total"] += r["gt"]
            continue
        word, w = UNIT_WORD[r["unit"]], one.get((r["fruit"], r["unit"]), 0.0)
        g["units"][word] = g["units"].get(word, 0.0) + r["gt"]
        if w:
            g["one"], g["about"] = w, True
            g["total"] += r["gt"] * w
        else:
            g["left"][word] = g["left"].get(word, 0.0) + r["gt"]
    return [by[f] for f in sorted(by, key=str.casefold)]


def leftover_ready(days, city: str, lines: pd.DataFrame, proc: dict) -> dict[tuple, dict]:
    """30 Dec (user): MT Leftover per (fruit, pack, unit word): left over, moved to GT, dump, MT Ready (as typed on Production Detail;
    `packs` = in packs), `open` = not graded yet."""
    by: dict[tuple, dict] = {}
    for r in lines.to_dict("records"):
        if r.get("stock_type") != LEFTOVER or _t(r.get("production_date"))[:10] not in days or r.get("city") != city:
            continue
        c = calc(r, (proc.get(_t(r.get("entry_id"))) or {}).get("detail") or {})
        g = by.setdefault((r["parent_sku"], _t(r.get("cux_pack")), UNIT_WORD[c["unit"]]),
                          dict.fromkeys(("base", "gt", "dump", "same", "packs", "open"), 0.0))
        for k, v in (("base", c["base"]), ("gt", c["gt"]), ("dump", c["dump"]), ("same", c["same"]), ("packs", c["same_packs"]),
                     ("open", c["base"] if c["sum"] is None else 0.0)):
            g[k] += v
    return by


def customer_returns(rows: list[list]) -> list[dict]:
    """28 Dec (user): what each customer sent back and how much of it was graded, from `returns_rows` lines: one block per
    customer, one row per delivery point + fruit + pack (tables and days clubbed). Graded = MT (same + converted packs) +
    GT + Dump. The totals keep pieces and kilos apart."""
    from core import auto_sheet
    ours = {auto_sheet.sheet_name(p): p for p in CUSTOMER_LOTS}
    out: dict[str, dict] = {}
    for r in rows:
        c = out.setdefault(r[R_CUST] or "Customer not entered", {"items": {}, "tot": {}})
        unit = r[R_UNIT].lower()
        key = (r[R_POINT], ours.get(r[R_FRUIT], r[R_FRUIT]), r[R_PACK], unit)
        g = c["items"].setdefault(key, {"packs": 0.0, "back": 0.0, "mt": 0.0, "gt": 0.0, "dump": 0.0, "st": {}})
        t = c["tot"].setdefault(unit, {"back": 0.0, "mt": 0.0, "gt": 0.0, "dump": 0.0})
        g["packs"] += num(r[R_QTY])
        for x in (g, t):
            for f, v in (("back", num(r[R_BASE])), ("mt", num(r[R_SAME]) + num(r[R_CONV])), ("gt", num(r[R_GT])), ("dump", num(r[R_DUMP]))):
                x[f] += v
        g["st"][r[R_STATUS]] = g["st"].get(r[R_STATUS], 0) + 1

    def done(x):
        x["graded"] = x["mt"] + x["gt"] + x["dump"]
        x["pct"] = x["graded"] / x["back"] if x["back"] else None
        return x
    return [{"customer": k, "tot": {u: done(t) for u, t in c["tot"].items()},
             "items": [{"point": a, "fruit": f, "pack": p, "unit": u, **done(g),
                        "status": next(iter(g["st"])) if len(g["st"]) == 1 else "In process"}
                       for (a, f, p, u), g in sorted(c["items"].items(), key=lambda x: tuple(y.casefold() for y in x[0]))]}
            for k, c in sorted(out.items(), key=lambda x: (x[0] == "Customer not entered", x[0].casefold()))]
