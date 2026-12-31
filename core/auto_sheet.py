"""4 Dec (user): the Production Summary is written into the team's own format, the "Auto" tab of the sheet
"BLR_Production Actual Master" (secret `auto_sheet_id`); tab "Auto Production Summary" (user 4 Dec; tab id
`auto_sheet_gid`, default 1624037786). The team's "Auto" tab keeps the rows typed before, as the backup.

Only that tab is ever written; the team's other tabs are never touched. After every save on Pre-Production
Actual / Production Detail Process the tab is rewritten from row 2 (header kept): one row per customer lot,
the typed numbers as values and the team's own formulas (H, I, J, K, L, M, lotting, %s, sum) in their
columns. An item with several customer lots: its first row carries the table numbers (E, F, G) and the
item formulas (K adds up all its customer lots); the next rows carry only their customer lot.
Needs the app's service account as Editor on that sheet.
4 Dec (user): also a tab "Auto Category Efficiency": one row per production date + city + fruit + variety +
country + brand (counts / tables clubbed, as the Production Summary page's Category efficiency), oldest day first."""
from __future__ import annotations

import threading

import pandas as pd

from core import accounts, config, handles
from core import processed as pr
from core import processed2 as p2

COLS = 40                  # A .. AN (AN = Operations team Comments)
LAST_COL = "AN"


def sheet_id() -> str:
    return str(config.get("auto_sheet_id", "1NEkMpu_wjo3bohlBinT9-Y7i1zoEuEy_55jKq2U-Y9E")).strip()


def tab_gid() -> int:
    try:
        return int(config.get("auto_sheet_gid", 1624037786))
    except (TypeError, ValueError):
        return 1624037786


def _n(v):
    f = pr._f(v)
    return round(f, 4) if f else 0


def _blank_or(v):
    f = pr._f(v)
    return round(f, 4) if f else ""


def _unit(pack: str, x: float, a: float) -> tuple[str, float]:
    """(team unit 'Kg' | 'PC' | 'Box', kg in one customer lot)."""
    kg, u = pr.pack_kg(pack, x or None, a or None)
    if "box" in str(pack).lower():
        return "Box", round(kg or 0, 4)
    return ("PC" if u == "PC" else "Kg"), round(kg or 0, 4)


def _formulas(r: int, n: int = 1) -> list[str]:
    """AC .. AM of row r: the team sheet's own formulas. K (AF) adds up the item's n customer-lot rows."""
    e = r + n - 1
    k = f"=R{r}*Q{r}+S{r}" if n == 1 else f"=SUMPRODUCT(R{r}:R{e},Q{r}:Q{e})+SUM(S{r}:S{e})"
    return [f"=K{r}*H{r}", f"=(T{r}*H{r})+U{r}+(V{r}*O{r})", f"=AC{r}-AD{r}", k,
            f"=(W{r}*H{r})+X{r}+(Y{r}*O{r})", f"=Z{r}+(AA{r}*O{r})", f"=AE{r}-(AF{r}+AG{r}+AH{r})",
            f"=IFERROR(AF{r}/AE{r},\"\")", f"=IFERROR(AG{r}/AE{r},\"\")", f"=IFERROR(AH{r}/AE{r},\"\")",
            f"=IFERROR(AJ{r}+AK{r}+AL{r},\"\")"]


def rows(lots: pd.DataFrame, saved: pd.DataFrame, start: int = 2) -> list[list]:
    """The tab's rows (no header), oldest day first, then city, table, fruit."""
    if lots is None or lots.empty or "production_date" not in lots.columns:
        return []
    done = p2.latest(saved)
    d = lots.copy()
    d["production_date"] = d["production_date"].astype(str).str[:10]
    items = []
    for (day, city), grp in d.groupby(["production_date", d["city"].astype(str)], sort=True):
        for key, it in p2.items(grp).items():
            items.append((day, city, key, it))
    items.sort(key=lambda t: (t[0], t[1], str(t[3].get("table_no")).zfill(3), str(t[3].get("parent_sku"))))
    out: list[list] = []
    for day, city, key, it in items:
        a, pcs, b = pr._f(it.get("box_kg")), pr._f(it.get("pcs_per_box")), pr._f(it.get("boxes_moved"))
        x = a / pcs if a and pcs else 0.0
        lot = [day, day, it.get("parent_sku", ""), it.get("origin", ""), it.get("variety", ""), it.get("brand", ""),
               it.get("size", ""), _blank_or(a), _blank_or(pcs), _blank_or(it.get("table_no")), _blank_or(b),
               it.get("stock_type", "")]
        s = done.get(f"{day}|{city}|{key}")
        lines = [p2.clean_line(ln) for ln in (s["lines"] if s else [])] or [None]
        tbl = (s or {}).get("tbl") or {}
        for i, ln in enumerate(lines):
            r = start + len(out)
            row = lot + [""] * (COLS - len(lot))
            if ln is not None:
                unit, c = _unit(ln.get("pack", ""), x, a)
                row[12:19] = [ln.get("pack", ""), unit, f"=IFERROR(H{r}/I{r},\"\")" if pcs else "", 1, c,
                              _n(ln.get("mt_packs")), _n(ln.get("mt_loose_kg"))]
            if s is None:
                out.append(row)
                continue
            if i == 0:   # the table's left-over / GT / dump and the item formulas on the first row
                row[19:27] = [_n(tbl.get(f)) for f in p2.TABLE_FIELDS]
                row[28:39] = _formulas(r, len(lines))
                row[39] = s.get("comment", "")
            out.append(row)
    return out


