"""12 Dec (user-approved preview): the Dashboard page's numbers. Read only.

For a range of delivery dates (and one city or all): total indents, total POs
(every PO uploaded or frozen in place of one; 'End of POs' rows are not POs),
indents awaiting a PO, a city split (indents + customer delivery points, cities
in the team's order, short names BLR / MUM ...) and one block per customer with
one row per city: indents, boxes (ordered qty added up) and categories (unique
Parent SKUs).
"""
from __future__ import annotations

import pandas as pd

from core.models import to_number
from core.schema import PO_END, WAITING_FOR_PO

# the team's order (user 12 Dec); a city not listed goes last, A-Z
ORDER = ["Bangalore", "Mumbai", "Chennai", "Hyderabad", "Delhi", "Pune", "Ahmedabad", "Coimbatore"]
SHORT = {"Bangalore": "BLR", "Bengaluru": "BLR", "Mumbai": "MUM", "Chennai": "CHN", "Hyderabad": "HYD",
         "Delhi": "DEL", "NCR": "NCR", "Pune": "PUN", "Ahmedabad": "AMD", "Coimbatore": "CBE",
         "Kolkata": "CCU", "Kochi": "COK", "Nashik": "NSK", "Trichy": "TRY"}


def _k(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def short(city: str) -> str:
    c = str(city or "")
    for word, code in SHORT.items():
        if word.casefold() in c.casefold():
            return code
    rest = c.replace("PTP", "").strip()
    return (rest[:3] or c[:3]).upper()


def rank(city: str) -> tuple:
    c = str(city or "").casefold()
    for i, word in enumerate(ORDER):
        if word.casefold() in c or (word == "Bangalore" and "bengaluru" in c):
            return (i, c)
    return (len(ORDER), c)


def in_range(summ: pd.DataFrame, start: str, end: str, city: str | None = None) -> pd.DataFrame:
    """Indents (summary rows, not cancelled) delivered from `start` to `end` (ISO, inclusive), one city or all."""
    if summ is None or summ.empty:
        return summ
    d = summ["delivery_date"].astype(str)
    out = summ[(d >= start) & (d <= end) & (summ["status"] != "Cancelled")]
    if city:
        out = out[out["city"].astype(str) == city]
    return out


def po_count(po: pd.DataFrame | None, ids) -> int:
    if po is None or po.empty or "indent_id" not in po.columns:
        return 0
    ids = {str(i) for i in ids}
    part = po[po["indent_id"].astype(str).isin(ids)]
    if "kind" in part.columns:
        part = part[part["kind"].astype(str).str.strip().str.lower() != PO_END]
    return int(len(part))


def _points(part: pd.DataFrame) -> int:
    """Customer delivery points = distinct customer + store."""
    return int(len({(_k(c), _k(s)) for c, s in zip(part["customer"], part["store"])}))


def _cats(ln) -> int:
    return 0 if ln is None or ln.empty else int(ln["parent_sku"].map(_k).nunique())


def build(rows: pd.DataFrame, lines: pd.DataFrame | None, po: pd.DataFrame | None) -> dict:
    """rows = in_range(...) summary rows; lines = current indent lines (only these indents are used)."""
    out = {"indents": 0, "pos": 0, "waiting": 0, "cities": [], "blocks": []}
    if rows is None or rows.empty:
        return out
    ids = set(rows["indent_id"].astype(str))
    ln = None
    if lines is not None and not lines.empty:
        ln = lines[lines["indent_id"].astype(str).isin(ids)]
        ln = ln.assign(_q=ln["qty"].map(lambda v: to_number(v)))
        ln = ln[ln["_q"] > 0]

    def lines_of(part):
        return None if ln is None else ln[ln["indent_id"].astype(str).isin(set(part["indent_id"].astype(str)))]

    cities = sorted(set(rows["city"].astype(str)), key=rank)
    out["cities"] = [{"city": c, "short": short(c), "indents": int((rows["city"].astype(str) == c).sum()),
                      "points": _points(rows[rows["city"].astype(str) == c])} for c in cities]
    blocks = []
    for cust, part in rows.groupby("customer", sort=False):
        cl = lines_of(part)
        per = []
        for c in sorted(set(part["city"].astype(str)), key=rank):
            cp = part[part["city"].astype(str) == c]
            cpl = lines_of(cp)
            per.append({"city": c, "short": short(c), "indents": int(len(cp)),
                        "boxes": float(cpl["_q"].sum()) if cpl is not None else 0.0, "categories": _cats(cpl)})
        blocks.append({"customer": str(cust), "cities": per, "indents": int(len(part)),
                       "boxes": float(cl["_q"].sum()) if cl is not None else 0.0, "categories": _cats(cl),
                       "pos": po_count(po, part["indent_id"]),
                       "waiting": int(part["status"].isin(WAITING_FOR_PO).sum())})
    blocks.sort(key=lambda b: (-b["indents"], b["customer"].casefold()))
    out.update(indents=int(len(rows)), pos=po_count(po, ids),
               waiting=int(rows["status"].isin(WAITING_FOR_PO).sum()), blocks=blocks)
    out["points"] = sum(c["points"] for c in out["cities"])
    return out
