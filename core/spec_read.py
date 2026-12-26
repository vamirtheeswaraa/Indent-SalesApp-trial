"""24 Dec (user): what was typed in 'Cux expected quality / variety / spec', sorted by the unit written next to
each number: 100c / counts = count, 16mm = size, 150 g / gms / grms / kg = weight, pcs / box / tray / brix = neither; every
other word is a note. A number without a unit is a count only when that fruit has it in the mapping (New Mapping, Parent
tab). Nothing is guessed or changed: anything else is shown as not clear and is not used as a count."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_UNITS = [("g", r"g(?:ra?m?s?|ms?)?"), ("kg", r"kgs?|kilos?"), ("mm", r"mm|m"), ("C", r"c(?:ounts?|nts?|n|t)?"),
          ("other", r"pcs?|pieces?|box(?:es)?|tra?ys?|punnets?|pkts?|packs?|%|brix")]
_TOK = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(\s*\+)?\s*(?:"
                  + "|".join(f"(?P<u{i}>{r})(?![a-z])" for i, (_, r) in enumerate(_UNITS)) + r")?", re.I)
_BACK = {"-", "–", "to"}                       # '200 to 250 g': the unit counts for both numbers
_LIST = _BACK | {"/", ",", "&", "and"}         # '90/100C': for counts and sizes also over a list
MM_PARENTS = {"kiwi", "blueberry", "grapes"}


@dataclass
class Spec:
    counts: list[str] = field(default_factory=list)     # numbers to use as count / size, as typed
    labels: list[str] = field(default_factory=list)     # '100C', '16mm'
    weights: list[str] = field(default_factory=list)    # '150 g', '280-330 g'
    note: str = ""
    unmapped: list[str] = field(default_factory=list)   # typed with a unit, but not in the mapping: used as typed
    unclear: list[str] = field(default_factory=list)    # no unit and not in the mapping, or not readable: not used


def _add(lst: list, v: str) -> None:
    if v and v not in lst:
        lst.append(v)


def read(text, mapped: set[str] | None = None, parent: str = "") -> Spec:
    """`mapped`: the counts this fruit has in the mapping; None = not known (a number without a unit is a count)."""
    t = re.sub(r"(?<=\d)\s*to\s*(?=\d)", " to ", " ".join(str(text or "").split()), flags=re.I)
    toks = []                                   # [number, unit, start, end, plus]
    for m in _TOK.finditer(t):
        unit = next((_UNITS[i][0] for i in range(len(_UNITS)) if m.group(f"u{i}")), "")
        if re.search(r"brix\s*$", t[:m.start()], re.I):
            unit = "other"
        end = m.end()
        if not unit:
            junk = re.match(r"[a-z]\w*", t[end:], re.I) if t[end - 1:end].isdigit() else None
            if junk:                            # '12o0', '24d': not readable
                unit, end = "?", end + junk.end()
        toks.append([m.group(1), unit, m.start(), end, "+" if m.group(2) else ""])
    for a, b in zip(toks[-2::-1], toks[:0:-1]):
        gap = t[a[3]:b[2]].strip().lower()
        if not a[1] and (gap in _BACK and b[1] in ("g", "kg", "C", "mm", "other")
                         or gap in _LIST and b[1] in ("C", "mm")):
            a[1] = b[1]
    out, rest, last = Spec(), [], 0
    prev = None
    for tok in toks:
        n, unit, s, e, plus = tok
        if unit != "other":
            rest.append(t[last:s])
            last = e
        if unit in ("g", "kg"):
            joined = prev and prev[1] == unit and t[prev[3]:s].strip().lower() in _BACK
            if joined and out.weights:
                out.weights[-1] = f"{prev[0]}-{n}{plus} {unit}"
            else:
                _add(out.weights, f"{n}{plus} {unit}")
        elif unit == "?":
            _add(out.unclear, t[s:e])
        elif unit != "other":
            known = mapped is None or not mapped or n in mapped
            if unit or known:
                lab = f"{n}mm" if unit == "mm" or (not unit and parent.strip().casefold() in MM_PARENTS) else f"{n}C"
                if n not in out.counts:
                    out.counts.append(n)
                    out.labels.append(lab)
                    if not known:
                        out.unmapped.append(lab)
            else:
                _add(out.unclear, n)
        prev = tok
    rest.append(t[last:])
    words = [re.sub(r"^[\s/,&+·.-]+|[\s/,&+·-]+$", "", w) for w in rest]
    out.note = " · ".join(w for w in words if re.search(r"\w", w) and w.lower() not in ("to", "and"))
    return out


def _by_fruit(parent_df) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for p, spec in zip(parent_df["parent"], parent_df["spec"]):
        out.setdefault(str(p).strip().casefold(), set()).update(re.findall(r"\d+(?:\.\d+)?", str(spec)))
    return out


_CACHED = None


def mapped_counts(parent: str) -> set[str]:
    """The counts / sizes of this fruit in the mapping's Parent tab: a small list kept in memory, not rebuilt on a click."""
    global _CACHED
    from core import mapping_sheet
    if _CACHED is None:
        import streamlit as st

        from core import config

        @st.cache_data(ttl=config.master_cache_seconds(), show_spinner=False)
        def _load(sid: str) -> dict:
            try:
                return _by_fruit(mapping_sheet.load()[1])
            except Exception:  # noqa: BLE001
                return {}
        _CACHED = _load
    return _CACHED(mapping_sheet.sheet_id()).get(str(parent or "").strip().casefold(), set())


def add(parent: str, label: str, rows: list[dict], who: str) -> None:
    """Add one count / size ('72C') to the mapping's Parent tab for each {origin, variety, kg}; who and when is kept in the
    app's own tab Spec_Added."""
    from core import config, mapping_sheet
    from core.schema import SPEC_ADDED
    from core.sheets import get_backend
    mapping_sheet.add_spec(parent, label, rows)
    now = config.now_ist().strftime("%Y-%m-%d %H:%M")
    get_backend().append_dicts(SPEC_ADDED, [{"Parent SKU": parent, "Variety": r["variety"], "Origin": r["origin"],
                                             "Spec": label, "Origin Lot": f"{r['kg']:g} kg", "Added by": who,
                                             "Added at": now} for r in rows])
    mapping_sheet.clear_cache()
    if _CACHED is not None:
        _CACHED.clear()


def to_check(text, parent: str) -> tuple[str, list[str]]:
    """(what is wrong in a few words, the counts that could be added to the list); ('', []) = fine. Only for a fruit with
    counts in the mapping (Longan 'double gold' is never flagged) and not for Grapes, which go by colour / name (user, 24 Dec;
    secret `spec_check_skip`)."""
    from core import config
    skip = config.get("spec_check_skip", ["Grapes"]) or []
    have = set() if parent.strip().casefold() in {str(x).casefold() for x in skip} else mapped_counts(parent)
    if not have or not str(text or "").strip():
        return "", []
    r = read(text, have, parent)
    mm = parent.strip().casefold() in MM_PARENTS
    plain = [f"{x}mm" if mm else f"{x}C" for x in r.unclear if re.fullmatch(r"\d+(?:\.\d+)?", x)]
    if r.unmapped or r.unclear:
        return f"{', '.join(r.unmapped + r.unclear)} is not in our {parent} specs", r.unmapped + plain
    if not r.counts:
        return ("Only grams typed, no spec" if r.weights else "No spec typed"), []
    return "", []
