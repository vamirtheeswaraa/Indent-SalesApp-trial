"""23 Dec (user, Chennai first): Lot summary on the Production estimate.

One row per city + fruit + variety + customer lot (1PC, 2PC, 1Kg, 200-250gm …) + spec typed on the line, every
customer added up: packs per customer, total packs and what the fruit comes to (pcs / kg / punnets). A total row
per fruit. Only for the cities of secret `lot_summary_cities` (default ["Chennai"])."""
from __future__ import annotations

import re

import pandas as pd

from core import config
from core.preprod import lot_size, need_unit, typed_counts

MM_PARENTS = ("kiwi", "blueberry")          # their sizes are written in mm, as the app's specs (24 Nov)


def _c(v) -> str:
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in ("nan", "none") else s


def cities() -> list[str]:
    v = config.get("lot_summary_cities", ["Chennai"])
    return [v] if isinstance(v, str) else [str(x) for x in (v or []) if str(x).strip()]


def for_city(city) -> bool:
    c = _c(city).casefold()
    return bool(c) and any(w.strip().casefold() in c for w in cities())


def _num(x) -> float:
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return 0.0


def _fmt(n: float) -> str:
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,.2f}".rstrip("0").rstrip(".")


def lot_of(name: str, lot: str, parent: str) -> tuple[str, str, float, int]:
    """(label, unit, per lot, sort key): '2PC' pcs 2; '1Kg' kg 1; '200-250gm' packs 1; 'Punnet' punnets 1."""
    unit, per = need_unit(name, lot, parent)
    of = re.search(r"pack\s+of\s+(\d+)", str(name), flags=re.I)       # Flipkart 'Kiwi Green (Pack of 3)'
    if unit == "packs" and of:
        unit, per = "pcs", float(of.group(1))
    if unit == "pcs":
        return f"{per:g}PC", unit, per, int(per)
    if unit == "kg":
        return f"{per:g}Kg", unit, per, 100 + int(per * 10)
    if unit == "punnets":
        return ("Punnet" if per == 1 else f"Tray ({per:g} punnets)"), unit, per, 300
    size = re.sub(r"\s+", "", lot_size(name) or _c(lot)) or "Pack"
    return size, "packs", 1.0, 200


def spec_of(remark: str, parent: str) -> str:
    counts = typed_counts(remark)
    if not counts:
        return ""
    unit = "mm" if _c(parent).casefold() in MM_PARENTS else "C"
    return ", ".join(f"{n}{unit}" for n in counts)


def build(lines: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """[(city, table)] for the summary cities found in `lines` (current-version indent lines of the day)."""
    out: list[tuple[str, pd.DataFrame]] = []
    if lines is None or lines.empty:
        return out
    df = lines.copy()
    df["_q"] = df["qty"].map(_num)
    df = df[(df["_q"] > 0) & df["city"].map(for_city)]
    if "status" in df.columns:
        df = df[df["status"].astype(str) != "Cancelled"]
    if df.empty:
        return out
    for col in ("variety", "remarks", "lot"):
        if col not in df.columns:
            df[col] = ""
    recs = []
    for r in df.to_dict("records"):
        parent = _c(r.get("parent_sku"))
        label, unit, per, order = lot_of(_c(r.get("customer_sku_name")), _c(r.get("lot")), parent)
        recs.append({"city": _c(r["city"]), "parent": parent, "variety": _c(r.get("variety")), "lot": label,
                     "unit": unit, "per": per, "order": order, "spec": spec_of(r.get("remarks"), parent),
                     "customer": _c(r.get("customer")), "qty": r["_q"]})
    rec = pd.DataFrame(recs)
    for city, cg in rec.groupby("city", sort=True):
        customers = sorted(cg["customer"].unique(), key=str.casefold)
        rows, no = [], 0
        for parent, pg in sorted(cg.groupby("parent"), key=lambda t: t[0].casefold()):
            tot_c = {c: 0.0 for c in customers}
            need: dict[str, float] = {}
            packs = 0.0
            keys = pg.groupby(["variety", "order", "lot", "spec", "unit", "per"], sort=True)
            for (variety, _, lot, spec, unit, per), g in keys:
                no += 1
                q = float(g["qty"].sum())
                packs += q
                row = {"No.": str(no), "Parent SKU": parent, "Variety": variety or "–", "Customer lot": lot,
                       "Spec": spec or "not typed"}
                for c in customers:
                    cq = float(g.loc[g["customer"] == c, "qty"].sum())
                    tot_c[c] += cq
                    row[c] = _fmt(cq) if cq else "–"
                amount = q * per
                need[unit] = need.get(unit, 0.0) + amount
                row["Total packs"] = _fmt(q)
                row["Need"] = f"{_fmt(amount)} {unit}"
                rows.append(row)
            total = {"No.": "", "Parent SKU": f"Total {parent}", "Variety": "", "Customer lot": "", "Spec": ""}
            total.update({c: (_fmt(v) if v else "–") for c, v in tot_c.items()})
            total["Total packs"] = _fmt(packs)
            total["Need"] = " + ".join(f"{_fmt(v)} {u}" for u, v in need.items())
            rows.append(total)
        out.append((city, pd.DataFrame(rows)))
    return out
