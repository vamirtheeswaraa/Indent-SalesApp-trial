"""Production reports (owner and warehouse; not sales):
1. Production sheet - total to produce and grade, all customers together.
2. Batching sheet   - the same stock split per delivery point for dispatch."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core import config, indents, masters, reports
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
    # 6 Dec (user): yesterday / today / tomorrow as buttons; older dates behind "All dates"
    near = [date.fromordinal(today_d.toordinal() + k).isoformat() for k in (-1, 0, 1)]
    recent = [x for x in dates if x in near]
    pills = recent + [ALL_DATES]
    dk = f"{prefix}_date"
    if st.session_state.get(dk) not in pills:
        st.session_state[dk] = today if today in recent else (recent[0] if recent else ALL_DATES)
    d = st.segmented_control("Delivery date", pills, key=dk, format_func=_day, required=True) or ALL_DATES
    if d == ALL_DATES:
        older = [x for x in dates if x not in recent]
        if older:
            pk = st.selectbox("Older date", [ALL_DATES] + older, key=f"{prefix}_older", format_func=_day)
            if pk != ALL_DATES:
                d = pk
    cities = sorted(current["city"].unique())
    st.markdown(_FILTER_CSS, unsafe_allow_html=True)
    box = st.container(key=f"{prefix}_filters").columns([1, 1, 2])   # 11 Dec (user): City and Facility as dropdowns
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


FRUIT_ICON = {"apple": "🍎", "avocado": "🥑", "blueberry": "🫐", "kiwi": "🥝", "mandarin": "🍊", "orange": "🍊",
              "grapefruit": "🍊", "grapes": "🍇", "grape": "🍇", "litchi": "🍒", "longan": "🍒", "pear": "🍐",
              "mango": "🥭", "pomegranate": "🍎", "dragon fruit": "🐉", "garlic": "🧄", "cherry": "🍒"}


def fruit_icon(name: str) -> str:
    n = str(name).casefold()
    return next((v for k, v in FRUIT_ICON.items() if k in n), "🧺")


def _fruit_cards(df: pd.DataFrame, key: str, col: str = "Parent SKU", **kw) -> None:
    """Glass redesign (30 Nov): one card per fruit instead of one long table."""
    if df.empty or col not in df.columns:
        st.dataframe(df, hide_index=True, width="stretch", **kw)
        return
    for i, (fruit, part) in enumerate(df.groupby(col, sort=False)):
        with common.card(f"{key}_{i}"):
            c = st.columns([4, 1], vertical_alignment="center")
            c[0].markdown(f"### {fruit_icon(fruit)} {fruit}")
            c[1].markdown(f"<div class='gl-d' style='text-align:right'>{len(part)} row{'s' if len(part) != 1 else ''}"
                          "</div>", unsafe_allow_html=True)
            part = part.drop(columns=[col])
            if "#" in part.columns:
                part = part.assign(**{"#": range(1, len(part) + 1)})
            st.dataframe(part, hide_index=True, width="stretch", **kw)


VIEWS = ["Make-ready list", "By spec size", "By customer", "Production Actual", "Processed"]


def render(user: User) -> None:
    common.page_head("Production sheet", "What to produce, all customers together · variety, repacking and spec "
                     "size come from the New tab · customers and delivery points are on the Batching sheet", user)
    common.show_flash()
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
    _count_tiles(lines)
    gaps = not_in_base(all_lines, m)
    if not gaps.empty:
        with common.card("ps_gaps"):
            common.html(f"<div class='gl-row'><span style='font-size:20px'>⚠</span><div><b>{len(gaps)} SKU name(s) "
                        "need a spec</b><div class='gl-d'>They have an indent but no mapping yet (not in the New tab, "
                        "or their spec is still empty), so they stay on their own lines until mapped.</div></div></div>")
            with st.expander("Show them"):
                st.caption("Add them to the New tab (City, Customer, Parent SKU, Customer SKU Name, variety, "
                           "Spec-Repacking, Spec-Size, Spec-Origin). The app re-reads it every few minutes.")
                st.dataframe(gaps, hide_index=True, width="stretch")
    if d1.any():
        st.caption(f"{' / '.join(config.next_day_customers())} orders are not in these tables: "
                   "see their own section at the bottom.")
    names = VIEWS + (["Estimate (new sheet)", "Estimate (consolidated)"] if user.is_owner else [])
    if st.session_state.get("ps_view") not in names:
        st.session_state["ps_view"] = names[0]
    view = st.segmented_control("View", names, key="ps_view", required=True, label_visibility="collapsed") or names[0]
    show = common.numbered(prod if prod["Variety"].astype(bool).any() else prod.drop(columns=["Variety"]))
    if view == "By spec size":
        _downloads("Production sheet", show, f"production_{label}", "ps", lines)
        _fruit_cards(show, "ps_spec", column_config={
            "Qty": st.column_config.NumberColumn(format="%g"),
            "Total": st.column_config.TextColumn(help="All customers clubbed for the same parent SKU, repacking, "
                                                      "spec size and lot size: Kg packs in kilos, else in repacking units")})
        st.caption("**Total** = all customers clubbed per parent SKU + repacking + spec size + lot size: Kg packs "
                   "in **kilos** (700 × 1 Kg = 700 Kg), others in repacking units (10 + 20 two-piece packs = "
                   "30 Punnet). **Boxes @ count**: for piece packs, the boxes needed at each count of the spec "
                   "size (pieces ÷ count, rounded up; e.g. 440 pcs → 22C: 20, 24C: 19).")
    elif view == "Make-ready list":
        mr = make_ready(lines, m)
        if len(mr["City"].unique()) <= 1:
            mr = mr.drop(columns=["City"])
        mr = common.numbered(mr)
        st.session_state["mr_desc"] = st.session_state.get("ps_desc", "")
        _downloads("Make-ready list", mr, f"make_ready_{label}", "mr", lines)
        _fruit_cards(mr, "ps_mr")
        st.caption("For the ground team: **all customers and all sizes together**. Punnets / packs are counted as "
                   "packs; fruit going **loose** into a tray or box shows as pieces or kg (7 pcs loose, not "
                   "7 trays); a box pack counts boxes. **Fruit needed**: pieces for piece packs, kg for kg packs. "
                   "**Spec Size**: pieces at each count of the spec (New tab), e.g. 20C : 100PC | 22C : 100PC; otherwise the spec.")
    else:
        with common.card("ps_view_" + view.split()[0].lower()):
            if view == "By customer":
                _by_customer(all_lines, m, label)
            elif view == "Production Actual":
                _production_actual(label)
            elif view == "Processed":
                _processed(label)
            elif view == "Estimate (new sheet)":
                _estimate_new(all_lines, m, label)
            else:
                _estimate_consolidated(all_lines, m, label)
    _next_day(m)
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


def _estimate_pdf(title: str, label: str, sections: list) -> bytes:
    """7 Dec (user): a compact estimate PDF: every item on ONE line (the font shrinks until the widest
    table fits the page), everything left aligned (14 Dec, user), pale green header. sections = [(head, sub, table)]."""
    from fpdf import FPDF

    def t(v) -> str:
        s = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
        for a, b in (("≈", "~"), ("·", "-"), ("–", "-"), ("—", "-"), ("∩", "&")):
            s = s.replace(a, b)
        return s.encode("latin-1", "replace").decode("latin-1")

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_margins(8, 8, 8)
    pdf.set_auto_page_break(False)
    pdf.add_page()
    full, bottom = pdf.w - 16, pdf.h - 9
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(28, 107, 73)
    pdf.cell(0, 7, t(title), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 4.5, t(label), align="L", new_x="LMARGIN", new_y="NEXT")
    for head, sub, df in sections:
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
    dem = preprod.demand(lines, by_variety=True)
    if dem.empty:
        st.info("No items with a quantity for this date.")
        return

    def opts(r):
        return _opts(m, data, r)

    blocks = [(h, common.numbered(df).rename(columns={"#": "No."})) for h, df in preprod.estimate_rows(dem, opts)]
    stamps = _block_stamps(dem)         # 14 Dec (user): when each customer's indents were placed / last updated
    parts: dict = {}
    for city, parent, df in preprod.consolidated(dem, opts, m.needs_variety):
        d = df.drop(columns=["_lo", "_hi"], errors="ignore").copy()
        if "Parent SKU" not in d.columns:
            d.insert(0, "Parent SKU", parent)
        parts.setdefault(city, []).append(d)
    summ = [(city, common.numbered(pd.concat(v, ignore_index=True)).rename(columns={"#": "No."})) for city, v in parts.items()]
    one = len(summ) == 1

    def s_name(city) -> str:
        return "Summary" if one else f"Summary {str(city).replace('PTP ', '')}"[:31]

    def pdf():
        secs = [(f"Summary · {city}", "all customers together", df) for city, df in summ]
        return _estimate_pdf("Production estimate", label, secs + [(h, stamps.get(h, ""), df) for h, df in blocks])

    def excel():
        sheets = {s_name(city): df for city, df in summ}
        sheets.update({f"{i + 1} {h.split(' · ')[0]}"[:31]: df for i, (h, df) in enumerate(blocks)})
        return _estimate_xlsx(sheets)

    st.caption("**Summary** = all customers together. The customer sheets = each customer's own items. "
               "The PDF and the Excel carry the summary and every customer.")
    c = st.columns([1, 1, 4])
    c[0].download_button("PDF", pdf, file_name=f"production_estimate_{label}.pdf", mime="application/pdf",
                         icon=":material/picture_as_pdf:", width="stretch", key="est_pdf", on_click="ignore")
    c[1].download_button("Excel", excel, file_name=f"production_estimate_{label}.xlsx", mime=reports.XLSX,
                         icon=":material/download:", width="stretch", key="est_xlsx", on_click="ignore")
    st.markdown(_EST_CSS, unsafe_allow_html=True)   # 7 Dec (user): no tabs: the summary on top, every customer below it
    for city, df in summ:
        st.markdown(f"<p class='est-cap'>Summary · {escape(str(city))}, all customers together</p>", unsafe_allow_html=True)
        st.markdown(_sheet_html(df), unsafe_allow_html=True)
    for head, df in blocks:
        stamp = f"<span class='est-ts'>{escape(stamps[head])}</span>" if stamps.get(head) else ""
        st.markdown(f"<p class='est-cap'>{escape(str(head))}{stamp}</p>", unsafe_allow_html=True)
        st.markdown(_sheet_html(df), unsafe_allow_html=True)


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
    for r in df[df["status"].astype(str) == "Submitted"][["indent_id", "version", "submitted_at"]].to_dict("records"):
        at = str(r["submitted_at"] or "")
        if at > last.get(str(r["indent_id"]), ("", 0))[0]:
            last[str(r["indent_id"])] = (at, int(r["version"] or 1))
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
        out[f"{group} · {city}"] = ("Updated " if best[1] > 1 else "Placed ") + when
    return out


def _estimate_consolidated(lines: pd.DataFrame, m, label: str) -> None:
    """Owners' trial (24 Nov): every customer clubbed, no names. Per fruit -> variety · box:
    the boxes to take out of primary at each count and in total."""
    from core import mapping_sheet, preprod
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
    blocks = preprod.consolidated(dem, lambda r: _opts(m, data, r), m.needs_variety)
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
    common.page_head("Batching sheet", "After production and grading: how the ready stock is split per delivery "
                     "point (city › customer › store), to batch and dispatch each location's order", user)
    common.show_flash()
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
    cols = (["Customer city", "Take from"] if has_src else []) + ["Parent SKU", "Customer SKU Name"] + \
        (["Variety"] if has_var else []) + ["Lot", "Lot Size", "Spec", "Indent qty", "PO qty", "Difference", "Status"]
    has_rem = bat["Remarks"].astype(bool).any()          # 30 Nov: shown on screen / PDF only when any line has one
    has_ref = bat["PO no"].astype(bool).any() or bat["PO time"].astype(bool).any()   # 2 Dec: PO-only rows, per PO
    cols += (["PO no", "PO time"] if has_ref else []) + (["Remarks"] if has_rem else [])
    points = list(bat.groupby(["Delivery date", "City", "Customer", "Delivery point"], sort=False))
    counts = bat["Status"].value_counts()
    show = bat.drop(columns=([] if has_var else ["Variety"]) + ([] if has_rem else ["Remarks"])
                    + ([] if has_ref else ["PO no", "PO time"])).copy()
    for c_ in ("Indent qty", "PO qty", "Difference"):        # blank, not "None", while there is no PO
        show[c_] = [("+" if c_ == "Difference" and isinstance(x, (int, float)) and x > 0 else "")
                    + fmt_num(x) if x is not None and x != "" and not pd.isna(x) else "" for x in show[c_]]
    fills = {k: f"background-color: #{v}; color: #1a1a1a" for k, v in STATUS_COLOURS.items()}
    # Glass redesign (30 Nov): status chips with counts, one card per delivery point
    look = [PO_LOW, PO_HIGH, NOT_ON_PO, NOT_ON_INDENT]
    n_look = int(sum(counts.get(k, 0) for k in look))
    opts = [f"All · {len(bat)}", f"Needs a look · {n_look}"] + [f"{k} · {counts.get(k, 0)}" for k in
                                                                 (PO_LOW, PO_HIGH, NOT_ON_PO, NOT_ON_INDENT, NO_PO, MATCH)
                                                                 if counts.get(k, 0)]
    keep = st.session_state.get("bs_status_keep", "")
    start = next((o for o in opts if o.rsplit(" · ", 1)[0] == keep), opts[1] if n_look else opts[0])
    k = f"bs_status_{len(bat)}"
    if k in st.session_state and st.session_state[k] not in opts:
        st.session_state.pop(k)
    pick = st.pills("Status", opts, default=start, key=k, label_visibility="collapsed") or opts[0]
    st.session_state["bs_status_keep"] = pick.rsplit(" · ", 1)[0]
    want = pick.rsplit(" · ", 1)[0]
    keep_rows = (show["Status"].isin(look) if want == "Needs a look" else
                 show["Status"] == want if want != "All" else pd.Series(True, index=show.index))
    hidden = int((~keep_rows).sum())
    for i, ((day, city, cust, store), part) in enumerate(show[keep_rows].groupby(
            ["Delivery date", "City", "Customer", "Delivery point"], sort=False)):
        with common.card(f"bs_pt_{i}"):
            st.markdown(f"### {cust} · {store}")
            st.caption(f"{city} · delivery {_fmt_date(day)} · {len(part)} item(s)")
            part = part.drop(columns=["Delivery date", "City", "Customer", "Delivery point"])
            if "#" in part.columns:
                part = part.assign(**{"#": range(1, len(part) + 1)})
            st.dataframe(part.style.apply(lambda r: [fills.get(r["Status"], "")] * len(r), axis=1),
                         hide_index=True, width="stretch",
                         column_config={"Spec": st.column_config.TextColumn(width="medium")})
    if hidden:
        st.caption(f"{hidden} line(s) are hidden by the status filter · pick “All” to see them. "
                   "Red = PO lower than the indent or not on the PO; yellow = PO higher; orange = on the PO "
                   "but not on the indent.")
    if m.has_prod_base:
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


def _opts(m, data, r) -> dict:
    """Countries for one SKU (estimate tabs): the New Mapping sheet first (Combination 1, then its
    Parent tab), else the old masters (Batching_Master / New tab / Mapping Whole)."""
    from core import config, mapping_sheet, preprod
    unit = "Tray" if str(r["parent_sku"]).casefold() in {p.casefold() for p in config.tray_parents()} else "Box"
    combos, parent = data.get("_mapping", (None, None)) if mapping_sheet.use_new() else (None, None)
    o = mapping_sheet.options(combos, parent, r["city"], r["customer"], r["customer_sku_name"], r["parent_sku"],
                              r.get("variety", ""), unit)
    if not o:
        o = preprod.country_options(m, data[preprod.BATCHING_MASTER], r["city"], r["customer"],
                                    r["customer_sku_name"], r["parent_sku"])
    return o or {preprod.ANY: {"spec": [], "unit": "Box", "box_kg": None, "source": "none"}}


def _production_actual(label: str) -> None:
    """25 Nov: what was put on the grading tables (saved on Pre-Production Actual), for the
    date and city picked above."""
    from core import prod_actual as pa
    _, d, city = st.session_state.get("ps_ctx", (None, ALL_DATES, None))
    v = pa.view(pa.read(), None if d == ALL_DATES else d, city or None)
    if v.empty:
        st.info("Nothing saved for this date yet. Add it on **Pre-Production Actual**.")
        return
    c = st.columns(4)
    c[0].metric("Entries", len(v))
    c[1].metric("Fruits", v["Fruit"].nunique())
    c[2].metric("Boxes", f"{pd.to_numeric(v['Boxes'], errors='coerce').sum():g}")
    c[3].metric("Kg on tables", f"{v['Kg on table'].sum():,.1f}")
    show = v if d == ALL_DATES else v.drop(columns=["Date"])
    if city:
        show = show.drop(columns=["City"])
    st.dataframe(common.numbered(show), hide_index=True, width="stretch")
    st.download_button("CSV", data=lambda: v.to_csv(index=False).encode(), file_name=f"production_actual_{label}.csv",
                       mime="text/csv", key="pa_csv", on_click="ignore", icon=":material/download:")


def _processed(label: str) -> None:
    """25 Nov: MT / GT / dump out of each lot (saved on the Processed page), like the team's sheet."""
    from core import processed as pr
    _, d, city = st.session_state.get("ps_ctx", (None, ALL_DATES, None))
    v = pr.latest(pr.read(), None if d == ALL_DATES else d, city or None)
    if v.empty:
        st.info("Nothing processed for this date yet. Enter it on **Processed**.")
        return
    used = pd.to_numeric(v["used_kg"], errors="coerce").sum()
    mt = pd.to_numeric(v["mt_kg"], errors="coerce").sum()
    c = st.columns(4)
    c[0].metric("Rows", len(v))
    c[1].metric("Used kg", f"{used:,.1f}")
    c[2].metric("MT kg", f"{mt:,.1f}")
    c[3].metric("Efficiency", f"{round(mt / used * 100)}%" if used else "–")
    show = pr.view(v)

    def _colour(val):
        try:
            n = float(str(val).rstrip("%")) / 100
        except ValueError:
            return ""
        return ("background-color:#E6F4EA;color:#1E7B34" if n >= 0.9 else
                "background-color:#FFF4D6;color:#8A5A00" if n >= 0.85 else "background-color:#FDECEC;color:#B42318")
    st.dataframe(common.numbered(show).style.map(_colour, subset=["Efficiency"]), hide_index=True, width="stretch")
    st.download_button("CSV", data=lambda: v.to_csv(index=False).encode(), file_name=f"processed_{label}.csv",
                       mime="text/csv", key="pr_csv", on_click="ignore", icon=":material/download:")
