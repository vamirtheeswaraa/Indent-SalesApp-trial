"""12 Dec (user-approved preview): the Dashboard page's numbers. Read only.

For a range of delivery dates (and one city or all): total indents, total POs
(every PO uploaded or frozen in place of one; 'End of POs' rows are not POs),
indents awaiting a PO, a city split (indents + customer delivery points, cities
in the team's order, short names BLR / MUM ...) and one block per customer with
one row per city: indents, boxes and categories (unique Parent SKUs).

14 Dec (user-approved preview): Boxes are real boxes, not the ordered qty added up. Per line:
piece packs = qty x pcs per pack / count (two or more counts = their average), kg and gram packs =
kilos / box kg, Blueberry = punnets / 12, a box / tray SKU = its qty. The count is the one typed on
the line, else the mapping (the fruit's usual box when the SKU has none). A part box is a whole box;
each line is rounded up, then lines are added. Each block also lists its indents (popup + big view).
"""
from __future__ import annotations

import math
import re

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


_WEIGHT_RANGE = re.compile(r"\d+(?:\.\d+)?\s*[-–]\s*(?=\d+(?:\.\d+)?\s*(?:kg|gms?|grams?|g\b))", re.I)


def line_boxes(name, lot, parent, qty, remark="", opts=None, city="") -> tuple[int | None, str]:
    """(boxes, spec used) for one indent line; boxes None = nothing to work it out from."""
    from core import preprod
    qty = to_number(qty)
    if qty <= 0:
        return 0, ""
    unit, per = preprod.need_unit(name, lot, parent)
    need = qty * per
    up = lambda v: int(math.ceil(v - 1e-9))  # noqa: E731
    if unit == "punnets":
        tray = preprod._per_tray()
        return up(need / tray), f"{fmt(tray)} a tray"
    remark = _WEIGHT_RANGE.sub("", str(remark or ""))      # '200-250 g' is a weight, not a count
    if preprod.box_pack(name, lot):         # ordered in boxes: the qty is the boxes; the spec is still shown
        ob = preprod.with_remark(opts or {}, remark, "pcs", True, preprod.spec_first_city(city), parent)
        sizes = list(dict.fromkeys(preprod.spec_label(x) for v in ob.values() for x in v.get("spec", [])))
        return up(qty), " / ".join(sizes) or "box"
    o = preprod.with_remark(opts or {}, remark, unit, preprod.typed_city(city), preprod.spec_first_city(city), parent)
    if unit == "packs":
        kg = preprod.pack_kg_of(name)
        of = re.search(r"pack\s+of\s+(\d+)", str(name), flags=re.I)     # 'Kiwi Green (Pack of 3) - FK'
        if kg:
            need, unit = need * kg, "kg"
        elif of:
            need, unit = need * int(of.group(1)), "pcs"
        else:
            return None, ""
    if unit == "kg":
        kgs = sorted({float(v["box_kg"]) for v in o.values() if v.get("box_kg")})
        if not kgs:
            return None, ""
        return up(need / (sum(kgs) / len(kgs))), " / ".join(fmt(k) for k in kgs) + " kg box"
    from core import processed
    fixed = processed.default_pcs(parent)       # Kiwi: a box is 100 pcs whatever the size (user 11 Dec)
    if fixed:
        sizes = list(dict.fromkeys(preprod.spec_label(x) for v in o.values() for x in v.get("spec", [])))
        return up(need / fixed), (" / ".join(sizes) + " · " if sizes else "") + f"{fmt(fixed)} pcs box"
    per_box, labels = [], []
    for v in o.values():
        for s in v.get("spec", []):
            pb = preprod.per_box(s, "pcs", v.get("box_kg")) or preprod.mm_pieces(parent, s)
            lab = preprod.spec_label(s)
            if pb and lab not in labels:
                per_box.append(float(pb))
                labels.append(lab)
    if not per_box:
        return None, ""
    return up(need / (sum(per_box) / len(per_box))), " / ".join(labels)


def fmt(v) -> str:
    v = float(v)
    return str(int(v)) if v == int(v) else f"{v:g}"


def build(rows: pd.DataFrame, lines: pd.DataFrame | None, po: pd.DataFrame | None, opts_for=None) -> dict:
    """rows = in_range(...) summary rows; lines = current indent lines (only these indents are used);
    opts_for(line dict) = that SKU's country options (counts, box kg) from the mapping."""
    out = {"indents": 0, "pos": 0, "waiting": 0, "cities": [], "blocks": []}
    if rows is None or rows.empty:
        return out
    ids = set(rows["indent_id"].astype(str))
    ln = None
    if lines is not None and not lines.empty:
        ln = lines[lines["indent_id"].astype(str).isin(ids)]
        ln = ln.assign(_q=ln["qty"].map(lambda v: to_number(v)))
        ln = ln[ln["_q"] > 0]
        got = [line_boxes(r.get("customer_sku_name", ""), r.get("lot", ""), r.get("parent_sku", ""), r["_q"],
                          r.get("remarks", ""), opts_for(r) if opts_for else None, r.get("city", ""))
               for r in ln.to_dict("records")]
        ln = ln.assign(_b=[g[0] for g in got], _spec=[g[1] for g in got])

    def boxes(part_lines) -> float:
        return 0.0 if part_lines is None or part_lines.empty else float(part_lines["_b"].fillna(0).sum())

    def nospec(part_lines) -> int:
        return 0 if part_lines is None or part_lines.empty else int(part_lines["_b"].isna().sum())

    def indent_rows(part):
        res = []
        for r in part.sort_values("indent_id").to_dict("records"):
            il = None if ln is None else ln[ln["indent_id"].astype(str) == str(r["indent_id"])]
            items = [] if il is None else [
                {"name": str(x.get("customer_sku_name", "")), "variety": str(x.get("variety", "") or ""),
                 "lot": str(x.get("lot_size", "") or x.get("lot", "") or ""), "qty": float(x["_q"]),
                 "spec": x["_spec"], "boxes": None if pd.isna(x["_b"]) else int(x["_b"])}
                for x in il.to_dict("records")]
            res.append({"id": str(r["indent_id"]), "city": str(r.get("city", "")), "store": str(r.get("store", "")),
                        "facility": str(r.get("facility", "") or ""), "time": str(r.get("expected_time", "") or ""),
                        "date": str(r.get("delivery_date", "")), "status": str(r.get("status", "")),
                        "waiting": str(r.get("status", "")) in WAITING_FOR_PO,
                        "pos": po_count(po, [r["indent_id"]]), "boxes": boxes(il), "nospec": nospec(il),
                        "categories": _cats(il), "lines": items})
        return res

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
                        "boxes": boxes(cpl), "nospec": nospec(cpl), "categories": _cats(cpl)})
        blocks.append({"customer": str(cust), "cities": per, "indents": int(len(part)),
                       "boxes": boxes(cl), "nospec": nospec(cl), "categories": _cats(cl),
                       "list": indent_rows(part),
                       "pos": po_count(po, part["indent_id"]),
                       "waiting": int(part["status"].isin(WAITING_FOR_PO).sum())})
    blocks.sort(key=lambda b: (-b["indents"], b["customer"].casefold()))
    out.update(indents=int(len(rows)), pos=po_count(po, ids),
               waiting=int(rows["status"].isin(WAITING_FOR_PO).sum()), blocks=blocks)
    out["points"] = sum(c["points"] for c in out["cities"])
    return out
