"""26 Dec (user: "any new sheet given to you, this is the pattern needed"): the common look of every tab the app
writes for the teams, taken from the Mumbai "Auto" tab of MUM_Production Actual Master:

- Google Sans Code 7 pt, bold heads, centred, black borders, frozen head, dates as d-m-yy, % as 0%;
- head colours: yellow = entries, blue = who / when, amber = left over / converted, light blue = GT, pink = dump,
  purple = worked out, black = efficiency (green above 92 %, orange 85-92 %, red below);
- coloured dropdown chips (facility, type, fruit, unit, status);
- the whole tab locked: only the app (and the owner's login) can edit it;
- the last four columns say who entered the row and when, and who last changed it and when.

A new tab is a list of `Col`; `apply()` does the rest. It writes the heads and the look only, never the rows."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

FONT, SIZE = "Google Sans Code", 7
LOCK_NOTE = "Written by the MT Indent app only"

YELLOW, BLUE, AMBER, GT, DUMP, CALC, BLACK = ("#ffff00", "#0000ff", "#ffe599", "#9fc5e8", "#ead1dc", "#b4a7d6",
                                              "#000000")
GREEN = "#6aa84f"                       # 29 Dec (user): the MT Efficiency head of "Auto Returns"
WHITE_TEXT = (BLUE, BLACK)

# (chip colour, text colour). 26 Dec (user: "match the colour palette of the Mumbai sheet ... Manual"): the
# common names (stock type, fruit, origin, variety, brand, unit) take the colours of the Mumbai "Manual" tab of
# MUM_Production Actual Master in every city; only the facilities are each city's own.
FRUIT = {"Apple": ("#dce9cb", "#2c481f"), "Kiwi": ("#ddebff", "#2a3243"), "Mandarin": ("#dbeeef", "#133819"),
         "Blueberry": ("#c0e1ff", "#3f4170"), "Grapes": ("#bbe1ba", "#3f4528"), "Avocados": ("#bac9e5", "#131d38"),
         "Lemon": ("#ccddcc", "#20444f"), "Orange": ("#ffc8aa", "#753800"), "Pear": ("#9fbbe6", "#000000"),
         "Dragon": ("#473822", "#ffe5a0"), "Plum": ("#ffc8aa", "#753800"), "Longan": ("#bfe1f6", "#0a53a8"),
         "Grape fruit": ("#d4edbc", "#11734b"), "Litchi": ("#bfe1f6", "#0a53a8")}
ORIGIN = {"Poland": ("#d5deeb", "#383a3c"), "Turkey": ("#ebe6db", "#4c535e"), "Iran": ("#acc6de", "#363f32"),
          "China": ("#dacdbb", "#444d5f"), "Peru": ("#c6b09a", "#383a3c"), "Tanzania": ("#839397", "#1d2715"),
          "RSA": ("#ad9a7f", "#2d2d2d"), "Chile": ("#d2dbe9", "#000000"), "SA": ("#ffc8aa", "#753800"),
          "Thailand": ("#ffcfc9", "#b10202")}
VARIETY = {"Gala": ("#dbceff", "#423671"), "RD": ("#dbe5ff", "#3e4186"), "Granny": ("#cbe6ff", "#254495"),
           "-": ("#c7cdff", "#4b3c74"), "Mandarin": ("#b7ccfa", "#433d84"), "Crimson red": ("#a6d3ff", "#363871"),
           "Shine Muscat": ("#c4beff", "#3a3d80"), "Granny Smith": ("#acb3f7", "#3a2c70"),
           "Red Globe": ("#ffcfc9", "#b10202"), "Valencia": ("#6db0e4", "#000000"),
           "Green Beuty": ("#bfe1f6", "#0a53a8"), "kandia": ("#753800", "#ffc8aa"), "Fountain": ("#5a3286", "#e5cff2"),
           "Packhem": ("#c6dbe1", "#215a6c"), "Star ruby": ("#3d3d3d", "#e5e5e5")}
BRAND = {"Sunsad": ("#ffd5cc", "#842e2e"), "Seeker": ("#ff9c86", "#6a2723"), "Erikci": ("#e8cff7", "#682b45"),
         "Farmerkola": ("#ffb7b2", "#751a14"), "White Crate": ("#dcd3ff", "#3a367a"),
         "Good Farmer": ("#d7b1ee", "#4b1528"), "Beta": ("#eda789", "#6a2516"), "-": ("#df796a", "#44131b"),
         "Fountain Fresh": ("#da6464", "#271d1b"), "Unifruity": ("#aa5447", "#ffede6"),
         "Alliance Fruit": ("#f7d097", "#000000"), "Cordillera": ("#ffcfc9", "#b10202"),
         "Fresh Apple": ("#e6cff2", "#5a3286"), "kandia": ("#753800", "#ffc8aa"), "D.F.T": ("#e6cff2", "#5a3286"),
         "MINI": ("#bfe1f6", "#0a53a8"), "Red fruit": ("#215a6c", "#c6dbe1"), "Red carate": ("#d4edbc", "#11734b"),
         "Punchmama": ("#ffc8aa", "#753800"), "Eat fresh": ("#d4edbc", "#11734b"), "De kaur": ("#bfe1f6", "#0a53a8"),
         "Creatori": ("#ffcfc9", "#b10202"), "Golden Ridge": ("#ffe5a0", "#473821"), "Barff": ("#11734b", "#d4edbc"),
         "Appolenia": ("#0a53a8", "#bfe0f6"), "Red White Box": ("#ffc8aa", "#753800"),
         "Avo Africa": ("#bfe1f6", "#0a53a8"), "Green box": ("#ffc8aa", "#753800"), "Phulimax": ("#753800", "#ffc8aa"),
         "Freudanhoff": ("#215a6c", "#c6dbe1"), "Jabulani": ("#473822", "#ffe5a0"), "Bialski": ("#0a53a8", "#bfe0f6"),
         "Ana": ("#d4edbc", "#11734b")}
TYPE = {"Unused Vendor Lot": ("#0a53a8", "#bfe0f6"), "Returns": ("#ffe5a0", "#473821"),
        "MT Ready Leftover": ("#11734b", "#d4edbc")}
UNIT = {"Pcs": ("#dce9cb", "#2c481f"), "KG": ("#ddebff", "#2a3243"), "Punnets": ("#e6cff2", "#5a3286"),
        "Packs": ("#ffe5a0", "#473821"), "Boxes": ("#c6dbe1", "#215a6c")}
KINDS = {"type": TYPE, "fruit": FRUIT, "origin": ORIGIN, "variety": VARIETY, "brand": BRAND, "unit": UNIT}


def _key(v) -> str:
    """'Avocado' = 'Avocados', 'Grapefruit' = 'Grape fruit', capitals and spaces ignored."""
    k = "".join(str(v).split()).casefold()
    return k[:-1] if k.endswith("s") and len(k) > 3 else k


_KNOWN = {kind: {_key(n): c for n, c in d.items()} for kind, d in KINDS.items()}


def known_colour(value, kind: str = ""):
    """The Mumbai colour of a common name (None = not a common name: a facility, a new brand ...)."""
    for k in ([kind] if kind else list(KINDS)):
        c = _KNOWN.get(k, {}).get(_key(value))
        if c:
            return c
    return None


STATUS = {"Not started": ("#ffcfc9", "#b10202"), "In process": ("#ffe5a0", "#473821"),
          "Submitted": ("#d4edbc", "#11734b"), "Deleted": ("#e6e6e6", "#3d3d3d")}
FACILITY = [("#b10202", "#ffcfc9"), ("#11734b", "#d4edbc"), ("#0a53a8", "#bfe0f6"), ("#ffe5a0", "#473821"),
            ("#5a3286", "#e5cff2"), ("#753800", "#ffc8aa")]      # the city's facilities, in their order
OTHER = ("#e6e6e6", "#3d3d3d")


@dataclass
class Col:
    name: str
    colour: str = YELLOW
    width: int = 90
    kind: str = ""                         # "" | "date" | "time" | "pct"
    chips: dict = field(default_factory=dict)      # {value: (chip colour, text colour)}
    bands: bool = False                    # the efficiency colours


WHO = [Col("Entered at", BLUE, 125, "time"), Col("Entered by", BLUE, 115),
       Col("Last updated at", BLUE, 125, "time"), Col("Last updated by", BLUE, 115)]

_FORMAT = {"date": {"type": "DATE", "pattern": 'd"-"mm"-"yy'},
           "time": {"type": "DATE_TIME", "pattern": 'd"-"mm"-"yy h":"mm AM/PM'},
           "kg2": {"type": "NUMBER", "pattern": "0.00"}, "kg3": {"type": "NUMBER", "pattern": "0.000"},
           "pct": {"type": "PERCENT", "pattern": "0%"}}


def rgb(h: str) -> dict:
    h = h.lstrip("#")
    return {k: round(int(h[i:i + 2], 16) / 255, 4) for k, i in (("red", 0), ("green", 2), ("blue", 4))}


def _style(h: str) -> dict:
    return {"rgbColor": rgb(h)}


def serial(iso, day_only: bool = False):
    """A date / time as the number Google Sheets keeps ('' when blank or not a date): shows the same in every
    sheet, whatever its locale. The time is kept as written (IST)."""
    s = str(iso or "").strip()
    if not s:
        return ""
    try:
        t = datetime.fromisoformat(s[:10] if day_only else s).replace(tzinfo=None)
    except ValueError:
        return s
    d = t - datetime(1899, 12, 30)
    return d.days if day_only else round(d.days + d.seconds / 86400, 6)


def _a1(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def look(sheet_id: int, cols: list[Col], rules: int = 0, status_col: str = "") -> list[dict]:
    """The requests that give a tab its look; `rules` = colour rules it already has (replaced)."""
    n = len(cols)
    head = {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1}
    body = {"sheetId": sheet_id, "startRowIndex": 1}
    text = {"fontFamily": FONT, "fontSize": SIZE}
    line = {"style": "SOLID", "colorStyle": _style(BLACK)}
    mid = {"horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}
    out = [{"deleteConditionalFormatRule": {"sheetId": sheet_id, "index": 0}} for _ in range(rules)]
    out += [{"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                                       "fields": "gridProperties.frozenRowCount"}},
            {"repeatCell": {"range": {**body, "startColumnIndex": 0, "endColumnIndex": n},
                            "cell": {"userEnteredFormat": {**mid, "wrapStrategy": "CLIP", "textFormat": text,
                                                           "backgroundColorStyle": _style("#ffffff")}},
                            "fields": "userEnteredFormat"}},
            {"updateDimensionProperties": {"range": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": 0,
                                                     "endIndex": 1},
                                           "properties": {"pixelSize": 57}, "fields": "pixelSize"}}]
    for i, c in enumerate(cols):
        at = {"startColumnIndex": i, "endColumnIndex": i + 1}
        fg = "#ffffff" if c.colour in WHITE_TEXT else "#000000"
        out.append({"repeatCell": {"range": {**head, **at}, "cell": {"userEnteredFormat": {
            **mid, "wrapStrategy": "WRAP", "backgroundColorStyle": _style(c.colour),
            "textFormat": {**text, "bold": True, "foregroundColorStyle": _style(fg)}}},
            "fields": "userEnteredFormat"}})
        out.append({"updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
            "properties": {"pixelSize": c.width}, "fields": "pixelSize"}})
        if c.kind in _FORMAT:
            out.append({"repeatCell": {"range": {**body, **at},
                                       "cell": {"userEnteredFormat": {"numberFormat": _FORMAT[c.kind]}},
                                       "fields": "userEnteredFormat.numberFormat"}})
        if c.bands:
            a = f"{_a1(i)}2"
            for rule, colour in ((f'=AND(ISNUMBER({a}),{a}>0.92)', "#6aa84f"),
                                 (f'=AND(ISNUMBER({a}),{a}>=0.85)', "#e69138"),
                                 (f'=ISNUMBER({a})', "#ff0000")):
                out.append(_rule({**body, **at}, rule, {"backgroundColorStyle": _style("#cccccc"),
                                                        "textFormat": {"foregroundColorStyle": _style(colour)}}))
    names = [c.name for c in cols]
    if status_col in names:                # a line deleted in the app stays, greyed and struck through
        out.append(_rule({**body, "startColumnIndex": 0, "endColumnIndex": n},
                         f'=${_a1(names.index(status_col))}2="Deleted"',
                         {"textFormat": {"strikethrough": True, "foregroundColorStyle": _style("#999999")}}))
    out.append({"updateBorders": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "startColumnIndex": 0,
                                            "endColumnIndex": n},
                                  **{k: line for k in ("top", "bottom", "left", "right", "innerHorizontal",
                                                       "innerVertical")}}})
    at = 0                                 # the colour rules in this order, the efficiency bands first
    for r in out:
        if "addConditionalFormatRule" in r:
            r["addConditionalFormatRule"]["index"] = at
            at += 1
    return out


def _rule(rng: dict, formula: str, fmt: dict) -> dict:
    return {"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [rng], "booleanRule": {
        "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]}, "format": fmt}}}}


def dropdowns(sheet_id: int, cols: list[Col], coloured: bool = True) -> list[dict]:
    """The chips. Not strict: a name that is not in the list yet is written with a small warning mark."""
    out = []
    for i, c in enumerate(cols):
        if not c.chips:             # 29 Dec: columns moved: a dropdown left there by the column before is taken off
            out.append({"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "startColumnIndex": i,
                                                        "endColumnIndex": i + 1}}})
            continue
        values = []
        for v, (bg, fg) in c.chips.items():
            one = {"userEnteredValue": v}
            if coloured:
                one["dropdownStyle"] = {"backgroundColorStyle": _style(bg), "foregroundColorStyle": _style(fg)}
            values.append(one)
        rule = {"condition": {"type": "ONE_OF_LIST", "values": values}, "strict": False, "showCustomUi": True}
        if coloured:
            rule["customUiMode"] = "CHIP"
        out.append({"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "startColumnIndex": i,
                                                    "endColumnIndex": i + 1}, "rule": rule}})
    return out


# 26 Dec (user: "now it's looking plain ... all the different data can have different colors"): a name the app
# writes that is not in a column's dropdown yet (a new brand, origin, variety ...) used to show plain, with a
# warning mark. It is now added to the list with a colour of its own; the colours already there are kept.
PALETTE = [("#ffcfc9", "#b10202"), ("#d4edbc", "#11734b"), ("#bfe1f6", "#0a53a8"), ("#e6cff2", "#5a3286"),
           ("#ffe5a0", "#473821"), ("#ffc8aa", "#753800"), ("#c6dbe1", "#215a6c"), ("#b10202", "#ffcfc9"),
           ("#11734b", "#d4edbc"), ("#0a53a8", "#bfe0f6"), ("#5a3286", "#e5cff2"), ("#753800", "#ffc8aa"),
           ("#215a6c", "#c6dbe1"), ("#473821", "#ffe5a0")]
_CHIPS: dict = {}          # (spreadsheet id, tab id) -> {column: [the list's values, as Google keeps them]}


def chip_of(value: str, kind: str = "") -> dict:
    """One dropdown value with its colour: a common name takes its Mumbai colour; any other name gets one picked
    from it, the same in every city and tab (capital letters and extra spaces do not matter)."""
    import zlib
    bg, fg = known_colour(value, kind) or \
        PALETTE[(zlib.crc32(" ".join(str(value).split()).casefold().encode())) % len(PALETTE)]
    return {"userEnteredValue": str(value),
            "dropdownStyle": {"backgroundColorStyle": _style(bg), "foregroundColorStyle": _style(fg)}}


def grown(existing: list, values, kind: str = "") -> list | None:
    """The list with the names it lacks added at its end (None = nothing to change). With a `kind`, a common name
    already there whose colour is not its Mumbai colour is given it (26 Dec); other names keep theirs."""
    have = {str(v.get("userEnteredValue")) for v in existing or []}
    new = [v for v in dict.fromkeys(str(x).strip() for x in values if str(x if x is not None else "").strip())
           if v not in have]
    out, changed = [], False
    for v in existing or []:
        want = chip_of(v.get("userEnteredValue"), kind) if kind and known_colour(v.get("userEnteredValue"), kind) \
            else None
        if want and _hexes(v) != _hexes(want):
            v, changed = want, True
        out.append(v)
    return [*out, *(chip_of(v, kind) for v in new)] if (new or changed) else None


def _hexes(v: dict) -> tuple:
    st = v.get("dropdownStyle") or {}
    return tuple(tuple(round(float((st.get(k) or {}).get("rgbColor", {}).get(c, 0)) * 255)
                       for c in ("red", "green", "blue")) for k in ("backgroundColorStyle", "foregroundColorStyle"))


def _lists(ss, ws, columns: list[int]) -> dict:
    """The dropdown lists the tab has now (read once per restart; row 2 stands for its column)."""
    last = _a1(max(columns))
    meta = ss.fetch_sheet_metadata(params={
        "ranges": f"'{ws.title}'!A2:{last}2", "fields": "sheets.data.rowData.values.dataValidation"})
    cells = (((((meta.get("sheets") or [{}])[0].get("data") or [{}])[0].get("rowData") or [{}])[0]).get("values")
             or [])
    out = {}
    for i in columns:
        rule = (cells[i] if i < len(cells) else {}).get("dataValidation") or {}
        cond = rule.get("condition") or {}
        out[i] = list(cond.get("values") or []) if cond.get("type") in ("ONE_OF_LIST", None) else None
    return out


def grow_chips(ss, ws, columns: list[int], rows: list, base: dict | None = None,
               kinds: dict | None = None) -> int:
    """Add the names just written to the dropdowns of `columns` (0-based). `base` = the lists when the app itself
    made them (no read). A column whose dropdown is not a plain list (e.g. a range) is left alone. Returns how many
    columns were changed; never touches a cell's value."""
    key = (getattr(ss, "id", ""), ws.id)
    if key not in _CHIPS:
        _CHIPS[key] = base if base is not None else _lists(ss, ws, columns)
    known, out, new = _CHIPS[key], [], {}
    for i in columns:
        if known.get(i) is None:
            continue
        more = grown(known[i], (r[i] for r in rows if i < len(r)), (kinds or {}).get(i, ""))
        if more:
            new[i] = more
            out.append({"setDataValidation": {
                "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": i, "endColumnIndex": i + 1},
                "rule": {"condition": {"type": "ONE_OF_LIST", "values": more}, "strict": False,
                         "showCustomUi": True, "customUiMode": "CHIP"}}})
    if out:
        _send(ss, out)
        known.update(new)
    return len(out)