CAT_TAB = "Auto Category Efficiency"
CAT_PCT = ("Category Efficiency % (K / J)", "GT Created % (L / J)", "Dump % (M / J)", p2.LOT_PCT)


def cat_rows(lots: pd.DataFrame, saved: pd.DataFrame) -> list[list]:
    """Category efficiency per production date + city (header first). % columns are numbers 0-1."""
    head = ["Production Date", "City"] + p2.CAT_HEAD
    if lots is None or lots.empty or "production_date" not in lots.columns:
        return [head]
    d = lots.copy()
    d["production_date"] = d["production_date"].astype(str).str[:10]
    out = [head]
    for day, city in sorted({(a, str(c)) for a, c in zip(d["production_date"], d["city"])}):
        rows, _ = p2.category_rows(lots, saved, {day}, city)
        for r in rows:
            out.append([day, city] + ["" if r.get(c) is None else (round(r[c], 4) if isinstance(r[c], float)
                                                                    else r[c]) for c in p2.CAT_HEAD])
    return out


def _cat_sheet(ss):
    try:
        return ss.worksheet(CAT_TAB)
    except Exception:  # noqa: BLE001 - first time: make the tab and format its % columns
        ws = ss.add_worksheet(CAT_TAB, rows=1000, cols=len(p2.CAT_HEAD) + 2)
        from gspread.utils import rowcol_to_a1
        head = ["Production Date", "City"] + p2.CAT_HEAD
        for name in CAT_PCT:
            c = head.index(name) + 1
            ws.format(f"{rowcol_to_a1(2, c)}:{rowcol_to_a1(1000, c)}",
                      {"numberFormat": {"type": "PERCENT", "pattern": "0%"}})
        ws.format("1:1", {"textFormat": {"bold": True}})
        ws.freeze(rows=1)
        return ws


def _worksheet(client):
    ss = client.open_by_key(sheet_id())
    try:
        return ss, ss.get_worksheet_by_id(tab_gid())
    except Exception:  # noqa: BLE001
        return ss, ss.worksheet("Auto Production Summary")


def _wanted(word: str, cities) -> bool:
    """17 Dec: is this city's tab to be rewritten? `cities` = the cities saved (None = all)."""
    if cities is None:
        return True
    w = str(word).casefold()
    return any(w in str(c).casefold() for c in cities)


def publish(backend=None, cities=None) -> str:
    """Rewrite the Auto Production Summary tab (row 2 down; Bangalore's) and the new-layout tab of each city in
    `cities` (None = every city). Never raises."""
    if not _wanted("Bangalore", cities):
        return f"skipped: not Bangalore | new: {publish_new(backend, cities)}"
    try:
        from core import indents
        from core import prod_actual as pa
        b = backend or indents.get_backend()
        client = getattr(b, "client", None)
        if client is None or not sheet_id():
            return "skipped: no Google connection"
        client = accounts.client_for(sheet_id(), client)     # 17 Dec: second account when listed (core/accounts.py)
        from core import prod_v3      # 25 Dec: the new pre-production pages' vendor lots too
        lots_, saved_ = prod_v3.as_old(b, pa.read(b), p2.read(b))
        data = rows(lots_, saved_)
        cat = cat_rows(lots_, saved_)

        def resolve():
            ss, ws = _worksheet(client)
            return ws, _cat_sheet(ss)

        def apply(h):       # rewrites both tabs in full: safe to run again with a fresh handle
            ws, cw = h
            need = len(data) + 2
            if ws.row_count < need:
                ws.add_rows(need - ws.row_count)
            ws.batch_clear([f"A2:{LAST_COL}{max(ws.row_count, need)}"])
            if data:
                ws.update(f"A2:{LAST_COL}{len(data) + 1}", data, value_input_option="USER_ENTERED")
            if cw.row_count < len(cat) + 1:
                cw.add_rows(len(cat) + 1 - cw.row_count)
            cw.batch_clear([f"A1:S{max(cw.row_count, len(cat) + 1)}"])
            cw.update(f"A1:S{len(cat)}", cat, value_input_option="USER_ENTERED")

        # 17 Dec: the two tabs' handles are kept (core/handles.py; was 3 tab-list reads per publish); an error
        # with a kept handle opens them afresh and tries once more
        handles.run(("auto", id(client), sheet_id(), tab_gid()), resolve, apply)
        note = f"ok: {len(data)} rows, {len(cat) - 1} category rows"
    except Exception as e:  # noqa: BLE001 - a copy for the team; the next save tries again
        note = f"error {type(e).__name__}: {e}"
    return f"{note} | new: {publish_new(backend, cities)}"   # 11 Dec: the Mumbai-layout tabs, whatever happened above


