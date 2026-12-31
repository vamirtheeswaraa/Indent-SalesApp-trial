"""Home: a one-screen summary of today's / tomorrow's indents.

Buttons for Create indent and Upload PO, three tiles (indents, PO uploaded,
waiting for PO), and one single-line row per customer that has an indent,
with its status: green = PO uploaded for every store, yellow = waiting for
PO. Customers without an indent are not listed. The list scrolls inside a
fixed box so the page fits one laptop or phone screen.
"""
from __future__ import annotations

from datetime import date, timedelta
from html import escape

import streamlit as st

from core import config, indents, who
from core.auth import User
from core.schema import STATUS_FROZEN, WAITING_FOR_PO
from core.sheets import SheetError
from pages_src import common, indent_actions


def _fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d:%a %d %b}"      # 6 Dec (user): the date, no Today / Tomorrow


def _tile(label: str, value, sub: str = "", tone: str = "") -> str:
    return (f"<div class='mt-tile {tone}'><div class='lbl'>{escape(label)}</div>"
            f"<div class='val'>{value}</div><div class='sub'>{escape(sub)}</div></div>")


def render(user: User) -> None:
    _page(user)


@st.fragment
def _page(user: User) -> None:
    """Home page body as a fragment: its toggles and filters rerun only this
    part, not the whole app (faster, smoother). st.rerun() inside still
    reruns the whole app when a full refresh is needed."""
    common.show_flash()
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Data could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    summ = summ[summ["status"] != "Cancelled"] if not summ.empty else summ
    today = config.now_ist().date()

    # ---- one aligned row: title · delivery day · Create indent · Upload PO
    days = [(today + timedelta(days=k)).isoformat() for k in (-1, 0, 1, 2)]      # 6 Dec (user): D-1 .. D+2
    k = "home_day"
    if k not in st.session_state or st.session_state[k] not in days:
        st.session_state[k] = today.isoformat()
    rows_all = summ
    waiting_all = int(summ["status"].isin(WAITING_FOR_PO).sum()) if not summ.empty else 0
    with st.container(key="mtbar_home"):
        c = st.columns([1.35, 2.05, 1, 1], vertical_alignment="center", gap="small")
        c[0].markdown(f"<div class='mt-h'>Daily operations<span>{escape(indents.scope_text(user))}</span></div>",
                      unsafe_allow_html=True)
        day = c[1].segmented_control("Delivery date", days, key=k, format_func=_fmt_day, required=True,
                                     label_visibility="collapsed") or today.isoformat()
        if c[2].button("Create indent", icon=":material/add_circle:", type="primary", width="stretch"):
            st.switch_page(common.PAGES["indent"])
        if c[3].button(f"Upload PO · {waiting_all}" if waiting_all else "Upload PO",
                       icon=":material/upload_file:", type="primary", width="stretch", key="home_po_btn",
                       help="Indents waiting for a PO, and the PO upload"):
            st.switch_page(common.PAGES["po"])
    cities = sorted(set(rows_all["city"].astype(str))) if not rows_all.empty else []
    city = None
    if len(cities) > 1:
        city = st.pills("Dispatch City", ["All cities"] + cities, default="All cities", key="home_city",
                        label_visibility="collapsed")
    rows = rows_all[rows_all["delivery_date"].astype(str) == day] if not rows_all.empty else rows_all
    if city and city != "All cities":
        rows = rows[rows["city"] == city]

    if rows.empty:
        st.info(f"No indents for {_fmt_day(day)} yet.")
        indent_actions.show_dialog(user)
        return

    done = int((rows["status"] == STATUS_FROZEN).sum())
    waiting = int(rows["status"].isin(WAITING_FOR_PO).sum())
    n = len(rows)
    st.markdown("<div class='mt-tiles k3'>" + "".join([
        _tile("Indents", n, f"{rows['customer'].nunique()} customer(s)", "info"),
        _tile("PO uploaded", done, "done", "good"),
        _tile("Waiting for PO", waiting, "no PO yet", "warn" if waiting else ""),
    ]) + "</div>"
        f"<div class='mt-bar'><span style='width:{done / n * 100:.2f}%;background:#2da44e'></span>"
        f"<span style='width:{waiting / n * 100:.2f}%;background:#e3b341'></span></div>",
        unsafe_allow_html=True)

    # ---- one line per customer with an indent; the list scrolls inside its box
    groups = list(rows.groupby(["customer", "city"], sort=True))
    # customers still waiting first
    groups.sort(key=lambda g: (int(g[1]["status"].isin(WAITING_FOR_PO).sum()) == 0, str(g[0][0]).casefold()))
    lines = indents.current_rows(df) if not df.empty else df
    st.markdown(_LIST_CSS, unsafe_allow_html=True)
    box = (st.container(height=470, key="mt_home_list", border=False) if len(groups) > 8
           else st.container(key="mt_home_list", border=False))
    for i, ((cust, c_city), part) in enumerate(groups):
        d = int((part["status"] == STATUS_FROZEN).sum())
        w = int(part["status"].isin(WAITING_FOR_PO).sum())
        state = ":green[PO uploaded]" if w == 0 else f":orange[Waiting for PO · {w}]"
        dest = ""
        if "customer_city" in part.columns:
            ccs = sorted({str(x).strip() for x in part["customer_city"]
                          if str(x).strip() and str(x).strip().lower() != "nan"
                          and str(x).strip().casefold() != str(c_city).strip().casefold()})
            if ccs:
                dest = " → " + ", ".join(ccs)
        with box.container(key=f"hl_{'done' if w == 0 else 'open'}_{i}"):   # 2 Dec: click a customer to open it
            with st.expander(f"**{cust}** · {c_city}{dest} &nbsp;·&nbsp; {d}/{len(part)} PO &nbsp;·&nbsp; {state}"):
                for r in part.itertuples():
                    _indent_row(r, lines, user)
                if st.button(f"Create indent for {cust}", icon=":material/add_circle:", key=f"hl_new_{i}"):
                    _create_for(day, str(c_city), str(cust))
    indent_actions.show_dialog(user)


