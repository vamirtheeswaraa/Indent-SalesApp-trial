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
WHITE_TEXT = (BLUE, BLACK)

# (chip colour, text colour), as the production sheets
FRUIT = {"Apple": ("#ffcfc9", "#b10202"), "Avocados": ("#d4edbc", "#11734b"), "Blueberry": ("#bfe1f6", "#0a53a8"),
         "Grapes": ("#e6cff2", "#5a3286"), "Grapefruit": ("#ffe5a0", "#473821"), "Kiwi": ("#11734b", "#d4edbc"),
         "Mandarin": ("#ffc8aa", "#753800"), "Orange": ("#753800", "#ffc8aa"), "Litchi": ("#c6dbe1", "#215a6c"),
         "Longan": ("#5a3286", "#e5cff2")}
TYPE = {"Unused Vendor Lot": ("#0a53a8", "#bfe0f6"), "Returns": ("#ffe5a0", "#473821"),
        "MT Ready Leftover": ("#11734b", "#d4edbc")}
UNIT = {"Pcs": ("#dce9cb", "#2c481f"), "KG": ("#ddebff", "#2a3243"), "Punnets": ("#e6cff2", "#5a3286"),
        "Packs": ("#ffe5a0", "#473821"), "Boxes": ("#c6dbe1", "#215a6c")}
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
        if not c.chips:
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


def lock(sheet_id: int, editors: list[str]) -> list[dict]:
    return [{"addProtectedRange": {"protectedRange": {
        "range": {"sheetId": sheet_id}, "description": LOCK_NOTE, "warningOnly": False,
        "editors": {"users": editors, "domainUsersCanEdit": False}}}}]


def _app_email(ss) -> str:
    try:
        return str(ss.client.http_client.auth.service_account_email or "")
    except AttributeError:
        return ""


def apply(ss, ws, cols: list[Col], status_col: str = "") -> str:
    """Heads, look, dropdowns and lock of one tab. The look is one all-or-nothing request; the dropdowns and the
    lock are tried apart, so a refusal of one is reported and never stops the rows from being written."""
    from core import config
    n = len(cols)
    if ws.col_count < n:
        ws.add_cols(n - ws.col_count)
    meta = next((s for s in ss.fetch_sheet_metadata().get("sheets", [])
                 if s.get("properties", {}).get("sheetId") == ws.id), {})
    ss.batch_update({"requests": look(ws.id, cols, len(meta.get("conditionalFormats") or []), status_col)})
    ws.update(f"A1:{_a1(n - 1)}1", [[c.name for c in cols]], value_input_option="RAW")
    notes = []
    chips = dropdowns(ws.id, cols)
    if chips:
        try:
            ss.batch_update({"requests": chips})
        except Exception as e:  # noqa: BLE001 - no coloured chips there: plain dropdowns
            notes.append(f"plain dropdowns ({type(e).__name__}: {str(e)[:120]})")
            ss.batch_update({"requests": dropdowns(ws.id, cols, coloured=False)})
    if not any(not p.get("warningOnly") and set(p.get("range") or {}) <= {"sheetId"}
               for p in meta.get("protectedRanges") or []):
        who = [e for e in dict.fromkeys([_app_email(ss), config.owner_email()]) if e]
        try:
            ss.batch_update({"requests": lock(ws.id, who)})
        except Exception as e:  # noqa: BLE001
            notes.append(f"NOT locked ({type(e).__name__}: {str(e)[:120]})")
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