def publish_soon(backend=None, cities=None) -> None:
    """Write in the background so a save is never slowed down. The trial app never writes here.
    (After a save the call comes from processed2's once-a-minute job, which is already in the background.)"""
    if getattr(config, "trial_copy", lambda: False)():
        return
    threading.Thread(target=publish, args=(backend, cities), daemon=True).start()


# ---------------------------------------------------------------------------------------------------
# 11 Dec (user): the Mumbai team's layout ("MUM_Production Actual Master", tab Manual), written by the app
# into its own tab per city: Bangalore -> "Auto New" of the Bangalore file, Mumbai -> "Auto" of the Mumbai
# file. Heads and formulas are the Mumbai sheet's own. The older Bangalore tab above is still written as
# before (user: keep both until checked). Only these tabs are ever written; "Manual" is never touched.

NEW_HEAD = [
    "Production Date", "Production Facility", "Delivery Date", "Parent SKU Name", "Origin", "Variety", "Brand",
    "Size Spec", "Purchase Lot weight in Kgs\n(A)", "# of Pcs in Purchase lot ", "Prod -Exec name",
    "Prod - Table #", "Production prod Classification",
    "# Qty Moved to Grading table \n(Vendor Lots / Boxes)\n(B1)", "Qty Moved to Grading table \n(Cux lots)\n(B2)",
    "Cux Lot\n", "Cux Lot Unit", "Conversion factor if PC Lot\n(X)", "Conversion factor if Kg lot",
    "Cux Lot Weight\n in Kgs\n(C)", "MT Ready\n(Cux Lots)\n(D1)", "MT Ready\n(Loose Kg)\n(D2)\nAlways should be 0",
    "Left over MT Ready\n(Vendor Lots)\n(E1)", "Left over MT Ready\n(Loose Kgs)\n(E2)",
    "Left over MT Ready\n(Loose PCs)\n(E3)", "GT Stock \n(Vendor Lots / Box)\n(F1)", "GT Stock \n(Loose Kg)\n(F2)",
    "GT Stock \n(Loose 1 PCs)\n(F3)", "Dump\n(in Kgs)\n(G1)", "Dump\n(in Pcs)\n(G2)", "",
    "NW of Product\ntaken to tables in Kgs\n \n(H = A x B)", "MT Ready Leftover\n(in Kgs)\n\n(I = (E1*A)+E2+(G3*X)",
    "Actual NW used for Production Kgs\n\n(J = H - I)", "MT Ready \nin Kgs\n\n(K = D1*C + D2)",
    "GT Stocks\nin Kgs\nL=(F1xA)+F2+(F3*X)", "Dump in Kgs\nM = G1 + (G2 x X)",
    "Lotting gain vs loss\n\n+ means loss\n- means gain", "Category Efficiency%\n( K / J)",
    "Non MT Stock %\n( L / J )", "Dump %\n\n( M / J )", "Sum 0 Check", "Operations team Comments"]
