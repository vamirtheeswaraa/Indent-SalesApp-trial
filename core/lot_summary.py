"""23 Dec (user, Chennai first; 24 Dec every city + ≈ boxes / trays): Lot summary on the Production estimate.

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
    """24 Dec (user): every city ("*"); a city word list in secret `lot_summary_cities` narrows it."""
    v = config.get("lot_summary_cities", ["*"])
    return [v] if isinstance(v, str) else [str(x) for x in (v or []) if str(x).strip()]


def for_city(city) -> bool:
    c = _c(city).casefold()
    return bool(c) and any(w.strip() == "*" or w.strip().casefold() in c for w in cities())


def box_word(parent: str) -> str:
    """'Tray' for the tray fruits (Avocado, Blueberry; secret `tray_parents`), else 'Box'."""
    return "Tray" if _c(parent).casefold() in {p.casefold() for p in config.tray_parents()} else "Box"


def boxes_of(g: pd.DataFrame, opts_for=None) -> tuple[int | None, str]:
    """24 Dec (user): ≈ boxes / trays for one summary row, worked out on the row's total like the Dashboard
    (`dashboard.line_boxes`): pcs ÷ the count typed on the line (two or more counts = their average), else the
    mapped counts; kg ÷ box kg; gram packs by their weight; Blueberry punnets ÷ 12; Kiwi 100 pcs a box; a box /
    tray SKU = its qty. (None, '') when nothing to work it out from."""
    from core.dashboard import line_boxes
    r = g.iloc[0]
    opts = {}
    if opts_for is not None:
        try:
            opts = opts_for(r["_line"]) or {}
        except Exception:  # noqa: BLE001  a lookup problem only blanks the estimate
            opts = {}
    name, lot = r["name"], r["lot_raw"]
    if r["unit"] == "pcs" and r["lot"].lower().endswith(("gm", "g")):      # a gram pack counted as pieces
        name, lot = f"{r['per']:g}PC - {name}", "Pcs"
    n, basis = line_boxes(name, lot, r["parent"], float(g["qty"].sum()), r["remark"], opts, r["city"])
    if _c(r["parent"]).casefold() in MM_PARENTS:        # Kiwi / Blueberry sizes are mm, not counts
        basis = re.sub(r"\b(\d+)C\b", r"\1mm", basis)
    return n, basis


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
    pcs = pack_pieces(parent, size)
    if pcs:                         # 24 Dec (user): shown as the gram pack, counted as pieces ('200-250gm' = 3 pcs)
        return size, "pcs", float(pcs), int(pcs)
    return size, "packs", 1.0, 200


def pack_pieces(parent: str, size: str) -> int | None:
    """Pieces in a gram pack (secret `pack_pieces` {fruit: {pack: pcs}}, default Mandarin 200-250gm = 3)."""
    v = config.get("pack_pieces", {"Mandarin": {"200-250gm": 3}}) or {}
    norm = lambda x: re.sub(r"[\s_]+", "", str(x)).casefold()  # noqa: E731
    for fruit, packs in (v.items() if isinstance(v, dict) else []):
        if norm(fruit) == norm(parent) and isinstance(packs, dict):
            for pack, n in packs.items():
                if norm(pack) == norm(size):
                    try:
                        return int(n) or None
                    except (TypeError, ValueError):
                        return None
    return None


COUNTRY_WORDS = {           # 24 Dec (user): a country named in the remark (or the SKU name) is THE country
    "poland": "Poland", "polish": "Poland", "italy": "Italy", "italian": "Italy", "turkey": "Turkey",
    "trky": "Turkey", "turkish": "Turkey", "china": "China", "chinese": "China", "kenya": "Kenya",
    "tanzania": "Tanzania", "tnz": "Tanzania", "peru": "Peru", "chile": "Chile", "south africa": "South Africa",
    "rsa": "South Africa", "usa": "USA", "washington": "USA", "india": "India", "indian": "India",
    "shimla": "India", "kashmir": "India", "himachal": "India", "new zealand": "New Zealand", "nz": "New Zealand",
    "iran": "Iran", "egypt": "Egypt", "spain": "Spain", "australia": "Australia", "brazil": "Brazil",
    "serbia": "Serbia", "moldova": "Moldova", "belgium": "Belgium", "france": "France", "morocco": "Morocco",
    "zimbabwe": "Zimbabwe", "colombia": "Colombia", "mexico": "Mexico", "thailand": "Thailand",
    "vietnam": "Vietnam", "argentina": "Argentina", "uzbekistan": "Uzbekistan",
}


def named_country(*texts) -> str:
    """The country a remark / SKU name names ('125C POLAND GALA PACKED' -> Poland); '' when none."""
    for t in texts:
        low = f" {_c(t).lower()} "
        for w, c in COUNTRY_WORDS.items():
            if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low):
                return c
    return ""


def country_of(g: pd.DataFrame, opts_for=None) -> str:
    """Country of one summary row: named in a remark / SKU name, else the countries mapped for its SKUs."""
    named = sorted({c for c in (named_country(r, n) for r, n in zip(g["remark"], g["name"])) if c})
    if named:
        return ", ".join(named)
    found: list[str] = []
    for line in g["_line"]:
        try:
            opts = (opts_for(line) or {}) if opts_for is not None else {}
        except Exception:  # noqa: BLE001
            opts = {}
        for label, v in opts.items():
            c = _c((v or {}).get("country")) or _c(str(label).split("·")[0])
            if c and c not in found:
                found.append(c)
    return ", ".join(found)


def spec_of(remark: str, parent: str) -> str:
    counts = typed_counts(remark, parent=_c(parent))
    if not counts:
        return ""
    unit = "mm" if _c(parent).casefold() in MM_PARENTS else "C"
    return ", ".join(f"{n}{unit}" for n in counts)


def point_col(customer: str, store: str) -> str:
    """'Swiggy' + 'Swiggy WH1' -> 'Swiggy\nWH1': the customer over its delivery point, the customer's name not
    repeated in the point. No point -> the customer alone."""
    pt = store
    if customer and pt.casefold().startswith(customer.casefold()):
        pt = pt[len(customer):].lstrip(" -_·:,").strip()
    return f"{customer}\n{pt}" if pt else customer


def note_of(remark: str) -> str:
    """The remark without the spec typed at its start (the Spec column has it): '20C / green, firm' -> 'green,
    firm', '60C' -> ''. Only whole '/' parts that are a count or size are taken off."""
    from core import preprod
    segs = str(remark or "").split("/")
    i = 0
    while i < len(segs) and preprod._SEG_FULL.match(segs[i]):
        i += 1
    return "/".join(segs[i:]).strip(" -·,;")


