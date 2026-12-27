"""Production reports (owner and warehouse; not sales):
1. Production sheet - total to produce and grade, all customers together.
2. Batching sheet   - the same stock split per delivery point for dispatch."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from core import config, indents, masters, reports, who
from core.auth import User
from core.pdf_report import sections_pdf, table_pdf
from core.production_calc import (batching, delivery_dates, filter_lines, make_ready,
                                  make_ready_by_customer, merge_sheet, add_facility, next_day_mask, not_in_base,
                                  production, sheet_rows, unmapped, with_po,
                                  MATCH, NO_PO, NOT_ON_INDENT, NOT_ON_PO, PO_HIGH, PO_LOW, STATUS_COLOURS)
from core.models import fmt_num
from core.sheets import SheetError
from pages_src import common

ALL_DATES = "All dates"


def _fmt_date(d: str) -> str:
    if d == ALL_DATES:
        return d
    try:
        return date.fromisoformat(d).strftime("%a, %d %b %Y")
    except ValueError:
        return d


ALL_FAC = "All facilities"


# 14 Dec (user): the City / Facility dropdowns in the look of the Delivery date bar above them
_FILTER_CSS = """<style>
[class*="st-key-"][class*="_filters"] .react-aria-ComboBox > div[role="group"]{background:#1f2328!important;
  border:0!important;border-radius:12px!important;min-height:42px;box-shadow:0 2px 6px rgba(0,0,0,.18)}