# 26 Dec: the dropdown columns of the production tabs: Production Facility, Parent SKU Name, Origin, Variety, Brand,
# Production prod Classification, Cux Lot Unit
CHIP_COLS = [1, 3, 4, 5, 6, 12, 16]
# 26 Dec (user): these take the Mumbai "Manual" colours in every city; the facility (column B) stays the city's own
CHIP_KINDS = {3: "fruit", 4: "origin", 5: "variety", 6: "brand", 12: "type", 16: "unit"}
NEW_COLS = len(NEW_HEAD)          # 43: A .. AQ
NEW_LAST = "AQ"
NEW_TARGETS = {"Bangalore": {"id": "1NEkMpu_wjo3bohlBinT9-Y7i1zoEuEy_55jKq2U-Y9E", "tab": "Auto New"},
               "Mumbai": {"id": "1v-NrHYAeGMsNDVeby-lPE5l251KsBuaRX7U7zrQcjak", "tab": "Auto New"},
               # 26 Dec (user): the standard for every city, a new one too: "Auto New" (+ "Auto Returns") in the Mumbai
               # look, see _new_tab. An older "Auto" in a file is not used (hidden).
               "Chennai": {"id": "1u5E_fKgQSJYpmyrl1pdHhDqLserwA2iL2WN7siibo_Q", "tab": "Auto New"},
               # 15 Dec (user): Hyderabad the same way, into "Auto" of 04HYD_Production Actual Master
               "Hyderabad": {"id": "1zz1Bsr-Yje4i2MZT2NrlMr2SZIO9rfd7Y9vrN6K1v7M", "tab": "Auto New"},
               # 29 Dec (user): Pune and Coimbatore, copies of the Mumbai file with Mumbai's rows cleared
               "Pune": {"id": "1tdhUIKmLZzSoL8eeL1TTN5baeUKoiNOoWeMDCj3IMZs", "tab": "Auto New"},
               "Coimbatore": {"id": "1VXtEqGYB1lMgcLWVgkhxwOzqYUN3HjtE2CLZopj9IIc", "tab": "Auto New"},
               # 29 Dec evening (user): Delhi; the app makes both tabs itself
               "Delhi": {"id": "1KdQywsE5KyLq6bD4hdw9R1Jyv5gAeCB3xUB1sdCFdUw", "tab": "Auto New"}}
NEW_FACILITY = {"r cold": "R Cold NG PH", "hiravati": "Heeravati", "hiravathi": "Heeravati",   # as the Mumbai sheet
                "ptp_kern": "Kern", "ptp_packhouse": "Packhouse"}                              # as the Chennai sheet


def new_targets() -> dict:
    """{word of the city: {'id': spreadsheet, 'tab': tab name}} (secret `auto_new_sheets`)."""
    v = config.get("auto_new_sheets", NEW_TARGETS)
    try:
        return {str(k): {"id": str(dict(x).get("id", "")).strip(), "tab": str(dict(x).get("tab", "")).strip()}
                for k, x in dict(v).items()}
    except (TypeError, ValueError):
        return {}


def facility_name(name) -> str:
    s = " ".join(str(name or "").split())
    v = config.get("auto_facility_names", NEW_FACILITY)
    try:
        names = {str(k).casefold(): str(x) for k, x in dict(v).items()}
    except (TypeError, ValueError):
        names = {}
    return names.get(s.casefold(), s)


NEW_NAMES = {"avocado": "Avocados"}       # fruit names as the Mumbai sheet's dropdown has them


def sheet_name(name) -> str:
    """A fruit name the Mumbai sheet's way (secret `auto_names` {ours: theirs}); unchanged when not listed."""
    s = " ".join(str(name or "").split())
    v = config.get("auto_names", NEW_NAMES)
    try:
        return {str(k).casefold(): str(x) for k, x in dict(v).items()}.get(s.casefold(), s)
    except (TypeError, ValueError):
        return s


def cux_lot(pack, box_kg: float):
    """Mumbai's way: a number + its unit. '2PC' -> (2, 'Pcs'); '250gm' -> (0.25, 'KG'); '1Kg' -> (1, 'KG');
    '1Box' / '1Tray' -> (the box weight, 'KG') (user 11 Dec: a box lot is entered as its weight in kg; 29 Dec: a tray
    is a box too, it showed #VALUE! in Mumbai)."""
    import re
    s = str(pack or "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(box(?:es)?|trays?|pcs?|g|gm|gms|kg)", s, flags=re.I)
    if not m:
        return s, ""
    n, u = float(m.group(1)), m.group(2).lower()
    if u.startswith(("box", "tray")):
        return (round(n * box_kg, 4) if box_kg else ""), "KG"
    if u.startswith("pc"):
        return (int(n) if n.is_integer() else n), "Pcs"
    return (round(n / 1000, 4) if u.startswith("g") else (int(n) if n.is_integer() else n)), "KG"


def _date(day: str) -> str:
    y, m, d = (str(day)[:10].split("-") + ["", ""])[:3]
    return f"=DATE({int(y)},{int(m)},{int(d)})" if y.isdigit() and m.isdigit() and d.isdigit() else str(day)


