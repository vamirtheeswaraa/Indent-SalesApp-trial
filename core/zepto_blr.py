"""11 Dec (user, Bangalore · Zepto only): the team's Zepto indent template, one qty column per Zepto store.

    12-12-26          | PO                                    | ZEPTO INDENT ( CHEEMASANDRA )
    CUSTOMER SKU NAME | CHOLAPPANAHALLI | YALACHANAYAKANAPURA | STOCK AVAILABILITY | PACKED | BUFFER |
                      UOM | GRAMS | packsize | Bloom Sticker | SPEC | Foam

One indent per store column that has a quantity. The top row names the facility the order is placed
from (CHEEMASANDRA -> PTP_Cheemchandra, FUSION -> PTP_Fusion_Huskur) and the date. Our SKU name comes
from the name + packsize + UOM ('Kiwi Green', 3, PIECE -> '3PC - Kiwi Green'). SPEC is read when the
file has it; when it is blank the user types it before the indents are made."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher

import pandas as pd

from core import new_skus

NAME_HEADS = ("customerskuname", "productname", "articlename", "itemname", "skuname")
# every other head of the template: never a store column
KNOWN = {"stockavailability", "stock", "packed", "buffer", "uom", "grams", "gram", "packsize", "pack",
         "bloomsticker", "sticker", "spec", "foam", "ean", "total", "totalindent", "summation", "remarks",
         "remark", "po", "skucode", "code"}


@dataclass
class BlrFile:
    title: str = ""                                          # 'ZEPTO INDENT ( FUSION )'
    day: str = ""                                            # '2026-12-12' ('' when not readable)
    names: list[str] = field(default_factory=list)           # as in the file
    lines: list[str] = field(default_factory=list)           # 'Kiwi Green - 3 PIECE' (name + pack, to match)
    spec: list[str] = field(default_factory=list)            # SPEC column ('' = to be typed)
    note: list[str] = field(default_factory=list)            # '280-330 g · Bloom sticker · Foam'
    qty: dict[str, list[float]] = field(default_factory=dict)    # 'YALACHANAYAKANAPURA' -> qty per item


def _norm(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").casefold())


def _s(v) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = " ".join(str(v).split())
    return "" if s.casefold() in ("nan", "none", "nat") else s


def _num(v) -> float:
    try:
        f = float(v)
        return 0.0 if f != f else f
    except (TypeError, ValueError):
        return 0.0


def _day(v) -> str:
    """A date cell or '12-12-26' / '12/12/2026' text -> 'YYYY-MM-DD' ('' when it is not a date)."""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "strftime") and v == v:          # pandas Timestamp
        return v.strftime("%Y-%m-%d")
    m = re.fullmatch(r"\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\s*", str(v or ""))
    if not m:
        return ""
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(y + 2000 if y < 100 else y, mo, d).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _yes(v) -> str:
    """'Y' -> '', 'Y (BIG)' -> ' (BIG)', blank / N -> None."""
    s = _s(v)
    if not s or s.casefold() in ("n", "no", "0"):
        return None
    rest = re.sub(r"^(y|yes)\b", "", s, flags=re.I).strip()
    return f" {rest}" if rest else ""


def _note(grams, sticker, foam) -> str:
    out = []
    g = _s(grams)
    if g:
        out.append(g if re.search(r"[a-z]", g, re.I) else f"{g} g")
    for label, v in (("Bloom sticker", sticker), ("Foam", foam)):
        y = _yes(v)
        if y is not None:
            out.append(label + y)
    return " · ".join(out)


def line_name(name: str, uom: str, pack: str) -> str:
    """'Kiwi Green', 'PIECE', '3' -> 'Kiwi Green - 3 PIECE' (the Zepto style the name matcher knows)."""
    return f"{name} - {pack} {uom}".strip() if uom and pack else name


def read(data: bytes) -> BlrFile | None:
    """None when the file is not this template (no name + UOM heads with store columns)."""
    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
    except Exception:  # noqa: BLE001 - not an Excel file we can read
        return None
    for raw in sheets.values():
        values = raw.values.tolist()
        for h in range(min(10, len(values))):
            head = [_norm(x) for x in values[h]]
            name_i = next((i for i, x in enumerate(head) if x in NAME_HEADS), None)
            if name_i is None or "uom" not in head:
                continue
            if any(re.fullmatch(r"mh\d+", x) for x in head):      # the Mumbai file (MH-1, MH-2): not this one
                continue
            cols = []                                  # the store columns sit right after the name
            for i in range(name_i + 1, len(head)):
                if head[i] in KNOWN:
                    break
                if head[i]:
                    cols.append((i, _s(values[h][i])))
            if not cols:
                continue
            at = lambda k: head.index(k) if k in head else None   # noqa: E731
            uom_i, grams_i, pack_i = at("uom"), at("grams"), at("packsize")
            stick_i, spec_i, foam_i = at("bloomsticker"), at("spec"), at("foam")
            rem = [i for i in new_skus.remark_columns(head) if i != spec_i]
            out = BlrFile(qty={c: [] for _, c in cols})
            for row in values[:h]:                     # the rows above: the date and 'ZEPTO INDENT ( … )'
                for cell in row:
                    if not out.day and _day(cell):
                        out.day = _day(cell)
                    elif isinstance(cell, str) and "indent" in cell.casefold():
                        out.title = " ".join(cell.split())
            for row in values[h + 1:]:
                get = lambda i: row[i] if i is not None and i < len(row) else None  # noqa: E731
                name = _s(get(name_i))
                q = [_num(get(i)) for i, _ in cols]
                if not name or not any(q):             # the total row has no name; 0 everywhere = not ordered
                    continue
                out.names.append(name)
                out.lines.append(line_name(name, _s(get(uom_i)).upper(), _s(get(pack_i))))
                spec, said = _s(get(spec_i)), new_skus.remark_of([_s(get(i)) for i in rem])
                note = _note(get(grams_i), get(stick_i), get(foam_i))
                if said and not spec:                  # 23 Dec: no SPEC cell -> the remarks column is the spec
                    spec, said = said, ""
                out.spec.append(spec)
                out.note.append(" · ".join(x for x in (said, note) if x))
                for (_, c), v in zip(cols, q):
                    out.qty[c].append(v)
            return out
    return None


def _close(a: str, b: str) -> bool:
    return bool(a and b) and (a == b or SequenceMatcher(None, a, b).ratio() >= 0.8)


def facility_of(title: str, facilities: list[str]) -> str:
    """'ZEPTO INDENT ( FUSION )' -> 'PTP_Fusion_Huskur'; '( CHEEMASANDRA )' -> 'PTP_Cheemchandra'.
    '' when the top row names no facility, or more than one."""
    words = [_norm(w) for w in re.split(r"[^A-Za-z0-9]+", str(title or "")) if len(_norm(w)) >= 4]
    hits = []
    for f in facilities:
        parts = [_norm(p) for p in re.split(r"[^A-Za-z0-9]+", f) if len(_norm(p)) >= 4 and _norm(p) != "ptp"]
        if any(_close(p, w) for p in parts for w in words):
            hits.append(f)
    return hits[0] if len(hits) == 1 else ""


def store_of(column: str, stores: list[str]) -> str:
    """'YALACHANAYAKANAPURA' -> 'Zepto - Yalachanayakanapura' (small spelling slips allowed).
    '' when no store, or more than one, fits."""
    want = _norm(column)
    if len(want) < 4:
        return ""
    hits = [s for s in stores if want in _norm(s)]
    if not hits:
        hits = [s for s in stores
                if any(_close(want, _norm(p)) for p in re.split(r"\s+-\s+|[()]", s) if len(_norm(p)) >= 4)]
    return hits[0] if len(hits) == 1 else ""


def remark(spec: str, note: str) -> str:
    """Bangalore style: the spec first, then '/' and the remark ('100 count / 280-330 g · Foam')."""
    spec, note = " ".join(str(spec or "").split()), " ".join(str(note or "").split())
    return f"{spec} / {note}" if spec and note else spec or note