[class*="st-key-"][class*="_filters"] .react-aria-ComboBox input{color:#fff!important;-webkit-text-fill-color:#fff!important;
  background:transparent!important;caret-color:#fff;font-weight:500}
[class*="st-key-"][class*="_filters"] .react-aria-ComboBox button{color:#fff!important;background:transparent!important}
[class*="st-key-"][class*="_filters"] .react-aria-ComboBox svg{fill:#fff!important;color:#fff!important}
[class*="st-key-"][class*="_filters"] div[data-baseweb="select"] > div{background:#1f2328!important;border:0!important;border-radius:12px!important}
[class*="st-key-"][class*="_filters"] div[data-baseweb="select"] > div *{color:#fff!important}
[class*="st-key-"][class*="_filters"] [class*="_datebar"]{box-sizing:border-box;height:42px!important;min-height:42px!important}
[class*="st-key-"][class*="_datebox"] .mt-lbl{position:relative;top:-2px}
</style>"""


def _filtered(user: User, prefix: str, by_facility: bool = True):
    """Shared filters. Returns (lines, summary, label) or None when there is
    nothing to show (a message has been written)."""
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Indents could not be loaded.")
        return None
    summ = indents.summary(df)
    current = indents.current_rows(df)
    if not user.sees_all_cities:
        summ = indents.visible_to(summ, user)
        current = current[current["indent_id"].isin(set(summ["indent_id"]))]
    if current.empty:
        st.info("No submitted indents yet." if user.is_owner or user.city_scoped
                else "You have not submitted any indents yet.")
        return None

    dates = delivery_dates(current)
    counts = current.groupby("delivery_date")["indent_id"].nunique().to_dict()
    today_d = config.now_ist().date()
    today = today_d.isoformat()

    def _day(x: str) -> str:
        if x == ALL_DATES:
            return x
        try:
            dd = date.fromisoformat(x)
        except ValueError:
            return x
        return dd.strftime("%a %d %b") + f" ({counts.get(x, 0)})"
    # 6 Dec (user): yesterday / today / tomorrow as buttons. 22 Dec: "All dates" opens a calendar (any day, or all of
    # them; a dot = a day with indents), in place of the "Older date" dropdown
    near = [date.fromordinal(today_d.toordinal() + k).isoformat() for k in (-1, 0, 1)]
    st.markdown(_FILTER_CSS, unsafe_allow_html=True)
    # 27 Dec (user): Delivery date, Dispatch City and Facility in ONE row (they wrap on a phone)
    row = st.container(horizontal=True, vertical_alignment="bottom", gap="small", key=f"{prefix}_filters")
    with row.container(width="content", key=f"{prefix}_datebox"):
        d = common.day_pills(f"{prefix}_date", [x for x in dates if x in near], default=today, fmt=_day, bar=True,
                             keep=True, marks={str(k): int(n) for k, n in counts.items()})
    cities = sorted(current["city"].unique())
    box = [row.container(width=250), row.container(width=250)]       # 11 Dec (user): City and Facility as dropdowns
    if not user.sees_all_cities and len(user.cities) == 1:
        city = user.cities[0]               # mapped to one city: no city filter
        box[0].markdown(f"<span class='mt-muted'>City</span><br><b>{city}</b>", unsafe_allow_html=True)
    else:
        ck = f"{prefix}_city"
        if st.session_state.get(ck) not in ["All cities"] + cities:
            st.session_state[ck] = "All cities"
        city = box[0].selectbox("Dispatch City", ["All cities"] + cities, key=ck) or "All cities"
    one = None if city == "All cities" else city
    facs = config.facilities(one) if one else []
    fac = ""
    if facs:                                # only a city that has facilities (Bangalore, Mumbai)
        fk = f"{prefix}_fac"
        if st.session_state.get(fk) not in [ALL_FAC] + facs:
            st.session_state[fk] = ALL_FAC
        pick = box[1].selectbox("Facility", [ALL_FAC] + facs, key=fk) or ALL_FAC
        fac = "" if pick == ALL_FAC else pick
    st.session_state[f"{prefix}_facility"] = fac
    scope = indents.scope_text(user)
    lines = filter_lines(current, delivery_date=None if d == ALL_DATES else d, city=one, allowed_ids=None)
    if fac and by_facility and not lines.empty:     # the indents placed at this facility only
        own = lines["facility"] if "facility" in lines.columns else [""] * len(lines)
        lines = lines[[config.facility_of(c, f) == fac for c, f in zip(lines["city"], own)]]
    st.session_state[f"{prefix}_ctx"] = (current, d, one)
    label = "_".join(x for x in ("all-dates" if d == ALL_DATES else d, one or "", fac) if x)
    st.session_state[f"{prefix}_desc"] = (f"Delivery: {_fmt_date(d)}   City: {city}"
                                          + (f"   Facility: {fac}" if fac else "")
                                          + f"   All customers   Scope: {scope}")
    if lines.empty:
        st.info("No indents for these filters.")
        return None
    return lines, summ, label


def _guard(user: User) -> bool:
    if not user.sees_production:
        st.error("The production and batching sheets are for the warehouse team and the owner.")
        return False
    return True


def _qty_strip(df: pd.DataFrame, qty: str, lines: pd.DataFrame, unit: str = "Lot") -> None:
    by_lot = df.groupby(unit)[qty].sum() if not df.empty else pd.Series(dtype=float)
    tiles = [("Indents", lines["indent_id"].nunique(), ""), ("Delivery points", lines["store"].nunique(), ""),
             ("Customers", lines["customer"].nunique(), "")]
    tiles += [(f"Total {lot or '(no repacking)'}", f"{q:,.0f}", "to prepare") for lot, q in by_lot.items()]
    st.markdown("<div class='mt-tiles'>" + "".join(
        f"<div class='mt-tile{' good' if sub else ''}'><div class='lbl'>{lbl}</div><div class='val'>{val}</div>"
        f"<div class='sub'>{sub}</div></div>" for lbl, val, sub in tiles) + "</div>", unsafe_allow_html=True)


def _count_tiles(lines: pd.DataFrame) -> None:
    tiles = [("Indents", lines["indent_id"].nunique()), ("Delivery points", lines["store"].nunique()),
             ("Customers", lines["customer"].nunique())]
    st.markdown("<div class='mt-tiles'>" + "".join(
        f"<div class='mt-tile'><div class='lbl'>{lbl}</div><div class='val'>{val}</div><div class='sub'></div></div>"
        for lbl, val in tiles) + "</div>", unsafe_allow_html=True)


def _unmapped_warning(lines: pd.DataFrame, m) -> None:
    gaps = unmapped(lines, m)
    if gaps.empty:
        return
    with st.expander(f"⚠️ {len(gaps)} SKU name(s) have no spec yet: they are kept on separate lines "
                     "(\"spec not mapped\") so they are never clubbed with another product", expanded=False):
        st.caption("Add their Spec-Size (and Grade) in the Mapping Whole tab; production then clubs them.")
        st.dataframe(gaps, hide_index=True, width="stretch")


def render(user: User) -> None:
    common.show_flash()
    st.markdown("### Production sheet")
    st.caption("Step 1 · what to produce, **all customers together**. Variety, repacking and spec size "
               "come from the **New** tab of the Google Sheet. Customers and delivery points are on the "
               "**Batching sheet**.")
    if not _guard(user):
        return
    res = _filtered(user, "ps")
    if res is None:
        return
    lines, summ, label = res
    try:
        m = masters.load_masters()
    except SheetError as e:
        common.sheet_error(e)
        return
    all_lines = lines
    d1 = next_day_mask(lines)
    if d1.any() and st.session_state.get("ps_ctx", (None, ALL_DATES))[1] != ALL_DATES:
        lines = lines[~d1]            # D+1 customers (Zepto Bangalore) get their own section below
    if lines.empty:
        st.info("Only D+1 customer orders for this date: see their section below.")
        _next_day(m)
        return
    prod = production(lines, m)
    if d1.any():
        st.caption(f"{' / '.join(config.next_day_customers())} orders are not in these tables: "
                   "see their own section at the bottom.")
    # 24 Dec (user): only the Production estimate on this page (the Pre-production actual tab is off;
    # its code stays in preprod_city.render_estimate_actual)
    show = common.numbered(prod if prod["Variety"].astype(bool).any() else prod.drop(columns=["Variety"]))
    _estimate_new(all_lines, m, label)
    _next_day(m)
    gaps = not_in_base(all_lines, m) if user.is_full_owner else pd.DataFrame()   # 25 Dec: Creators only
    if not gaps.empty:
        with st.expander(f"⚠️ {len(gaps)} SKU name(s) have an indent but no mapping yet (not in the New "
                         "tab, or their spec is still empty): they show as \"not in New tab\" / \"mapping not "
                         "done\" and are kept on separate lines", expanded=True):
            st.caption("Add them to the New tab (City, Customer, Parent SKU, Customer SKU Name, variety, "
                       "Spec-Repacking, Spec-Size, Spec-Origin). The app re-reads it every few minutes.")
            st.dataframe(gaps, hide_index=True, width="stretch")
    if user.is_owner:
        _publish("Production sheet", PRODUCTION_TAB, show, lines, user, "ps")


_EST_CSS = """<style>
.est-wrap{overflow-x:auto;margin:.25rem 0 1.1rem}
.est-cap{font-size:13px;color:#6b6a65;margin:.2rem 0 .35rem}
.est-ts{margin-left:10px;font-size:12px;color:#27500A;background:#EAF3DE;border-radius:999px;padding:2px 9px;white-space:nowrap}
.est-sheet{border-collapse:collapse;width:100%;font-size:12.5px;font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
.est-sheet th{background:#EAF3DE;color:#27500A;font-weight:500;text-align:left;padding:5px 6px;border:1px solid #cfd8c4;white-space:nowrap}
.est-sheet td{padding:5px 6px;border:1px solid #e6e4dd;color:#1f1f1f;background:#fff;font-weight:400}
.est-sheet td.mk{background:#E6F1FB;color:#0C447C}
.st-key-est_tabs button{background:#fff!important;color:#5f5e5a!important;border:1px solid #d3d1c7!important;border-radius:8px!important;min-height:0!important;padding:3px 12px!important}
.st-key-est_tabs button *{color:inherit!important;font-size:12.5px!important}
.st-key-est_tabs button[data-testid="stBaseButton-pillsActive"]{background:#EAF3DE!important;color:#27500A!important;border-color:#97C459!important}
</style>"""


def _sheet_html(df: pd.DataFrame, mark: str = "") -> str:
    """7 Dec (user): a table drawn like the Excel sheet (green header); `mark` = the column to tint."""
    from html import escape
    mk = ' class="mk"'
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    body = "".join(
        "<tr>" + "".join(f"<td{mk if c == mark else ''}>{escape('' if pd.isna(v) else str(v))}</td>"
                         for c, v in zip(df.columns, row)) + "</tr>"
        for row in df.itertuples(index=False, name=None))
    return f"<div class='est-wrap'><table class='est-sheet'><tr>{head}</tr>{body}</table></div>"


_BAT_CSS = """<style>
.bat-h{font-size:14px;font-weight:600;color:#27500A;margin:1rem 0 .35rem}
.est-sheet td.n,.est-sheet th.n{text-align:right}
.est-sheet td.num{color:#8a8880;width:28px}
.est-sheet tr.st-red td{background:#FDF1F1}
.est-sheet tr.st-yel td{background:#FFF9E3}
.est-sheet tr.st-org td{background:#FFF3E6}
.bat-st{display:inline-block;border-radius:999px;padding:1px 9px;font-size:12px;white-space:nowrap;background:#EAF3DE;color:#27500A}
.bat-st.red{background:#F8DCDC;color:#8A1F1F}.bat-st.yel{background:#FBEFC2;color:#6B4E00}
.bat-st.org{background:#FBE1C4;color:#7A3E00}.bat-st.none{background:#F1EFE8;color:#5f5e5a}
</style>"""
_BAT_TONE = {PO_LOW: "red", NOT_ON_PO: "red", PO_HIGH: "yel", NOT_ON_INDENT: "org", NO_PO: "none"}
_BAT_NUM = ("Indent qty", "PO qty", "Difference")
_NCLS = " class='n'"


def _batch_html(df: pd.DataFrame) -> str:
    """25 Dec (user): a Batching sheet block drawn like the Production sheet tables (pale green header),
    the row lightly tinted by its status and the status as a small coloured chip."""
    head = "".join(f"<th{_NCLS if c in _BAT_NUM else ''}>{escape(str(c))}</th>" for c in df.columns)
    rows = []
    for r in df.to_dict("records"):
        tone = _BAT_TONE.get(r.get("Status"), "")
        cells = []
        for c in df.columns:
            v = r[c]
            v = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
            if c == "Status":
                cells.append(f"<td><span class='bat-st {tone}'>{escape(v)}</span></td>")
            elif c == "#":
                cells.append(f"<td class='num'>{escape(v)}</td>")
            else:
                cells.append(f"<td{_NCLS if c in _BAT_NUM else ''}>{escape(v)}</td>")
        rows.append(f"<tr class='st-{tone}'>" + "".join(cells) + "</tr>" if tone in ("red", "yel", "org")
                    else "<tr>" + "".join(cells) + "</tr>")
    return f"<div class='est-wrap'><table class='est-sheet'><tr>{head}</tr>{''.join(rows)}</table></div>"


def _estimate_pdf(title: str, label: str, sections: list) -> bytes:
    """7 Dec (user): a compact estimate PDF: every item on ONE line (the font shrinks until the widest
    table fits the page), everything left aligned (14 Dec, user), pale green header. sections = [(head, sub, table)]."""
    from fpdf import FPDF

    def t(v) -> str:
        s = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
        for a, b in (("≈", "~"), ("·", "-"), ("–", "-"), ("—", "-"), ("∩", "&"), ("…", "..."), ("\n", " ")):
            s = s.replace(a, b)
        return s.encode("latin-1", "replace").decode("latin-1")

    class _Pdf(FPDF):
        def footer(self):                        # 27 Dec: page numbers
            self.set_y(-7)
            self.set_font("Helvetica", "", 7.5)
            self.set_text_color(120, 120, 120)
            self.cell(0, 4, f"{t(label)}   -   page {self.page_no()} of {{nb}}", align="R")
    pdf = _Pdf(orientation="L", unit="mm", format="A4")
    pdf.set_margins(8, 8, 8)
    pdf.set_auto_page_break(False)
    pdf.add_page()
    full, bottom = pdf.w - 16, pdf.h - 10
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(28, 107, 73)
    pdf.cell(0, 7, t(title), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 4.5, t(label), align="L", new_x="LMARGIN", new_y="NEXT")
    from core import lot_pdf
    for n_sec, (head, sub, df) in enumerate(sections):
        if "Total packs" in df.columns:          # 27 Dec (user): the lot summary has short names and its own look
            lot_pdf.draw(pdf, t, head, sub, df, head.split(" · ")[-1])
            if n_sec + 1 < len(sections):
                pdf.add_page()
            continue
        heads = [t(c) for c in df.columns]
        rows = [[t(v) for v in r] for r in df.itertuples(index=False, name=None)]
        size = 8.0
        while True:
            pdf.set_font("Helvetica", "B", size)
            w = [pdf.get_string_width(x) for x in heads]
            pdf.set_font("Helvetica", "", size)
            for r in rows:
                w = [max(a, pdf.get_string_width(v)) for a, v in zip(w, r)]
            w = [x + 3.5 for x in w]
            if sum(w) <= full or size <= 4.5:
                break
            size -= 0.25
        if sum(w) > full:
            w = [x * full / sum(w) for x in w]
        h = size * 0.56
        x0 = pdf.l_margin

        def header_row():
            pdf.set_x(x0)
            pdf.set_font("Helvetica", "B", size)
            pdf.set_fill_color(234, 243, 222)
            pdf.set_text_color(39, 80, 10)
            pdf.set_draw_color(190, 200, 180)
            for wi, hd in zip(w, heads):
                pdf.cell(wi, h + 0.6, hd, border=1, align="L", fill=True)
            pdf.ln(h + 0.6)
            pdf.set_font("Helvetica", "", size)
            pdf.set_text_color(30, 30, 30)

        if pdf.get_y() + 14 + h * (1 + min(len(rows), 3)) > bottom:
            pdf.add_page()
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(28, 107, 73)
        pdf.cell(0, 5.5, t(head + (f"  ({sub})" if sub else "")), align="L", new_x="LMARGIN", new_y="NEXT")
        header_row()
        for r in rows:
            if pdf.get_y() + h > bottom:
                pdf.add_page()
                header_row()
            pdf.set_x(x0)
            for wi, v in zip(w, r):
                pdf.cell(wi, h, v, border=1, align="L")
            pdf.ln(h)
    return bytes(pdf.output())


def _estimate_xlsx(sheets: dict) -> bytes:
    """7 Dec (user): the estimate Excel with every cell centred."""
    import io
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment
    wb = load_workbook(io.BytesIO(reports.xlsx(sheets)))
    mid = Alignment(horizontal="center", vertical="center")
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = mid
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _sku_opts(m, data, opts_fn):
    """17 Dec (Page_Timing: Production sheet 3.5 s a click, almost all app work): each SKU's countries / counts,
    looked up once and kept 10 minutes for everyone, the same store the Dashboard uses (14 Dec). Before, every
    SKU line was looked up in Combination 1 (about 14 ms each) twice per click (estimate + summary).
    If the store cannot be read, the lookups are still kept for this run."""
    from pages_src.dashboard import _opts_for
    shared = _opts_for()
    if shared is not None:
        return shared
    seen: dict = {}

    def one(r):
        key = tuple(str(r.get(k, "")) for k in ("city", "customer", "customer_sku_name", "parent_sku", "variety", "remarks"))
        if key not in seen:
            seen[key] = opts_fn(m, data, r)
        return seen[key]
    return one


def _estimate_new(lines: pd.DataFrame, m, label: str) -> None:
    """7 Dec (user): ONE Production estimate: a Summary (all customers clubbed, Parent SKU first) and the
    customer-level tables, on screen and in one PDF / one Excel (Summary sheet first, then one per customer)."""
    from core import mapping_sheet, preprod
    from html import escape
    from pages_src.preprod_actual import _opts
    if st.session_state.get("ps_ctx", (None, ALL_DATES))[1] == ALL_DATES:
        st.info("Pick one delivery date.")
        return
    try:
        data = preprod.read_all()
        data["_mapping"] = mapping_sheet.load()
    except SheetError as e:
        common.sheet_error(e)
        return
    dem = preprod.demand(lines, by_variety=True, by_point=True)      # 27 Dec (user): a table per delivery point
    if dem.empty:
        st.info("No items with a quantity for this date.")
        return

    opts = _sku_opts(m, data, _opts)

    blocks = [(h, common.numbered(df).rename(columns={"#": "No."})) for h, df in preprod.estimate_rows(dem, opts)]
    stamps = _block_stamps(dem)         # 14 Dec (user): when each customer's indents were placed / last updated
    # 24 Dec (user): the old Summary is gone; the Lot summary (facility, country, ≈ boxes) comes first everywhere
    lots = _lots(lines, opts)
    one = len(lots) == 1

    def pdf():
        lot_secs = [(f"Lot summary · {city}", "by facility, variety, customer lot, spec (all customers together)", df)
                    for city, df in lots]
        return _estimate_pdf("Production estimate", label,
                             lot_secs + [(h, stamps.get(h, ""), df) for h, df in blocks])

    def excel():
        sheets = {("Lot summary" if one else f"Lots {str(city).replace('PTP ', '')}")[:31]: df for city, df in lots}
        sheets.update({f"{i + 1} {' '.join(h.split(' · ')[:-1])}"[:31]: df for i, (h, df) in enumerate(blocks)})
        return _estimate_xlsx(sheets)

    st.caption("**Lot summary** = all customers together, by facility. Below it: one table per customer and delivery "
               "point. The PDF and the Excel carry the lot summary and every customer.")
    c = st.columns([1, 1, 4])
    c[0].download_button("PDF", pdf, file_name=f"production_estimate_{label}.pdf", mime="application/pdf",
                         icon=":material/picture_as_pdf:", width="stretch", key="est_pdf", on_click="ignore")
    c[1].download_button("Excel", excel, file_name=f"production_estimate_{label}.xlsx", mime=reports.XLSX,
                         icon=":material/download:", width="stretch", key="est_xlsx", on_click="ignore")
    st.markdown(_EST_CSS, unsafe_allow_html=True)   # 7 Dec (user): no tabs: the summary on top, every customer below it
    _lot_summary(lots)
    for head, df in blocks:
        stamp = f"<span class='est-ts'>{escape(stamps[head])}</span>" if stamps.get(head) else ""
        st.markdown(f"<p class='est-cap'>{escape(str(head))}{stamp}</p>", unsafe_allow_html=True)
        st.markdown(_sheet_html(df), unsafe_allow_html=True)


def _lots(lines: pd.DataFrame, opts) -> list:
    """[(city, table)] of the lot summary; never stops the page."""
    from core import lot_summary
    try:
        return lot_summary.build(lines, opts)
    except Exception as e:  # noqa: BLE001
        print(f"[lot_summary] {type(e).__name__}: {e}")
        return []


def _lot_summary(lots: list) -> None:
    """23 Dec (user): Lot summary below everything else. 24 Dec: every city (`lot_summary.cities`), with
    ≈ Boxes / Trays."""
    from html import escape
    for city, df in lots:
        st.markdown(f"<p class='est-cap'>Lot summary · {escape(city)}, by facility · variety · customer lot · spec "
                    "(all customers together)</p>", unsafe_allow_html=True)
        cols = list(df.columns)
        # 27 Dec (user): one column per customer + delivery point ("Swiggy" over "WH1"), all the same width
        first = cols.index("Country") + 1 if "Country" in cols else 0
        last = cols.index("Total packs") if "Total packs" in cols else len(cols)
        pts = set(cols[first:last])
        head = "".join(("<th class='pt'>" if c in pts else "<th>") + escape(str(c)).replace(chr(10), "<br>") + "</th>"
                       for c in cols)
        body = []
        for row in df.to_dict("records"):
            tot = str(row["Parent SKU"]).startswith("Total ")
            cells = []
            for c, v in row.items():
                attr = ""
                if c == "Customer lot" and not tot:
                    attr = ' class="mk"'
                elif (c == "Spec" and v == "not typed") or (c == "≈ Boxes / Trays" and "no spec" in str(v)):
                    attr = ' style="color:#B42318"'
                elif c == "Country":          # 24 Dec (user): fixed width, a long list is cut, hover shows it
                    attr = f' class="cty" title="{escape(str(v))}"'
                elif c == "Remarks":
                    attr = ' class="rmk"'
                elif c in pts:
                    attr = ' class="pt"'
                cells.append(f"<td{attr}>{escape(str(v))}</td>")
            body.append(f"<tr{' class=\'lot-tot\'' if tot else ''}>" + "".join(cells) + "</tr>")
        st.markdown("<style>.est-sheet tr.lot-tot td{font-weight:600;background:#F7F7F4}"
                    ".est-sheet td.cty{max-width:120px;width:120px;overflow:hidden;text-overflow:ellipsis;"
                    "white-space:nowrap}.est-sheet td.rmk{min-width:160px;max-width:260px;white-space:normal}"
                    ".est-sheet.lots td{white-space:nowrap}"
                    ".est-sheet th.pt,.est-sheet td.pt{width:86px;min-width:86px;max-width:86px;text-align:center;"
                    "white-space:normal;line-height:1.25;overflow-wrap:anywhere}"
                    ".est-sheet.lots td.rmk{white-space:normal}</style>"
                    f"<div class='est-wrap'><table class='est-sheet lots'><tr>{head}</tr>{''.join(body)}</table></div>",
                    unsafe_allow_html=True)


def _block_stamps(dem: pd.DataFrame) -> dict:
    """{'Bigbasket · PTP Chennai': 'Updated 14 Dec, 11:42 AM'}: the latest time an indent of that customer was
    placed or edited (whichever is later). A PO / freeze / lock is not an edit of the indent."""
    from datetime import datetime
    try:
        df = indents.read_lines()
    except SheetError:
        return {}
    if df is None or df.empty:
        return {}
    last: dict = {}
    for r in df[df["status"].astype(str) == "Submitted"][["indent_id", "version", "submitted_at",
                                                         "submitted_by"]].to_dict("records"):
        at = str(r["submitted_at"] or "")
        if at > last.get(str(r["indent_id"]), ("", 0, ""))[0]:
            last[str(r["indent_id"])] = (at, int(r["version"] or 1), str(r["submitted_by"] or ""))
    out = {}
    for (city, group), g in dem.groupby(["city", "group"], sort=False):
        ids = {i.strip() for s in g["indents"] for i in str(s).split(",") if i.strip()}
        best = max((last[i] for i in ids if i in last), default=None)
        if not best:
            continue
        try:
            when = datetime.fromisoformat(best[0]).strftime("%d %b, %I:%M %p").lstrip("0").replace(", 0", ", ")
        except ValueError:
            continue
        out[f"{group} · {city}"] = ("Updated " if best[1] > 1 else "Placed ") + when \
            + (f" by {who.name_of(best[2])}" if best[2] else "")     # 24 Dec (user): who
    return out


def _estimate_consolidated(lines: pd.DataFrame, m, label: str) -> None:
    """Owners' trial (24 Nov): every customer clubbed, no names. Per fruit -> variety · box:
    the boxes to take out of primary at each count and in total."""
    from core import mapping_sheet, preprod
    from pages_src.preprod_actual import _opts
    if st.session_state.get("ps_ctx", (None, ALL_DATES))[1] == ALL_DATES:
        st.info("Pick one delivery date.")
        return
    try:
        data = preprod.read_all()
        data["_mapping"] = mapping_sheet.load()
    except SheetError as e:
        common.sheet_error(e)
        return
    dem = preprod.demand(lines, by_variety=True)
    if dem.empty:
        st.info("No items with a quantity for this date.")
        return
    blocks = preprod.consolidated(dem, _sku_opts(m, data, _opts), m.needs_variety)
    lo = sum(int(df["_lo"].sum()) for _, _, df in blocks)
    hi = sum(int(df["_hi"].sum()) for _, _, df in blocks)
    rows = sum(len(df) for _, _, df in blocks)
    missing = sum(int((df["Variety"] == preprod.NO_VARIETY).sum()) for _, _, df in blocks)
    c = st.columns(3)
    c[0].metric("Boxes / trays from primary", f"≈ {lo}" if lo == hi else f"≈ {lo}–{hi}")
    c[1].metric("Fruits · rows", f"{len({(ct, p) for ct, p, _ in blocks})} · {rows}")
    c[2].metric("Variety not chosen", missing)
    st.caption("Trial, owners only. All customers together, no names. Each SKU uses its first country "
               "(Combination 1) and its allowed counts. ≈ Boxes = all at the biggest count … all at the "
               "smallest count. Exact boxes are entered on **Pre-production actual**.")
    show = [(city, parent, common.numbered(df.drop(columns=["_lo", "_hi"]))) for city, parent, df in blocks]
    c = st.columns([1, 1, 4])        # 7 Dec (user): PDF and Excel side by side
    c[0].download_button("PDF", lambda: sections_pdf("Production estimate (consolidated)", [label],
                                                     [(f"{p} · {ct}", "", df) for ct, p, df in show],
                                                     footer="MT Indent - production estimate", page_each=False),
                         file_name=f"estimate_consolidated_{label}.pdf", mime="application/pdf",
                         icon=":material/picture_as_pdf:", width="stretch", key="estc_pdf", on_click="ignore")
    c[1].download_button("Excel", lambda: reports.xlsx({f"{i + 1} {p} {ct.replace('PTP ', '')}"[:31]: df
                                                        for i, (ct, p, df) in enumerate(show)}),
                         file_name=f"estimate_consolidated_{label}.xlsx", mime=reports.XLSX,
                         icon=":material/download:", width="stretch", key="estc_xlsx", on_click="ignore")
    last = None
    for city, parent, df in show:
        if city != last:
            st.markdown(f"### {city}")
            last = city
        st.markdown(f"**{parent}**")
        st.dataframe(df, hide_index=True, width="stretch")


def _by_customer(lines: pd.DataFrame, m, label: str) -> None:
    """Production per customer (stores clubbed, cold rooms apart; all customers of the
    date, Zepto too): one row per Customer SKU Name with its own spec, a qty column
    per store and a total; PDF = one customer per page, Excel = one sheet per customer."""
    blocks = [(h, sub, common.numbered(df)) for h, sub, df in make_ready_by_customer(lines, m)]
    if not blocks:
        st.info("No indents for these filters.")
        return
    desc = st.session_state.get("ps_desc", "")
    c = st.columns([1, 1, 4])
    c[0].download_button(
        "PDF", lambda: sections_pdf("Production by customer", [desc], blocks,
                                    footer="MT Indent - production by customer", page_each=True),
        file_name=f"production_by_customer_{label}.pdf", mime="application/pdf",
        icon=":material/picture_as_pdf:", width="stretch", key="mrc_pdf", on_click="ignore")
    c[1].download_button(
        "Excel", lambda: reports.xlsx({f"{i + 1} {h.split(' · ')[0]}"[:31]: df for i, (h, _, df) in enumerate(blocks)}),
        file_name=f"production_by_customer_{label}.xlsx", mime=reports.XLSX,
        icon=":material/download:", width="stretch", key="mrc_xlsx", on_click="ignore")
    c[2].caption("PDF: one customer per page. Excel: one sheet per customer.")
    for head, sub, df in blocks:
        st.markdown(f"**{head}** <span class='mt-muted'>· {sub}</span>", unsafe_allow_html=True)
        st.dataframe(df, hide_index=True, width="stretch")


def _next_day(m) -> None:
    """D+1 customers (Zepto in Bangalore): processed the day before delivery, so
    they are kept out of the tables above and shown here: today's order first,
    then the next day's order (processed today)."""
    current, d, city = st.session_state.get("ps_ctx", (None, ALL_DATES, None))
    rules = config.next_day_customers()
    if current is None or d == ALL_DATES or not rules:
        return
    names = " / ".join(rules)
    nxt = (date.fromisoformat(d) + timedelta(days=1)).isoformat()
    st.divider()
    st.markdown(f"### {names} orders")
    for day, title, key in ((d, "Today's order", "d0"), (nxt, "Next-day order (process today)", "d1")):
        rows = filter_lines(current, delivery_date=day, city=city, allowed_ids=None)
        rows = rows[next_day_mask(rows)] if not rows.empty else rows
        st.markdown(f"#### {names} · {title} · delivery {_fmt_date(day)}")
        if rows.empty:
            st.caption(f"No {names} indents for {_fmt_date(day)}.")
            continue
        st.caption(f"{rows['indent_id'].nunique()} indent(s) · {rows['store'].nunique()} delivery point(s).")
        t1, t2 = st.tabs(["Make-ready list", "By spec size"])
        with t1:
            mr = make_ready(rows, m)
            if len(mr["City"].unique()) <= 1:
                mr = mr.drop(columns=["City"])
            mr = common.numbered(mr)
            st.dataframe(mr, hide_index=True, width="stretch")
            _downloads(f"{names} {title} make-ready", mr, f"{key}_make_ready_{day}", f"{key}mr", rows)
        with t2:
            p = production(rows, m)
            p = common.numbered(p if p["Variety"].astype(bool).any() else p.drop(columns=["Variety"]))
            st.dataframe(p, hide_index=True, width="stretch",
                         column_config={"Qty": st.column_config.NumberColumn(format="%g")})
            _downloads(f"{names} {title} production", p, f"{key}_production_{day}", f"{key}ps", rows)


def render_batching(user: User) -> None:
    common.show_flash()
    st.markdown("### Batching sheet")
    st.caption("Step 2 · after production and grading: how the ready stock is split per **delivery point** "
               "(city › customer › store), to batch and dispatch each location's order.")
    if not _guard(user):
        return
    res = _filtered(user, "bs", by_facility=False)   # the tab keeps every facility; the page filters below
    if res is None:
        return
    lines, _, label = res
    try:
        m = masters.load_masters()
    except SheetError as e:
        common.sheet_error(e)
        return
    po_qty, po_ids, extras = _po_quantities(lines)
    from core import transfers
    take = transfers.read_take_from()
    parts = []
    for day, part in lines.groupby("delivery_date", sort=True):
        v = with_po(batching(part, m), po_qty, po_ids, [e for e in extras if e["day"] == day])
        v.insert(0, "Delivery date", day)
        parts.append(transfers.add_city_and_source(add_facility(v, part), part, take))   # 5 Dec: Mumbai
    view = pd.concat(parts, ignore_index=True)
    full = view
    fac = st.session_state.get("bs_facility", "")
    if fac and "Facility" in view.columns:          # 11 Dec: only this facility's rows on the page and downloads
        view = view[view["Facility"].astype(str) == fac].reset_index(drop=True)
        if view.empty:
            st.info(f"No indents placed at {fac} for these filters.")
            _sync_batching_tab(full.drop(columns=["Delivery date"]), lines)
            return
    bat = common.numbered(view)
    has_var = bat["Variety"].astype(bool).any()
    has_src = "Take from" in bat.columns
    has_fac = "Facility" in bat.columns and bat["Facility"].astype(str).str.strip().astype(bool).any()
    cols = (["Facility"] if has_fac else []) + (["Customer city", "Take from"] if has_src else []) + \
        ["Parent SKU", "Customer SKU Name"] + \
        (["Variety"] if has_var else []) + ["Lot", "Lot Size", "Spec", "Indent qty", "PO qty", "Difference", "Status"]
    has_rem = bat["Remarks"].astype(bool).any()          # 30 Nov: shown on screen / PDF only when any line has one
    has_ref = bat["PO no"].astype(bool).any() or bat["PO time"].astype(bool).any()   # 2 Dec: PO-only rows, per PO
    cols += (["PO no", "PO time"] if has_ref else []) + (["Remarks"] if has_rem else [])
    points = list(bat.groupby(["Delivery date", "City", "Customer", "Delivery point"], sort=False))
    counts = bat["Status"].value_counts()
    st.caption(" · ".join(f"**{counts.get(k, 0)}** {k.lower()}" for k in
                          (MATCH, PO_LOW, PO_HIGH, NOT_ON_PO, NOT_ON_INDENT, NO_PO))
               + ". Red = PO lower than the indent or not on the PO; yellow = PO higher; orange = on the PO "
                 "but not on the indent.")
    show = bat.drop(columns=([] if has_var else ["Variety"]) + ([] if has_rem else ["Remarks"])
                    + ([] if has_ref else ["PO no", "PO time"])).copy()
    for c_ in ("Indent qty", "PO qty", "Difference"):        # blank, not "None", while there is no PO
        show[c_] = [("+" if c_ == "Difference" and isinstance(x, (int, float)) and x > 0 else "")
                    + fmt_num(x) if x is not None and x != "" and not pd.isna(x) else "" for x in show[c_]]
    # 25 Dec (user): the page shows one block per delivery point, like the PDF, in the Production sheet's look
    st.markdown(_EST_CSS + _BAT_CSS, unsafe_allow_html=True)
    page_cols = ["#"] + [c_ for c_ in cols if c_ in show.columns]
    for i, ((day, city, cust, store), part) in enumerate(show.groupby(
            ["Delivery date", "City", "Customer", "Delivery point"], sort=False), start=1):
        f = str(part["Facility"].iloc[0]) if "Facility" in part.columns and str(part["Facility"].iloc[0]) else ""
        head = f"{i}) {city} / {f + ' / ' if f else ''}{cust} / {store}"
        tab = part[page_cols].reset_index(drop=True)
        tab["#"] = range(1, len(tab) + 1)
        st.markdown(f"<p class='bat-h'>{escape(head)}<span class='est-ts'>{escape(_fmt_date(day))}</span></p>"
                    + _batch_html(tab), unsafe_allow_html=True)
    # 25 Dec (user): the "Take from · warehouse" editor is off this page (its code and the Take_From tab stay)
    if not user.is_full_owner:          # 25 Dec (user): the mapping warning is for Creators only
        pass
    elif m.has_prod_base:
        gaps = not_in_base(lines, m)
        if not gaps.empty:
            with st.expander(f"⚠️ {len(gaps)} SKU name(s) are not in the New tab: their spec shows as "
                             "\"not in New tab\"", expanded=False):
                st.dataframe(gaps, hide_index=True, width="stretch")
    else:
        _unmapped_warning(lines, m)

    # downloads: PDF one section per delivery point, Excel, CSV (no indent numbers)
    now = config.now_ist().strftime("%d %b %Y, %I:%M %p")
    sub = [st.session_state.get("bs_desc", ""), f"{len(points)} delivery points. Generated {now} IST."]
    def _fac(part) -> str:
        f = str(part["Facility"].iloc[0]) if "Facility" in part.columns else ""
        return f"{f} / " if f else ""
    sections = [(f"{i}) {city} / {_fac(part)}{cust} / {store}", _fmt_date(day), part[cols].reset_index(drop=True))
                for i, ((day, city, cust, store), part) in enumerate(points, start=1)]
    from core.reports import xlsx
    c = st.columns([1, 1, 1, 3])
    c[0].download_button("PDF", lambda: sections_pdf("Batching sheet", sub, sections,
                                                     footer="MT Indent - Batching sheet",
                                                     row_fill=STATUS_COLOURS), on_click="ignore",
                         file_name=f"batching_{label}.pdf", mime="application/pdf",
                         icon=":material/picture_as_pdf:", width="stretch")
    c[1].download_button("Excel", lambda: xlsx({"Batching": bat}, row_fill=STATUS_COLOURS), on_click="ignore", file_name=f"batching_{label}.xlsx",
                         mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         icon=":material/download:", width="stretch")
    c[2].download_button("CSV", lambda: bat.to_csv(index=False).encode("utf-8"), on_click="ignore",
                         file_name=f"batching_{label}.csv",
                         mime="text/csv", icon=":material/download:", width="stretch")
    _sync_batching_tab(full.drop(columns=["Delivery date"]), lines)


def _take_from_editor(bat: pd.DataFrame, lines: pd.DataFrame, user: User) -> None:
    """5 Dec (user): the warehouse picks, per line, the facility the stock is taken from. Lines of one indent
    can come from different facilities. Saved to the Take_From tab (last row wins); the Inter-city transfer
    and Pre-Production Actual start from it."""
    from core import transfers
    from core.sheets import get_backend
    rows = bat[[bool(config.stock_facilities(c)) for c in bat["City"]]]
    rows = rows[rows["Status"] != NOT_ON_INDENT] if not rows.empty else rows
    if rows.empty:
        return
    missing = int((rows["Take from"] == "").sum())
    st.markdown("#### Take from · warehouse")
    st.caption("Pick the facility each line's stock is taken from. "
               + (f"**{missing} line(s) not set yet.**" if missing else "Every line is set."))
    parent = {(transfers.k(c), transfers.k(cu), transfers.k(n)): p for c, cu, n, p in
              zip(lines["city"], lines["customer"], lines["customer_sku_name"], lines["parent_sku"])}
    ed = pd.DataFrame({
        "Take from": [x or transfers.CHOOSE for x in rows["Take from"]],
        "Delivery date": rows["Delivery date"].astype(str).values, "City": rows["City"].values,
        "Customer": rows["Customer"].values, "Delivery point": rows["Delivery point"].values,
        "Customer city": rows["Customer city"].values, "Customer SKU Name": rows["Customer SKU Name"].values,
        "Variety": (rows["Variety"].values if "Variety" in rows.columns else [""] * len(rows)),
        "Indent qty": [fmt_num(x) if x not in (None, "") and not pd.isna(x) else "" for x in rows["Indent qty"]]})
    opts = [transfers.CHOOSE] + list(dict.fromkeys(f for c in ed["City"].unique() for f in config.stock_facilities(c)))
    nonce = st.session_state.get("tf_nonce", 0)
    out = st.data_editor(ed, hide_index=True, width="stretch", key=f"tf_ed_{nonce}",
                         disabled=[c for c in ed.columns if c != "Take from"],
                         column_config={"Take from": st.column_config.SelectboxColumn(
                             "Take from ✎", options=opts, required=True, width="medium")})
    changed = [i for i in range(len(ed)) if out["Take from"].iloc[i] != ed["Take from"].iloc[i]]
    if st.button(f"Save facilities · {len(changed)} changed" if changed else "Save facilities", type="primary",
                 icon=":material/save:", key="tf_save", disabled=not changed):
        recs = [{"delivery_date": ed["Delivery date"].iloc[i], "city": ed["City"].iloc[i],
                 "customer": ed["Customer"].iloc[i], "store": ed["Delivery point"].iloc[i],
                 "customer_sku_name": ed["Customer SKU Name"].iloc[i], "variety": ed["Variety"].iloc[i],
                 "parent_sku": parent.get((transfers.k(ed["City"].iloc[i]), transfers.k(ed["Customer"].iloc[i]),
                                           transfers.k(ed["Customer SKU Name"].iloc[i])), ""),
                 "take_from": out["Take from"].iloc[i]} for i in changed]
        try:
            n = transfers.save_take_from(get_backend(), recs, user.email)
        except SheetError as e:
            common.sheet_error(e, "Facilities not saved.")
            return
        st.session_state["tf_nonce"] = nonce + 1
        common.flash("success", f"Saved the facility of {n} line(s).")
        st.rerun()


def _po_quantities(lines: pd.DataFrame) -> tuple[dict, set, list[dict]]:
    """Moved to core.reports.po_quantities (26 Nov: the hourly mail uses it too)."""
    from core.reports import po_quantities
    return po_quantities(lines)


def _sync_batching_tab(view: pd.DataFrame, lines: pd.DataFrame) -> None:
    """24 Nov: the Batching_Sheet tab keeps one row per date + delivery point + SKU (indent qty, PO qty,
    PO − indent), so another sheet can read it. Written when this page shows one delivery date and the
    numbers changed since the last write in this session."""
    from core.sheets import get_backend
    day = st.session_state.get("bs_ctx", (None, ALL_DATES))[1]
    if day == ALL_DATES or view.empty:
        st.caption(f"Pick one delivery date to update the **{BATCHING_TAB}** tab of the Google Sheet.")
        return
    cities = set(lines["city"].unique())
    stamp = config.now_ist().strftime("%Y-%m-%d %H:%M")
    rows = sheet_rows(view, day, stamp)
    sig = hash((day, tuple(sorted(cities)), str([r[:14] + r[15:] for r in rows])))      # all but 'Updated at'
    if st.session_state.get("bs_synced") == sig:
        st.caption(f"**{BATCHING_TAB}** tab of the Google Sheet is up to date for {_fmt_date(day)}.")
        return
    try:
        backend = get_backend()
        existing = backend.read_values(BATCHING_TAB) if BATCHING_TAB in backend.list_tabs() else []
        backend.replace_tab(BATCHING_TAB, merge_sheet(existing, rows, day, cities))
    except SheetError as e:
        st.caption(f"Could not update the {BATCHING_TAB} tab: {e}")
        return
    st.session_state["bs_synced"] = sig
    st.caption(f"**{BATCHING_TAB}** tab of the Google Sheet updated for {_fmt_date(day)} ({len(rows)} rows).")


def _downloads(title: str, table: pd.DataFrame, fname: str, prefix: str, lines: pd.DataFrame) -> None:
    """CSV and PDF of the report on screen, built only when clicked."""
    now = config.now_ist().strftime("%d %b %Y, %I:%M %p")
    sub = [st.session_state.get(f"{prefix}_desc", ""),
           f"{lines['indent_id'].nunique()} indents, {lines['store'].nunique()} stores, "
           f"{len(lines)} lines.   Generated {now} IST."]
    c = st.columns([1, 1, 4])
    c[0].download_button("CSV", lambda: table.to_csv(index=False).encode("utf-8"), file_name=f"{fname}.csv",
                         mime="text/csv", icon=":material/download:", width="stretch", key=f"{prefix}_csv",
                         on_click="ignore")
    c[1].download_button("PDF", lambda: table_pdf(title, sub, table, footer=f"MT Indent - {title}"),
                         file_name=f"{fname}.pdf", mime="application/pdf", icon=":material/picture_as_pdf:",
                         width="stretch", key=f"{prefix}_pdf", on_click="ignore")


PRODUCTION_TAB = "Production_Sheet"
BATCHING_TAB = "Batching_Sheet"


def _publish(title: str, tab: str, table: pd.DataFrame, lines: pd.DataFrame, user: User, prefix: str) -> None:
    """Owner: overwrite a report tab in the Google Sheet with the table on
    screen (filters + time in the first rows)."""
    from core.sheets import get_backend

    c = st.columns([1.6, 4])
    if c[0].button("Write to Google Sheet", icon=":material/table_view:", width="stretch", key=f"{prefix}_pub",
                   help=f"Replaces the '{tab}' tab with this {title.lower()}"):
        now = config.now_ist().strftime("%d %b %Y, %I:%M %p")
        values = [[title],
                  [st.session_state.get(f"{prefix}_desc", "")],
                  [f"{lines['indent_id'].nunique()} indents · {len(lines)} lines · generated {now} IST "
                   f"by {user.email}"],
                  [],
                  list(table.columns)] + table.astype(object).where(table.notna(), "").values.tolist()
        try:
            with st.spinner("Writing to the Google Sheet…"):
                get_backend().replace_tab(tab, values)
        except SheetError as e:
            c[1].error(f"Not written. {e}")
            return
        c[1].success(f"'{tab}' tab updated ({len(table)} rows).")