def _moved(boxes: float, loose: float, whole: float, box_kg: float, pcs_box: float, first) -> tuple:
    """N (B1) and O (B2) as the Mumbai Manual reads them (14 Dec, user: use Manual's formulas). Manual's
    H = IF(N=0, IF(Q="pcs", O*R, O*P*S), N*I): with boxes, O is not counted; without boxes O is pieces for a Pcs
    lot and customer lots for a kg lot. So: boxes only -> N; returns in loose pieces only -> O (pieces, or the
    pieces' kg / the lot's kg for a kg lot); boxes + loose pieces -> N = every box incl. the part box the pieces
    make (kg stays right), O = the pieces, for reading only."""
    if not loose:
        return _blank_or(boxes), ""
    if whole:
        return _blank_or(round(boxes, 4)), _blank_or(loose)
    n, unit = first
    if str(unit).upper() == "KG" and isinstance(n, (int, float)) and n and box_kg and pcs_box:
        return "", round(loose * box_kg / pcs_box / n, 4)
    return "", _blank_or(loose)


def _new_formulas(r: int, n: int = 1) -> list[str]:
    """AF .. AP of row r: the Mumbai sheet's own formulas. K (AI) adds up the item's n customer-lot rows."""
    e = r + n - 1
    k = f"=(U{r}*T{r})+V{r}" if n == 1 else f"=SUMPRODUCT(U{r}:U{e},T{r}:T{e})+SUM(V{r}:V{e})"
    return [f"=IF(N{r}=0,IF(Q{r}=\"pcs\",O{r}*R{r},O{r}*P{r}*S{r}),N{r}*I{r})", f"=(W{r}*I{r})+X{r}+(Y{r}*R{r})", f"=AF{r}-AG{r}", k,
            f"=(Z{r}*I{r})+AA{r}+(AB{r}*R{r})", f"=AC{r}+(AD{r}*R{r})", f"=AH{r}-(AI{r}+AJ{r}+AK{r})",
            f"=AI{r}/AH{r}", f"=AJ{r}/AH{r}", f"=AK{r}/AH{r}", f"=AM{r}+AN{r}+AO{r}"]


WHO_AT = NEW_COLS                 # 26 Dec (user): AR .. AU = Entered at / by, Last updated at / by, after the team's 43
FULL_COLS, FULL_LAST = NEW_COLS + 4, "AU"


def who_cells(it: dict, saved: dict | None, names: dict) -> list:
    """Entered = the lot's first entry; last updated = the newest of a Production Detail save, a correction, and
    boxes added later to the same lot. Blank when it was never updated (or not recorded, older entries)."""
    from core import who
    from core.auto_style import serial

    def name(email):
        if email not in names:
            names[email] = who.name_of(email) if email else ""
        return names[email]
    real = lambda ts: [t for t in ts or [] if str(t[0])[:1].isdigit()]  # noqa: E731  (a blank can come as "nan")
    entered = sorted(real(it.get("stamps")))
    first = entered[0] if entered else ("", "")
    later = entered[1:] + real(it.get("changes"))
    later += real([(str((saved or {}).get("saved_at") or ""), str((saved or {}).get("saved_by") or ""))])
    last = max(later, default=("", ""))
    return [serial(first[0]), name(first[1]), serial(last[0]), name(last[1])]