def has_chips(ss, ws, cols: list[Col]) -> bool:
    """26 Dec: the sheet itself is asked whether every dropdown column has its list. Chennai's "Auto Returns" was
    stamped as done while it had none, so the stamp alone is not enough. Cannot be read = taken as there."""
    want = [i for i, c in enumerate(cols) if c.chips]
    if not want:
        return True
    try:
        have = _lists(ss, ws, want)
    except Exception:  # noqa: BLE001
        return True
    return all(have.get(i) is None or have[i] for i in want)


def lock(sheet_id: int, editors: list[str]) -> list[dict]:
    return [{"addProtectedRange": {"protectedRange": {
        "range": {"sheetId": sheet_id}, "description": LOCK_NOTE, "warningOnly": False,
        "editors": {"users": editors, "domainUsersCanEdit": False}}}}]


def _app_email(ss) -> str:
    try:
        return str(ss.client.auth.service_account_email or "")
    except AttributeError:
        return ""


STAMP = "MT Indent look 3"      # 26 Dec: kept as the note of A1; a tab without it gets its look again
# (look 3, 26 Dec evening: the Mumbai "Manual" chip colours, so every "Auto Returns" tab is re-coloured once)


def _send(ss, requests: list, waits=(2, 4, 8)) -> None:
    """One batchUpdate that waits and asks again on 'too many requests' (26 Dec: a 429 in the middle of the look
    left Chennai's "Auto Returns" without its dropdown chips). Any other refusal is raised at once."""
    import time
    for i in range(len(waits) + 1):
        try:
            ss.batch_update({"requests": requests})
            return
        except Exception as e:  # noqa: BLE001
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code != 429 or i == len(waits):
                raise
            time.sleep(waits[i])