def remarks_of(g: pd.DataFrame) -> str:
    """Each remark typed on the lines of a row, once, ' | ' between."""
    seen: list[str] = []
    for r in g["remark"]:
        r = note_of(_c(r))
        if r and r.casefold() not in {x.casefold() for x in seen}:
            seen.append(r)
    return " | ".join(seen)


def build(lines: pd.DataFrame, opts_for=None) -> list[tuple[str, pd.DataFrame]]:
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
                     "customer": _c(r.get("customer")), "qty": r["_q"], "name": _c(r.get("customer_sku_name")),
                     "lot_raw": _c(r.get("lot")), "remark": _c(r.get("remarks")), "_line": r,
                     "point": point_col(_c(r.get("customer")), _c(r.get("store"))),
                     "facility": config.facility_of(_c(r["city"]), r.get("facility"))})
    rec = pd.DataFrame(recs)
    for city, cg in rec.groupby("city", sort=True):
        # 27 Dec (user): one column per customer + delivery point, "Swiggy\nWH1" (name over the point)
        customers = sorted(cg["point"].unique(), key=str.casefold)
        rows, no = [], 0
        for parent, pg in sorted(cg.groupby("parent"), key=lambda t: t[0].casefold()):
            tot_c = {c: 0.0 for c in customers}
            need: dict[str, float] = {}
            packs = 0.0
            word = box_word(parent)
            n_box, unknown = 0, 0
            keys = pg.groupby(["facility", "variety", "order", "lot", "spec", "unit", "per"], sort=True)
            for (fac, variety, _, lot, spec, unit, per), g in keys:
                no += 1
                q = float(g["qty"].sum())
                packs += q
                row = {"No.": str(no), "Facility": fac or "–", "Parent SKU": parent, "Variety": variety or "–",
                       "Customer lot": lot, "Spec": spec or "not typed", "Country": country_of(g, opts_for) or "–"}
                for c in customers:
                    cq = float(g.loc[g["point"] == c, "qty"].sum())
                    tot_c[c] += cq
                    row[c] = _fmt(cq) if cq else "–"
                amount = q * per
                need[unit] = need.get(unit, 0.0) + amount
                row["Total packs"] = _fmt(q)
                row["Need"] = f"{_fmt(amount)} {unit}"
                bx, basis = boxes_of(g, opts_for)
                if bx is None:
                    unknown += 1
                    row["≈ Boxes / Trays"] = "no spec"
                else:
                    n_box += bx
                    row["≈ Boxes / Trays"] = f"≈ {bx:,} {word}"
                row["Remarks"] = remarks_of(g)      # 27 Dec (user): the remarks typed, last column
                rows.append(row)
            total = {"No.": "", "Facility": "", "Parent SKU": f"Total {parent}", "Variety": "", "Customer lot": "",
                     "Spec": "", "Country": ""}
            total.update({c: (_fmt(v) if v else "–") for c, v in tot_c.items()})
            total["Total packs"] = _fmt(packs)
            total["Need"] = " + ".join(f"{_fmt(v)} {u}" for u, v in need.items())
            total["≈ Boxes / Trays"] = " + ".join(
                ([f"≈ {n_box:,} {word}"] if n_box or not unknown else []) + ([f"{unknown} no spec"] if unknown else []))
            total["Remarks"] = ""
            rows.append(total)
        table = pd.DataFrame(rows)
        if not (table["Facility"].replace("–", "") != "").any():
            table = table.drop(columns=["Facility"])       # a city without facilities
        out.append((city, table))
    return out