def new_rows(lots: pd.DataFrame, saved: pd.DataFrame, city_word: str, start: int = 2) -> list[list]:
    """Rows (no header) of one city in the Mumbai layout, oldest day first, then table, fruit."""
    if lots is None or lots.empty or "production_date" not in lots.columns:
        return []
    done = p2.latest(saved)
    d = lots[lots["city"].astype(str).str.casefold().str.contains(str(city_word).casefold(), regex=False)].copy()
    if d.empty:
        return []
    d["production_date"] = d["production_date"].astype(str).str[:10]
    items = []
    for (day, city), grp in d.groupby(["production_date", d["city"].astype(str)], sort=True):
        for key, it in p2.items(grp).items():
            items.append((day, city, key, it))
    items.sort(key=lambda t: (t[0], t[1], str(t[3].get("table_no")).zfill(3), str(t[3].get("parent_sku"))))
    names: dict = {}
    out: list[list] = []
    for day, city, key, it in items:
        a, pcs, b = pr._f(it.get("box_kg")), pr._f(it.get("pcs_per_box")), pr._f(it.get("boxes_moved"))
        lot = [_date(day), facility_name(it.get("taken_from")), _date(day), sheet_name(it.get("parent_sku", "")),
               it.get("origin", ""), p2._s(it.get("variety")) or "-", it.get("brand", ""), it.get("size", ""),
               _blank_or(a), _blank_or(pcs), it.get("executive", ""), _blank_or(it.get("table_no")),
               it.get("stock_type", "")]
        s = done.get(f"{day}|{city}|{key}")
        lines = [p2.clean_line(ln) for ln in (s["lines"] if s else [])] or [None]
        first = cux_lot(lines[0].get("pack", ""), a) if lines[0] is not None else ("", "")
        lot += list(_moved(b, pr._f(it.get("loose_pcs")), pr._f(it.get("full_boxes")), a, pcs, first))
        tbl = (s or {}).get("tbl") or {}
        stamp = who_cells(it, s, names)
        for i, ln in enumerate(lines):
            r = start + len(out)
            row = lot + [""] * (NEW_COLS - len(lot))
            if i:
                row[13] = row[14] = ""            # boxes / pieces moved only once per item
            row[17:20] = [f"=IFERROR(I{r}/J{r},\"\")", 1, f"=IF(Q{r}=\"KG\",P{r}*S{r},P{r}*R{r})"]
            if ln is not None:
                n, unit = cux_lot(ln.get("pack", ""), a)
                row[15:22] = [n, unit, f"=IFERROR(I{r}/J{r},\"\")", 1, f"=IF(Q{r}=\"KG\",P{r}*S{r},P{r}*R{r})",
                              _n(ln.get("mt_packs")), _blank_or(ln.get("mt_loose_kg"))]
                if not unit and not pr._f(ln.get("mt_packs")):
                    row[19] = 0        # 29 Dec: a pack with no weight of its own (1 Punnet): its kg are in column V
            if i == 0:     # 14 Dec (user): the formulas on every lot, processed or not, as in Manual
                row[31:42] = _new_formulas(r, len(lines))
                if s is not None and p2.total(it, s["lines"], tbl)["used_kg"] <= 0.005:
                    row[38:42] = [""] * 4         # 28 Dec: the whole lot went back: no percentages, not #DIV/0!
            if s is not None and i == 0:          # the table's left-over / GT / dump
                row[22:30] = [_blank_or(tbl.get(f)) for f in p2.TABLE_FIELDS]
                row[42] = s.get("comment", "")
            out.append(row + stamp)
    return out


def auto_cols(word: str = "") -> list:
    """26 Dec (user: "standard practice across cities"): the 43 production columns + who / when as `Col`s, heads,
    colours, widths and formats as the Mumbai "Auto" tab, so a new city's tab is made ready by the app."""
    from core import auto_style as sty
    facs = list(dict.fromkeys(facility_name(f) for f in config.facilities(word)))
    chips = {1: {f: sty.FACILITY[i % len(sty.FACILITY)] for i, f in enumerate(facs)}, 3: sty.FRUIT, 12: sty.TYPE,
             16: {u: sty.UNIT[u] for u in ("Pcs", "KG")}}
    widths = [103, 129, 90, 103, 95, 121, 134, 65, 102, 84, 111, 97, 136, 100, 100, 52, 84, 84, 84, 52, 94, 92, 75, 75,
              75, 75, 75, 75, 75, 75, 19, 90, 97, 77, 77, 97, 97, 135, 77, 90, 97, 77, 161]
    out = []
    for i, name in enumerate(NEW_HEAD):
        colour = (sty.BLUE if 17 <= i <= 19 else sty.AMBER if 22 <= i <= 24 else sty.GT if 25 <= i <= 27
                  else sty.DUMP if i in (28, 29) else "#ffffff" if i == 30 else sty.BLACK if i == 38
                  else sty.CALC if 31 <= i <= 41 else sty.YELLOW)
        kind = ("date" if i in (0, 2) else "kg3" if i in (17, 19) else "kg2" if 31 <= i <= 37
                else "pct" if 38 <= i <= 41 else "")
        out.append(sty.Col(name, colour, widths[i], kind, chips.get(i, {}), bands=i == 38))
    return out + list(sty.WHO)


def _is_ours(ss, ws) -> bool:
    """True when the tab carries the app's own lock and the app may edit it (so it is the tab the app wrote, not a
    team's own tab, nor a locked copy from another city's file)."""
    from core import auto_style
    for s in ss.fetch_sheet_metadata().get("sheets", []):
        if s.get("properties", {}).get("sheetId") == ws.id:
            return any(p.get("description") == auto_style.LOCK_NOTE and p.get("requestingUserCanEdit")
                       for p in s.get("protectedRanges") or [])
    return False


OLD_NAME = "Auto"


def _find(ss, name: str):
    try:
        return ss.worksheet(name)
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "WorksheetNotFound":
            raise                          # a 429 / no access is not "no such tab"
        return None


