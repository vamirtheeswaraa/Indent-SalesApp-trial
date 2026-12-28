"""28 Dec (user-approved preview): one PO file holding the POs of several warehouses (Amazon Mumbai's
"VC PackingSlip": one PO per page, LMH7 / LTH1 / LMH6). Uploaded on any of those indents, each page is put on the
indent of its own delivery point for the same day; the window shows every page against its indent first.

Which customer + city: secret `multi_po_file` {customer: [city word]}, default {"Amazon": ["Mumbai"]}.
The warehouse of a page: the site code printed on it (LMH7) when a delivery point starts with it, else the
address (page 3 of the 28 Dec file prints no code, only "Santosh Warehousing Complex": the point
"LMH6-(Santhosh WH)"). Nothing is guessed when neither is found: the page shows "warehouse not found"."""
from __future__ import annotations

import difflib
import re

from core import config

GENERIC = {"wh", "warehouse", "warehousing", "services", "private", "limited", "pvt", "ltd", "complex", "india",
           "park", "industrial", "logistics", "village", "survey"}


def _n(s) -> str:
    return " ".join(str(s or "").split()).casefold()


def on(city: str, customer: str) -> bool:
    rules = config.get("multi_po_file", {"Amazon": ["Mumbai"]}) or {}
    for cust, words in dict(rules).items():
        if _n(customer).startswith(_n(cust)):
            words = [words] if isinstance(words, str) else list(words or [])
            return not words or any(_n(w) in _n(city) for w in words)
    return False


def code_of(store: str) -> str:
    """'LMH6-(Santhosh WH)' -> 'LMH6'; '' when the point does not start with a site code."""
    m = re.match(r"\s*([A-Za-z]{2,4}\d{1,2})\b", str(store or ""))
    return m.group(1).upper() if m else ""


def _words(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", _n(s)) if len(w) >= 4 and w not in GENERIC]


def site_store(text: str, stores: list[str]) -> str:
    """The delivery point a PO page is for ('' = not found)."""
    upper = str(text or "").upper()
    for s in stores:
        c = code_of(s)
        if c and re.search(rf"\b{re.escape(c)}\b", upper):
            return s
    words = set(_words(text))
    best, score = "", 0
    for s in stores:
        inner = re.findall(r"\(([^)]*)\)", s)
        mine = _words(" ".join(inner) if inner else re.sub(r"^\s*[A-Za-z]{2,4}\d{1,2}\b", "", s))
        hits = sum(1 for w in mine if difflib.get_close_matches(w, words, n=1, cutoff=0.85))
        if hits > score:
            best, score = s, hits
    return best


def find_indent(cur_df, city: str, customer: str, store: str, day: str) -> str:
    """The indent of that point on that day (current version, not cancelled; one still waiting for its PO first)."""
    if cur_df is None or cur_df.empty or not store:
        return ""
    m = cur_df[(cur_df["delivery_date"].astype(str) == day) & (cur_df["city"].map(_n) == _n(city))
               & (cur_df["customer"].map(_n) == _n(customer)) & (cur_df["store"].map(_n) == _n(store))]
    if m.empty:
        return ""
    from core.schema import WAITING_FOR_PO
    open_ = m[m["status"].astype(str).isin(WAITING_FOR_PO)]
    return str((open_ if not open_.empty else m)["indent_id"].iloc[0])