def stamped(ws) -> bool:
    """True when the tab got its whole look from this version of the app."""
    try:
        return str(ws.get_note("A1") or "").strip() == STAMP
    except Exception:  # noqa: BLE001 - cannot tell: do it again
        return False


def number_formats(sheet_id: int, cols: list[Col], rows: int = 0) -> list[dict]:
    """The date / time / percent formats of the body (`rows` = how many rows from row 2; 0 = to the end)."""
    body = {"sheetId": sheet_id, "startRowIndex": 1, **({"endRowIndex": 1 + rows} if rows else {})}
    return [{"repeatCell": {"range": {**body, "startColumnIndex": i, "endColumnIndex": i + 1},
                            "cell": {"userEnteredFormat": {"numberFormat": _FORMAT[c.kind]}},
                            "fields": "userEnteredFormat.numberFormat"}}
            for i, c in enumerate(cols) if c.kind in _FORMAT]


def apply(ss, ws, cols: list[Col], status_col: str = "") -> str:
    """Heads, look, dropdowns and lock of one tab. The look is one all-or-nothing request; the dropdowns and the
    lock are tried apart, so a refusal of one is reported and never stops the rows from being written.
    26 Dec: every request waits on a 429, and the tab is stamped (note of A1) only when all of it went through,
    so a tab left half done is done again the next time."""
    from core import config
    n = len(cols)
    if ws.col_count < n:
        ws.add_cols(n - ws.col_count)
    meta = next((s for s in ss.fetch_sheet_metadata().get("sheets", [])
                 if s.get("properties", {}).get("sheetId") == ws.id), {})
    _send(ss, look(ws.id, cols, len(meta.get("conditionalFormats") or []), status_col))
    ws.update(f"A1:{_a1(n - 1)}1", [[c.name for c in cols]], value_input_option="RAW")
    notes, whole = [], True
    chips = dropdowns(ws.id, cols)
    if chips:
        try:
            _send(ss, chips)
        except Exception as e:  # noqa: BLE001 - no coloured chips there: plain dropdowns
            notes.append(f"plain dropdowns ({type(e).__name__}: {str(e)[:120]})")
            try:
                _send(ss, dropdowns(ws.id, cols, coloured=False))
            except Exception as e2:  # noqa: BLE001 - no dropdowns this time: the rows are still written
                whole = False
                notes.append(f"NO dropdowns ({type(e2).__name__}: {str(e2)[:120]})")
        if whole and not has_chips(ss, ws, cols):      # accepted but not there: not stamped, done again next time
            whole = False
            notes.append("dropdowns sent but NOT on the tab")
    if not any(not p.get("warningOnly") and set(p.get("range") or {}) <= {"sheetId"}
               for p in meta.get("protectedRanges") or []):
        who = [e for e in dict.fromkeys([_app_email(ss), config.owner_email()]) if e]
        try:
            _send(ss, lock(ws.id, who))
        except Exception as e:  # noqa: BLE001
            notes.append(f"NOT locked ({type(e).__name__}: {str(e)[:120]})")
    if whole:
        try:
            ws.update_note("A1", STAMP)
        except Exception as e:  # noqa: BLE001 - not stamped: the look is put on again next time
            notes.append(f"not stamped ({type(e).__name__})")
    note = "; ".join(notes) or "ok"
    print(f"[auto_style] {ws.title}: {note}", flush=True)
    return note


def add_who(ss, ws, start: int) -> None:
    """26 Dec (user): the four who / when columns at the end (`start` = 0-based first column) of a tab that already
    has its own look: only those four columns are touched."""
    n = len(WHO)
    if ws.col_count < start + n:
        ws.add_cols(start + n - ws.col_count)
    out = []
    for r in look(ws.id, WHO):
        kind, body = next(iter(r.items()))
        if kind not in ("repeatCell", "updateBorders") and not (
                kind == "updateDimensionProperties" and body["range"]["dimension"] == "COLUMNS"):
            continue                       # frozen rows / the head's height stay as the tab has them
        rng = body["range"]
        a, b = ("startIndex", "endIndex") if "startIndex" in rng else ("startColumnIndex", "endColumnIndex")
        out.append({kind: {**body, "range": {**rng, a: rng[a] + start, b: rng[b] + start}}})
    ss.batch_update({"requests": out})
    ws.update(f"{_a1(start)}1:{_a1(start + n - 1)}1", [[c.name for c in WHO]], value_input_option="RAW")