def _new_tab(ss, name: str, word: str = ""):
    """The city's production tab: "Auto New" in every city (user, 26 Dec evening). Not there yet: the app's own
    "Auto" (Mumbai) is renamed, rows and look kept; else the tab is made here in the Mumbai look, locked. Any other
    "Auto" (the team's own, or a copy with another file's lock) is never touched."""
    from core import auto_style
    ws = _find(ss, name)
    if ws is None and name != OLD_NAME:
        old = _find(ss, OLD_NAME)
        if old is not None and _is_ours(ss, old):
            old.update_title(name)
            print(f"[auto_sheet] {word}: '{OLD_NAME}' renamed '{name}'", flush=True)
            return old
    if ws is None:
        ws = ss.add_worksheet(name, rows=1000, cols=FULL_COLS)
        auto_style.apply(ss, ws, auto_cols(word))
    return ws


def blank_heads(head: list[str]) -> list[dict]:
    """29 Dec (user): headings that got emptied in the sheet (Bangalore W1:Y1) are written back; a heading that says
    anything is never changed. A head row that was not read, or is empty, gives nothing."""
    from core.auto_style import _a1
    if not any(h.strip() for h in head[:NEW_COLS]):
        return []
    return [{"range": f"{_a1(i)}1", "values": [[name]]} for i, name in enumerate(NEW_HEAD)
            if name and not (head[i] if i < len(head) else "").strip()]


def _who_tab(ss, name: str, word: str = ""):
    """The city's tab with the who / when columns; they are added once (heads in AR .. AU missing). A failure
    there never stops the production rows: they are then written without these columns."""
    from core import auto_style
    ws = _new_tab(ss, name, word)
    try:
        head = [str(h) for h in (ws.get(f"A1:{FULL_LAST}1") or [[]])[0]] if ws.col_count >= FULL_COLS else []
        if head[WHO_AT:] != [c.name for c in auto_style.WHO]:
            auto_style.add_who(ss, ws, WHO_AT)
        gaps = blank_heads(head)
        if gaps:
            ws.batch_update(gaps, value_input_option="RAW")
    except Exception as e:  # noqa: BLE001
        print(f"[auto_sheet] {name}: who / when columns not added ({type(e).__name__}: {str(e)[:150]})", flush=True)
    return ws


def _patient(fn, waits=(35, 65)):
    """29 Dec: one city's tab, asked again after a pause when Google says "too many requests". Six cities after a
    restart are more than a minute's allowance: the last ones used to be skipped until their next save."""
    import time
    for i in range(len(waits) + 1):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if getattr(getattr(e, "response", None), "status_code", None) != 429 or i == len(waits):
                raise
            time.sleep(waits[i])


def publish_new(backend=None, cities=None) -> str:
    """Rewrite each city's new-layout tab (row 2 down; the head is written only when the tab is made).
    Never raises; one city failing (no access yet) does not stop the other."""
    try:
        from core import indents
        from core import prod_actual as pa
        b = backend or indents.get_backend()
        client = getattr(b, "client", None)
        if client is None:
            return "skipped: no Google connection"
        from core import prod_v3      # 25 Dec: the new pre-production pages' vendor lots too
        lots, saved = prod_v3.as_old(b, pa.read(b), p2.read(b))
    except Exception as e:  # noqa: BLE001
        return f"error {type(e).__name__}: {e}"
    notes = []
    for word, t in new_targets().items():
        if not (t.get("id") and t.get("tab")) or not _wanted(word, cities):   # 17 Dec: only the cities saved
            continue
        try:
            data = new_rows(lots, saved, word)
            use = accounts.client_for(t["id"], client)       # 17 Dec: second account when listed (core/accounts.py)

            def apply(ws, data=data):
                need = len(data) + 2
                if ws.row_count < need:
                    ws.add_rows(need - ws.row_count)
                wide = ws.col_count >= FULL_COLS
                last = FULL_LAST if wide else NEW_LAST
                ws.batch_clear([f"A2:{last}{max(ws.row_count, need)}"])
                if data:
                    ws.update(f"A2:{last}{len(data) + 1}", data if wide else [x[:NEW_COLS] for x in data],
                              value_input_option="USER_ENTERED")
                    try:      # 26 Dec (user): a new brand / origin / variety gets a coloured chip of its own
                        from core import auto_style
                        auto_style.grow_chips(ws.spreadsheet, ws, CHIP_COLS, data, kinds=CHIP_KINDS)
                    except Exception as e:  # noqa: BLE001 - the rows are in; only the new colours are missing
                        print(f"[auto_sheet] {ws.title}: chips not grown ({type(e).__name__}: {str(e)[:150]})",
                              flush=True)

            # 17 Dec: the tab's handle is kept (was 2 tab-list reads per city per publish), see core/handles.py
            _patient(lambda t=t, use=use, word=word, apply=apply: handles.run(
                ("auto_new", id(use), t["id"], t["tab"]),
                lambda: _who_tab(use.open_by_key(t["id"]), t["tab"], word), apply))
            notes.append(f"{word}: {len(data)} rows")
        except Exception as e:  # noqa: BLE001 - e.g. the sheet is not shared with the app yet
            notes.append(f"{word}: error {type(e).__name__}: {e}")
            print(f"[auto_sheet] {word}: not written ({type(e).__name__}: {str(e)[:150]})", flush=True)
        try:                     # 25 Dec (user): Returns / MT Ready Leftover in their own tab of the same file
            n = _patient(lambda use=use, t=t, word=word: publish_returns(b, use, t["id"], word))
            notes.append(f"{word} returns: {n} rows")
        except Exception as e:  # noqa: BLE001
            notes.append(f"{word} returns: error {type(e).__name__}: {e}")
            print(f"[auto_sheet] {word} returns: not written ({type(e).__name__}: {str(e)[:150]})", flush=True)
    return "; ".join(notes) or "no targets"


