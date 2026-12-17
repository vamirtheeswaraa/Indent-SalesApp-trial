"""Pre-Production Actual (25 Nov, trial): what goes onto the grading tables.

Inspired by the team's "BLR_Production Actual Master" sheet (tab BLR_ProdTracking, columns C-L).
One entry = one fruit lot on one table: Parent SKU, Origin, Variety, Brand, Size, box kg, pieces per
box, table, boxes moved and the stock it came from. Saved to the app's own tab PREPROD_ENTRIES
(the team's sheet is never written).

Dropdown lists = New Mapping sheet Parent tab + the values seen in the team's sheet (SEED) + every
value saved here before (so a new brand typed once shows next time)."""
from __future__ import annotations

import re
import queue
import threading
import time
import uuid
from datetime import timedelta

import pandas as pd

from core import config
from core.models import to_number
from core.schema import BRAND_MASTER, GRADING_EXECUTIVES, PREPROD_ENTRIES

STOCK_TYPES = ["Unused Vendor Lot", "Returns", "MT Ready Leftover"]  # still valid in saved rows
STOCK_CHOICES = list(STOCK_TYPES)  # 26 Nov evening (user): Returns + MT Ready Leftover back in
COLS = ["origin", "variety", "brand", "size", "box_kg", "pcs"]

# Values read from BLR_ProdTracking (24-25 Nov), names cleaned (mandrin -> Mandarin, enay -> Envy …).
SEED = [
    ("Kiwi", "", "Gold", "Zespri", "", 5.6, 59),
    ("Kiwi", "", "Green", "", "33mm", 10, 100),
    ("Blueberry", "", "", "Beta", "16mm", 1.5, 12),
    ("Grapes", "China", "Crimson Red", "", "22mm+", 6, None),
    ("Grapes", "China", "Red Globe", "", "22mm+", 6.5, None),
    ("Avocado", "", "", "Asli", "16C", 4, 16),
    ("Avocado", "", "", "Asli", "24C", 4, 24),
    ("Avocado", "", "", "Asli", "26C", 4, 26),
    ("Grapefruit", "", "", "", "50C", 16, 50),
    ("Apple", "NZ", "Gala", "Envy", "30C", 10, 30),
    ("Apple", "", "Gala", "", "90C", 17.5, 90),
    ("Apple", "", "Gala", "", "113C", 18, 113),
    ("Apple", "", "Granny Smith", "", "120C", 18, 120),
    ("Apple", "", "Queen", "", "120C", 18, 120),
    ("Mandarin", "Australia", "", "Gold Fresh", "80C", 9, 80),
    ("Mandarin", "Australia", "", "Gold Fresh", "88C", 9, 88),
    ("Orange", "", "", "Alliance", "80C", 15, 80),
]

_ALIASES = {"bb": "blueberry", "blueberries": "blueberry", "mandrin": "mandarin", "grape fruit": "grapefruit",
            "kiwi gold": "kiwi", "kiwi green": "kiwi", "kiwi sungold": "kiwi", "c.r grapes": "grapes"}


BOX_ONLY = {"blueberry"}   # counted only in boxes / trays: no pieces per box (user 25 Nov)


def box_only(parent) -> bool:
    return pkey(parent) in BOX_ONLY


def pkey(parent) -> str:
    s = re.sub(r"\s+", " ", str(parent or "").strip().lower())
    return _ALIASES.get(s, s)


_COUNTRY = {"newzealand": "NZ", "new zealand": "NZ", "nz": "NZ"}   # 26 Nov (user): NZ = NewZealand


def country(v) -> str:
    """One name per country ('NewZealand' / 'New Zealand' -> 'NZ')."""
    s = _t(v)
    return _COUNTRY.get(s.casefold(), s)


def _t(v) -> str:
    s = str(v or "").strip()
    return "" if s.lower() in {"nan", "none"} else re.sub(r"\s+", " ", s)