_LIST_CSS = """<style>
[class*="st-key-hl_open_"] details { border-left: 5px solid #e3b341 !important; }
[class*="st-key-hl_done_"] details { border-left: 5px solid #2da44e !important; }
[class*="st-key-hl_"] { margin-bottom: -.4rem; }
</style>"""


def _indent_row(r, lines, user: User) -> None:
    """2 Dec: one indent of the opened customer: View indent · Open / edit · Upload PO (or View PO)."""
    from pages_src import po_upload
    waiting = r.status in WAITING_FOR_PO
    c = st.columns([2.2, 1, 1, 1], vertical_alignment="center")
    d = who.current_all().get(r.indent_id) or {}
    by = (f"<br><span class='mt-muted' style='font-size:12px'>{who.text(d)}</span>" if d else "")
    c[0].markdown(f"**{r.indent_id}** · {r.store} · {r.lines} item{'s' if r.lines != 1 else ''}{by}",
                  unsafe_allow_html=True)
    with c[1].popover("View indent", icon=":material/visibility:", width="stretch"):
        st.markdown(f"**{r.indent_id}** · {r.customer} · {r.store} · delivery {_fmt_day(str(r.delivery_date))}")
        st.markdown(who.CSS + who.html(who.current_all().get(r.indent_id)), unsafe_allow_html=True)
        po_upload._items_table(lines, r.indent_id)
    if c[2].button("Open · edit", icon=":material/edit:", key=f"hl_open_{r.indent_id}", width="stretch"):
        st.session_state["mi_open"] = r.indent_id          # All indents opens this indent (edit, PO, history)
        st.switch_page(common.PAGES["my_indents"])
    if waiting:                              # 25 Dec (user): a PO is uploaded only on the Upload PO page
        if c[3].button("Go to Upload PO", icon=":material/upload_file:", key=f"hl_po_{r.indent_id}",
                       width="stretch"):
            st.switch_page(common.PAGES["po"])
    elif c[3].button("View PO", icon=":material/description:", key=f"hl_vpo_{r.indent_id}", width="stretch"):
        po_upload._po_dialog_view(r, lines, user)


def _create_for(day: str, city: str, customer: str) -> None:
    """2 Dec: Create indent with the day, city and customer already picked (unsaved work in the form is kept)."""
    from pages_src import state
    if not state.has_unsaved_work():
        state.start_new()
        for f, v in (("delivery_date", day), ("city", city), ("customer", customer)):
            state.set_header_field(f, v)
    st.switch_page(common.PAGES["indent"])