def _returns_tab(ss, word: str):
    """The city's "Auto Returns" tab. Made on the first line; the look and the lock are put on when its heads are
    not today's (a new tab, or one made before 26 Dec), so nobody has to set it up by hand."""
    from core import auto_style, prod_v3
    cols = prod_v3.returns_cols(word)
    try:
        ws = ss.worksheet(prod_v3.RETURNS_TAB)
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "WorksheetNotFound":
            raise
        ws = ss.add_worksheet(prod_v3.RETURNS_TAB, rows=1000, cols=len(cols))
    if ([str(h) for h in ws.row_values(1)] != [c.name for c in cols] or not auto_style.stamped(ws)
            or not auto_style.has_chips(ss, ws, cols)):
        auto_style.apply(ss, ws, cols, status_col="Status")      # 26 Dec: also a tab left half done by a 429
    return ws


_HEADS_READY: set[str] = set()


def publish_returns(backend, client, sheet: str, word: str) -> int:
    """25 Dec (user): rewrite row 2 down of the city's "Auto Returns" tab (Returns + MT Ready Leftover lines of
    the new Inventory Taken page, with their Production Detail result). 26 Dec: styled and locked like "Auto"."""
    from core import auto_style, prod_v3
    data = prod_v3.returns_rows(backend, word)
    if not data and sheet in _HEADS_READY:      # nothing to write; 29 Dec (user): the tab with its heads is made
        return 0                                 # once per restart, so a city without returns has it ready too
    last = auto_style._a1(len(prod_v3.RETURNS_HEAD) - 1)

    def apply(ws, data=data):
        if not data:
            return
        need = len(data) + 2
        if ws.row_count < need:          # 26 Dec: more rows, with the same look
            ws.add_rows(need - ws.row_count + 500)
            auto_style.apply(ws.spreadsheet, ws, prod_v3.returns_cols(word), status_col="Status")
        ws.batch_clear([f"A2:{last}{max(ws.row_count, need)}"])
        # RAW: text stays as typed (a comment starting with "=" is never a formula); dates are numbers already.
        # 26 Dec: a blank is left out (None), not written as "": a "" written RAW took the percent / time format
        # off its cell, so a later number showed as 0.5 / 46382.7. The formats are put back with every write too.
        cells = [[None if v == "" else v for v in row] for row in data]
        ws.update(f"A2:{last}{len(data) + 1}", cells, value_input_option="RAW")
        try:
            ws.spreadsheet.batch_update({"requests": auto_style.number_formats(
                ws.id, prod_v3.returns_cols(word), len(data))})
        except Exception as e:  # noqa: BLE001 - the rows are in; only their number look is missing
            print(f"[auto_sheet] {prod_v3.RETURNS_TAB}: formats not put back ({type(e).__name__})", flush=True)
        try:
            cols = prod_v3.returns_cols(word)
            mine = {i: [auto_style.chip_of(v) | {"dropdownStyle": {
                "backgroundColorStyle": auto_style._style(bg), "foregroundColorStyle": auto_style._style(fg)}}
                for v, (bg, fg) in c.chips.items()] for i, c in enumerate(cols) if c.chips}
            auto_style.grow_chips(ws.spreadsheet, ws, list(mine), data, base=mine)
        except Exception as e:  # noqa: BLE001
            print(f"[auto_sheet] {prod_v3.RETURNS_TAB}: chips not grown ({type(e).__name__})", flush=True)

    handles.run(("auto_ret", id(client), sheet, prod_v3.RETURNS_TAB),
                lambda: _returns_tab(client.open_by_key(sheet), word), apply)
    _HEADS_READY.add(sheet)
    return len(data)