def clean_size(v) -> str:
    """'30 C' / '24c' -> '30C', '16 mm' -> '16mm', '22 mm+ dia' -> '22mm+'."""
    s = _t(v)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*c", s, flags=re.I)
    if m:
        return f"{m.group(1)}C"
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm\s*(\+)?.*", s, flags=re.I)
    if m:
        return f"{m.group(1)}mm{m.group(2) or ''}"
    return s


def count_of(size: str) -> int | None:
    """Pieces per box from a count size ('30C' -> 30); None for mm / other sizes."""
    m = re.fullmatch(r"(\d+)C", clean_size(size))
    return int(m.group(1)) if m else None


def _num(v):
    """A positive number, else None (blank, text, NaN)."""
    try:
        n = float(to_number(v))
    except (TypeError, ValueError):
        return None
    return n if n == n and n > 0 else None


def option_rows(parent: str, parent_tab: pd.DataFrame | None, saved: pd.DataFrame | None,
                brand_tab: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every known combination for this parent (origin, variety, brand, size, box_kg, pcs)."""
    k, rows = pkey(parent), []
    if brand_tab is not None and not brand_tab.empty:
        for r in brand_tab[brand_tab["Parent SKU"].map(pkey) == k].to_dict("records"):
            rows.append({"origin": country(r.get("Origin")), "variety": "", "brand": _t(r.get("Brand")),
                         "size": "", "box_kg": None, "pcs": None, "src": "brand"})   # 12 Dec: fruit + origin
    for p, o, v, b, s, kg, pcs in SEED:
        if pkey(p) == k:   # brands now come from the Brand_Master tab (26 Nov), seeded with these
            rows.append({"origin": o, "variety": v, "brand": "", "size": s, "box_kg": kg, "pcs": pcs})
    if parent_tab is not None and not parent_tab.empty:
        for r in parent_tab[parent_tab["parent"].map(pkey) == k].to_dict("records"):
            for s in [x.strip() for x in str(r.get("spec") or "").split(",") if x.strip()] or [""]:
                size = clean_size(s if not re.fullmatch(r"\d+", s) else f"{s}C")
                rows.append({"origin": country(r.get("country")), "variety": _t(r.get("grade")), "brand": "",
                             "size": size, "box_kg": _num(r.get("box_kg")), "pcs": count_of(size), "src": "map"})
    if saved is not None and not saved.empty:
        for r in saved[saved["parent_sku"].map(pkey) == k].to_dict("records"):
            rows.append({"origin": country(r.get("origin")), "variety": _t(r.get("variety")),
                         "brand": _t(r.get("brand")), "size": clean_size(r.get("size")),
                         "box_kg": _num(r.get("box_kg")), "pcs": _num(r.get("pcs_per_box"))})
    df = pd.DataFrame(rows, columns=COLS + ["src"])
    df["src"] = df["src"].fillna("")
    for c in ("origin", "variety", "brand", "size"):
        df[c] = df[c].map(_t)
    df["origin"] = df["origin"].map(country)
    from core.mapping_sheet import plain_variety       # 3 Dec (user): NZ grades only for Gala
    df["variety"] = [plain_variety(o, v) for o, v in zip(df["origin"], df["variety"])]
    df = mapped_only(df)
    if k in TRAY:      # 27 Nov (user): a blueberry tray is always 12 punnets = 1.5 kg ("12 pcs tray" in the master)
        kg, pcs = TRAY[k]
        df["box_kg"] = [kg if not _num(x) else x for x in df["box_kg"]]
        df["pcs"] = [pcs if not _num(x) else x for x in df["pcs"]]
    return _graded_only(df)


def mapped_only(df: pd.DataFrame) -> pd.DataFrame:
    """12 Dec (user): when the New Mapping Parent tab has this fruit, Origin and Variety come only from it
    (Avocado: Kenya, Tanzania · Hass). Other rows (old lots, the team seed) are kept only when their origin and
    variety are mapped; brand rows only need a mapped origin (or none). No mapping for the fruit: all kept."""
    m = df[df["src"] == "map"]
    if m.empty:
        return df.drop(columns="src")
    pairs = {(o.casefold(), v.casefold()) for o, v in zip(m["origin"], m["variety"])}
    origins = {o for o, _ in pairs}
    keep = []
    for r in df.to_dict("records"):
        o, v = r["origin"].casefold(), r["variety"].casefold()
        if r["src"] == "map":
            keep.append(True)
        elif r["src"] == "brand":
            keep.append(not o or o in origins)
        else:
            keep.append(o in origins and (not v or (o, v) in pairs))
    return df[keep].drop(columns="src").reset_index(drop=True)


TRAY = {"blueberry": (1.5, 12)}
BRAND_NEEDED = {"blueberry"}    # 27 Nov (user): blueberry goes by its brand name (country not specific)


def _size_key(s: str):
    m = re.match(r"\d+(?:\.\d+)?", s)
    return (float(m.group(0)) if m else 1e9, s)


GRADED_ONLY = {"nz"}      # 27 Nov (user): New Zealand has Gala HG / SG / XF ..., never a plain "Gala"


def _graded_only(df: pd.DataFrame) -> pd.DataFrame:
    """For these countries drop a plain variety ('Gala') when the same country has graded ones ('Gala HG')."""
    if df.empty:
        return df
    drop = []
    for o in {x for x in df["origin"] if x.casefold() in GRADED_ONLY}:
        vs = {v.casefold() for v in df.loc[df["origin"] == o, "variety"] if v}
        plain = {v for v in vs if any(w.startswith(v + " ") for w in vs)}
        drop += list(df.index[(df["origin"] == o) & df["variety"].str.casefold().isin(plain)])
    return df.drop(index=drop).reset_index(drop=True) if drop else df


def _match(df: pd.DataFrame, **picked) -> pd.DataFrame:
    """Rows that fit every pick. Per column: exact rows first; rows that leave that column blank
    (e.g. a size known without a country) only when no row names the pick. Never falls back to all."""
    out = df
    for col, val in picked.items():
        if not val:
            continue
        exact = out[out[col].str.casefold() == str(val).casefold()]
        out = exact if not exact.empty else out[out[col] == ""]
    return out


def choices(df: pd.DataFrame, col: str, **picked) -> list[str]:
    """Values for one dropdown, only from rows that fit what is already picked (26 Nov: strict)."""
    seen, out = set(), []
    for v in _match(df, **picked)[col]:
        if v and v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return out


def defaults(df: pd.DataFrame, **picked) -> tuple[float | None, int | None]:
    """Box kg and pieces per box for the picked origin / variety / brand / size."""
    sub = _match(df, **picked)
    kg = next((float(x) for x in sub["box_kg"] if _num(x)), None)
    pcs = count_of(picked.get("size", "")) or next((int(float(x)) for x in sub["pcs"] if _num(x)), None)
    return kg, pcs


def box_weights(df: pd.DataFrame, **picked) -> list[float]:
    """Every box weight the master holds for the picked SKU (27 Nov: Avocado 4 kg and 10 kg, 6 / 6.7 ...).
    More than one -> the user says which box it was; never a random one."""
    out = []
    for x in _match(df, **picked)["box_kg"]:
        n = _num(x)
        if n and float(n) not in out:
            out.append(float(n))
    return sorted(out)


def brands(df: pd.DataFrame, origin: str = "", variety: str = "", size: str = "") -> list[str]:
    """Brands of this SKU (fruit + origin + variety + size). A brand row fits when each of its columns
    equals the pick or is blank (blank = any); brands that name the pick exactly come first."""
    rows = df[df["brand"] != ""]
    picked = {"origin": origin}      # 12 Dec (user): a brand belongs to its fruit + origin, any variety / size
    scored = []
    for r in rows.to_dict("records"):
        score, ok = 0, True
        for col, val in picked.items():
            have = str(r.get(col) or "")
            if have and val and have.casefold() != val.casefold():
                ok = False
                break
            score += bool(have and val)
        if ok:
            scored.append((-score, r["brand"]))
    seen, out = set(), []
    for _, b in sorted(scored, key=lambda x: x[0]):
        if b.casefold() not in seen:
            seen.add(b.casefold())
            out.append(b)
    return out


def brand_rows_from_seed() -> list[dict]:
    """Start rows for the Brand_Master tab: every brand seen in the team's sheet."""
    return [{"Parent SKU": p, "Origin": o, "Variety": v, "Size": s, "Brand": b, "Added by": "team sheet",
             "Added at": ""} for p, o, v, b, s, _kg, _pcs in SEED if b]


def read_brands(backend=None) -> pd.DataFrame:
    from core import store_settings
    df = store_settings._read(backend, BRAND_MASTER)
    cols = ["Parent SKU", "Origin", "Variety", "Size", "Brand"]
    if df.empty or "Brand" not in df.columns:
        return pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return df


def new_brand_rows(entries: list[dict], brand_tab: pd.DataFrame | None, user: str, stamp: str) -> list[dict]:
    """Brands in these entries that the Brand_Master tab does not hold for that exact SKU yet."""
    have = set()
    if brand_tab is not None and not brand_tab.empty:
        for r in brand_tab.to_dict("records"):
            have.add((pkey(r.get("Parent SKU")), country(r.get("Origin")).casefold(), _t(r.get("Variety")).casefold(),
                      clean_size(r.get("Size")).casefold(), _t(r.get("Brand")).casefold()))
    out = []
    for e in entries:
        b = _t(e.get("brand"))
        key = (pkey(e.get("parent_sku")), country(e.get("origin")).casefold(), _t(e.get("variety")).casefold(),
               clean_size(e.get("size")).casefold(), b.casefold())
        if b and key not in have:
            have.add(key)
            out.append({"Parent SKU": _t(e.get("parent_sku")), "Origin": country(e.get("origin")),
                        "Variety": _t(e.get("variety")), "Size": clean_size(e.get("size")), "Brand": b,
                        "Added by": user, "Added at": stamp})
    return out


def read_executives(backend=None) -> pd.DataFrame:
    """Grading executives per city (27 Nov): tab Grading_Executives (City, Name)."""
    from core import store_settings
    df = store_settings._read(backend, GRADING_EXECUTIVES)
    if df.empty or "Name" not in df.columns or "City" not in df.columns:
        return pd.DataFrame(columns=["City", "Name"])
    return df


def executives(tab: pd.DataFrame | None, city: str) -> list[str]:
    """Names onboarded for this city only (a name of another city is never offered)."""
    if tab is None or tab.empty:
        return []
    c = _t(city).casefold()
    seen, out = set(), []
    for r in tab.to_dict("records"):
        n = _t(r.get("Name"))
        if n and _t(r.get("City")).casefold() == c and n.casefold() not in seen:
            seen.add(n.casefold())
            out.append(n)
    return sorted(out, key=str.casefold)


def valid_name(name) -> bool:
    """A person's name needs at least one letter ("2.3" or "45" is refused)."""
    return bool(re.search(r"[^\W\d_]", _t(name)))


def remove_executive(backend, city: str, name: str) -> int:
    """Delete this city's rows of that name from Grading_Executives (1 Dec). Returns rows removed."""
    from core import indents
    values = backend.read_values(GRADING_EXECUTIVES)
    if not values:
        return 0
    head = [_t(h).casefold() for h in values[0]]
    if "city" not in head or "name" not in head:
        return 0
    ci, ni = head.index("city"), head.index("name")
    c, n = _t(city).casefold(), _t(name).casefold()
    rows = [i + 1 for i, r in enumerate(values) if i > 0
            and _t(r[ci] if ci < len(r) else "").casefold() == c
            and _t(r[ni] if ni < len(r) else "").casefold() == n]
    for r in sorted(rows, reverse=True):
        backend.delete_rows(GRADING_EXECUTIVES, r, r)
    if rows:
        indents.clear_cache()
    return len(rows)


def add_executive(backend, city: str, name: str, user: str) -> bool:
    """Onboard one name for a city right away (the ＋ Add name option). False when it is already there."""
    row = new_executive_rows([{"city": city, "executive": name}], read_executives(backend), user, config.now_iso())
    if not row:
        return False
    backend.append_dicts(GRADING_EXECUTIVES, row)
    try:
        from core import indents
        indents.clear_cache()
    except Exception:  # noqa: BLE001
        pass
    return True


def size_weights(df: pd.DataFrame, **picked) -> dict[str, list[float]]:
    """Box weights per spec for the picked origin / variety ('60C' -> [10.0])."""
    return {s: box_weights(df, **picked, size=s) for s in sorted(choices(df, "size", **picked), key=_size_key)}


def new_executive_rows(entries: list[dict], tab: pd.DataFrame | None, user: str, stamp: str) -> list[dict]:
    have = set()
    if tab is not None and not tab.empty:
        have = {(_t(r.get("City")).casefold(), _t(r.get("Name")).casefold()) for r in tab.to_dict("records")}
    out = []
    for e in entries:
        key = (_t(e.get("city")).casefold(), _t(e.get("executive")).casefold())
        if key[1] and key not in have:
            have.add(key)
            out.append({"City": _t(e.get("city")), "Name": _t(e.get("executive")), "Added by": user,
                        "Added at": stamp})
    return out


def entry_errors(e: dict) -> list[str]:
    errs = []
    if not e.get("parent_sku"):
        errs.append("Fruit")
    if not e.get("size"):
        errs.append("Spec size")
    if pkey(e.get("parent_sku")) in BRAND_NEEDED and not _t(e.get("brand")):
        errs.append("Brand name")
    if not _num(e.get("box_kg")):
        errs.append("Box kg")
    from core.processed import PIECE_ONLY           # 11 Dec: Kiwi is sold in pieces; MT kg needs the count
    if pkey(e.get("parent_sku")) in PIECE_ONLY and not _num(e.get("pcs_per_box")):
        errs.append("Pcs/box")
    if not _t(e.get("executive")):
        errs.append("Executive name")
    if not e.get("table_no"):
        errs.append("Table number")
    if not _num(e.get("boxes_moved")):
        errs.append("Number of boxes")
    if e.get("stock_type") not in STOCK_TYPES:
        errs.append("Stock")
    return errs


# ---- 7 Dec (user): Add saves the line at once, in the background, so the page never waits -------------
_jobs: "queue.Queue[str]" = queue.Queue()
_state: dict[str, dict] = {}          # entry_id -> {entry, user, backend, state: saving / saved / failed, error, at}
_state_lock = threading.Lock()
_worker: list = [None]


def _run_jobs() -> None:
    """One worker for the whole app: lines added close together go to the sheet in one write."""
    while True:
        batch = [_jobs.get()]
        while True:
            try:
                batch.append(_jobs.get_nowait())
            except queue.Empty:
                break
        groups: dict[str, list[dict]] = {}
        with _state_lock:
            for eid in batch:
                s = _state.get(eid)
                if s and s["state"] == "saving":
                    groups.setdefault(s["user"], []).append(s)
        for user, items in groups.items():
            try:
                stamp = config.now_iso()
                items[0]["backend"].append_dicts(PREPROD_ENTRIES, [
                    {"saved_at": stamp, "saved_by": user, **x["entry"]} for x in items])
                new = ("saved", "")
            except Exception as e:  # noqa: BLE001 - kept on the page as "not saved", with Retry
                new = ("failed", str(e) or type(e).__name__)
            with _state_lock:
                for x in items:
                    x["state"], x["error"] = new
            if new[0] == "saved":
                _after_save(items[0]["backend"], [x["entry"] for x in items], user, stamp, strict=False)


def pcs_to_boxes(n_pcs, pcs_per_box) -> float:
    """12 Dec (user): Returns typed in pieces are saved as part boxes (pieces / pcs per box), so kg, the sum
    check and every report work as for boxes; the pieces typed are kept in `loose_pcs`."""
    n, per = _num(n_pcs), _num(pcs_per_box)
    return round(n / per, 6) if n and per else 0.0


def add_later(backend, entry: dict, user: str) -> str:
    """Queue one line for saving and return its entry_id at once (the page shows it straight away)."""
    eid = uuid.uuid4().hex[:10]
    with _state_lock:
        _state[eid] = {"entry": {**entry, "entry_id": eid}, "user": user, "backend": backend, "state": "saving",
                       "error": "", "at": config.now_iso()}
        if _worker[0] is None or not _worker[0].is_alive():
            _worker[0] = threading.Thread(target=_run_jobs, daemon=True, name="preprod-save")
            _worker[0].start()
    _jobs.put(eid)
    return eid


def waiting(city: str, day_iso: str, in_sheet: set) -> list[dict]:
    """Lines added on this server that the sheet read does not show yet (saving, just saved or failed),
    oldest first: {entry, user, state, error, at}. Lines the sheet already shows are forgotten."""
    cut = (config.now_ist() - timedelta(hours=18)).isoformat()
    out = []
    with _state_lock:
        for eid in list(_state):
            s = _state[eid]
            if (s["state"] == "saved" and eid in in_sheet) or s["at"] < cut:
                del _state[eid]
            elif eid not in in_sheet and str(s["entry"].get("city", "")) == city \
                    and str(s["entry"].get("production_date", ""))[:10] == day_iso:
                out.append(s)
    return sorted(out, key=lambda s: s["at"])


def retry(eid: str) -> None:
    with _state_lock:
        s = _state.get(eid)
        if not s or s["state"] != "failed":
            return
        s["state"], s["error"] = "saving", ""
        if _worker[0] is None or not _worker[0].is_alive():
            _worker[0] = threading.Thread(target=_run_jobs, daemon=True, name="preprod-save")
            _worker[0].start()
    _jobs.put(eid)


def forget(eid: str) -> None:
    with _state_lock:
        if _state.get(eid, {}).get("state") == "failed":
            del _state[eid]


def flush(ids, seconds: float = 15) -> bool:
    """Wait until these lines have reached the sheet (before a saved line is corrected). False = still not."""
    end = time.time() + seconds
    while time.time() < end:
        with _state_lock:
            if not any(_state.get(i, {}).get("state") == "saving" for i in ids):
                return not any(_state.get(i, {}).get("state") == "failed" for i in ids)
        time.sleep(0.3)
    return False


def _after_save(backend, entries: list[dict], user: str, stamp: str, strict: bool = True) -> None:
    try:
        add = new_brand_rows(entries, read_brands(backend), user, stamp)
        if add:
            backend.append_dicts(BRAND_MASTER, add)
    except Exception:  # noqa: BLE001  (brand list is a help, never blocks the save)
        pass
    try:
        add = new_executive_rows(entries, read_executives(backend), user, stamp)
        if add:
            backend.append_dicts(GRADING_EXECUTIVES, add)
    except Exception:  # noqa: BLE001  (the name list is a help, never blocks the save)
        pass
    from core import processed2
    try:                                 # the Production_Tracking_2 tab + that city's production tab (17 Dec:
        processed2.publish_soon(backend, {e.get("city") for e in entries})   # background, at most once a minute)
    except Exception:  # noqa: BLE001
        if strict:
            raise
    from core import indents
    try:
        indents.clear_cache()
    except Exception:  # noqa: BLE001
        pass


def save(backend, entries: list[dict], user: str) -> int:
    stamp = config.now_iso()
    rows = [{"entry_id": uuid.uuid4().hex[:10], "saved_at": stamp, "saved_by": user, **e} for e in entries]
    if rows:
        backend.append_dicts(PREPROD_ENTRIES, rows)
        _after_save(backend, entries, user, stamp)
    return len(rows)


def update_entries(backend, changes: dict[str, dict], user: str) -> int:
    """27 Nov: correct saved lines in place (executive / table_no / boxes_moved), found by entry_id."""
    if not changes:
        return 0
    backend._header(PREPROD_ENTRIES)          # makes sure newer columns (executive) exist
    values = backend.read_values(PREPROD_ENTRIES)
    if not values:
        return 0
    head = [str(h).strip().casefold() for h in values[0]]
    col = head.index("entry_id") if "entry_id" in head else 0
    n = 0
    for row_no, r in enumerate(values[1:], start=2):
        eid = str(r[col]).strip() if len(r) > col else ""
        if eid in changes:
            backend.update_cells(PREPROD_ENTRIES, row_no, changes[eid])
            n += 1
    if n:
        stamp = config.now_iso()
        city_of: dict = {}
        try:
            city_of = {str(r[col]).strip(): (r[head.index("city")] if "city" in head and len(r) > head.index("city")
                                             else "") for r in values[1:] if len(r) > col}
            add = new_executive_rows([{"city": city_of.get(e, ""), "executive": c.get("executive", "")}
                                      for e, c in changes.items()], read_executives(backend), user, stamp)
            if add:
                backend.append_dicts(GRADING_EXECUTIVES, add)
        except Exception:  # noqa: BLE001
            pass
        try:                         # 17 Dec: was `tracking_sheet.publish`, a module that does not exist, so a
            from core import processed2      # corrected line never reached the production tabs until the next save
            processed2.publish_soon(backend, ({city_of.get(e, "") for e in changes} - {""}) or None)
        except Exception:  # noqa: BLE001
            pass
        try:
            from core import indents
            indents.clear_cache()
        except Exception:  # noqa: BLE001
            pass
    return n


def delete_entries(backend, ids: list[str]) -> int:
    """27 Nov: take saved lines out entirely (an item cannot stay at 0 boxes)."""
    want = {str(i) for i in ids if str(i)}
    if not want:
        return 0
    values = backend.read_values(PREPROD_ENTRIES)
    if not values:
        return 0
    head = [str(h).strip().casefold() for h in values[0]]
    col = head.index("entry_id") if "entry_id" in head else 0
    rows = [n for n, r in enumerate(values[1:], start=2) if len(r) > col and str(r[col]).strip() in want]
    for n in sorted(rows, reverse=True):          # bottom first, so the row numbers above stay right
        backend.delete_rows(PREPROD_ENTRIES, n, n)
    if rows:
        for fn in ("tracking", "cache"):
            try:
                if fn == "tracking":         # 17 Dec: was the missing `tracking_sheet` module (see update_entries)
                    from core import processed2
                    processed2.publish_soon(backend)
                else:
                    from core import indents
                    indents.clear_cache()
            except Exception:  # noqa: BLE001
                pass
    return len(rows)


VIEW = {"production_date": "Date", "city": "City", "parent_sku": "Fruit", "origin": "Origin", "variety": "Variety",
        "brand": "Brand", "size": "Spec", "box_kg": "Box kg", "pcs_per_box": "Pcs/box", "executive": "Executive",
        "table_no": "Table", "boxes_moved": "Boxes", "stock_type": "Stock", "saved_by": "By"}


def view(saved: pd.DataFrame, day: str | None = None, city: str | None = None) -> pd.DataFrame:
    """Saved entries for a date (ISO) / city, with short column names and Kg on table."""
    cols = list(VIEW.values()) + ["Kg on table"]
    if saved is None or saved.empty or "production_date" not in saved.columns:
        return pd.DataFrame(columns=cols)
    d = saved.copy()
    d["production_date"] = d["production_date"].astype(str).str[:10]
    if day:
        d = d[d["production_date"] == day]
    if city:
        d = d[d["city"].astype(str) == city]
    for c in VIEW:
        if c not in d.columns:
            d[c] = ""
    out = d[list(VIEW)].rename(columns=VIEW)
    out["Kg on table"] = [round((_num(a) or 0) * (_num(b) or 0), 2) for a, b in zip(out["Box kg"], out["Boxes"])]
    return out.reset_index(drop=True)


def read(backend=None) -> pd.DataFrame:
    from core import store_settings
    df = store_settings._read(backend, PREPROD_ENTRIES)
    return df if not df.empty else pd.DataFrame(columns=["parent_sku"])
