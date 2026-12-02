"""Home: a one-screen summary of today's / tomorrow's indents.

Buttons for Create indent and Upload PO, three tiles (indents, PO uploaded,
waiting for PO), and one single-line row per customer that has an indent,
with its status: green = PO uploaded for every store, yellow = waiting for
PO. Customers without an indent are not listed. The list scrolls inside a
fixed box so the page fits one laptop or phone screen.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from html import escape

import streamlit as st

from core import config, indents
from core.auth import User
from core.schema import STATUS_FROZEN, WAITING_FOR_PO
from core.sheets import SheetError
from pages_src import common, indent_actions


def _fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    diff = (d - config.now_ist().date()).days
    word = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(diff, "")
    return f"{word} · {d:%d %b}" if word else f"{d:%a %d %b}"


def _tile(label: str, value, sub: str = "", tone: str = "") -> str:
    return (f"<div class='mt-tile {tone}'><div class='lbl'>{escape(label)}</div>"
            f"<div class='val'>{value}</div><div class='sub'>{escape(sub)}</div></div>")


def render(user: User) -> None:
    _page(user)


@st.fragment
def _page(user: User) -> None:
    """Home (Glass redesign, 30 Nov): what needs you first (indents waiting for a PO, each with its
    Upload PO button), every customer with its PO state, and the day at a glance on the right.
    A fragment: its switches rerun only this part."""
    today = config.now_ist().date()
    # 1 Dec (user): Yesterday / Today / Tomorrow; Today is chosen after every sign-in
    days = [(today + timedelta(days=k)).isoformat() for k in (-1, 0, 1)]
    k = "home_day"
    if k not in st.session_state or st.session_state[k] not in days:
        st.session_state[k] = today.isoformat()
    hour = config.now_ist().hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    first = (user.label or "").split()[0] if user.label and "@" not in user.label else ""
    day_txt = date.fromisoformat(st.session_state[k]).strftime("%A %d %B").replace(" 0", " ")
    act = common.page_head(f"{hello}{', ' + first if first else ''}",
                           f"{day_txt} · {indents.scope_text(user)}", user, widths=[4.6])
    with act[0]:
        day = st.segmented_control("Delivery day", days, key=k, format_func=_fmt_day, required=True,
                                   label_visibility="collapsed") or today.isoformat()
    common.show_flash()
    try:
        df = indents.read_lines()
    except SheetError as e:
        common.sheet_error(e, "Data could not be loaded.")
        return
    summ = indents.visible_to(indents.summary(df), user)
    summ = summ[summ["status"] != "Cancelled"] if not summ.empty else summ
    rows = summ[summ["delivery_date"].astype(str) == day] if not summ.empty else summ

    # 30 Nov evening (user): Create indent and Upload PO side by side on top, next to the title, as before
    n_wait = int(rows["status"].isin(WAITING_FOR_PO).sum()) if not rows.empty else 0
    with st.container(key="home_top_btns"):
        tb = st.columns([5, 1.5, 1.6], vertical_alignment="bottom")
        if tb[1].button("Create indent", icon=":material/add:", type="primary", width="stretch", key="home_new_top"):
            st.switch_page(common.PAGES["indent"])
        if tb[2].button(f"Upload PO · {n_wait}" if n_wait else "Upload PO", icon=":material/upload_file:",
                        width="stretch", key="home_po_btn_top"):
            st.switch_page(common.PAGES["po"])
    left, right = st.columns([3, 2], gap="medium")
    if rows.empty:
        with left, common.card("home_empty"):
            common.html(f"<h3>No indents for {escape(_fmt_day(day))} yet</h3>")
            st.caption("Indents for this day show here as soon as they are submitted.")
            if st.button("Create indent", icon=":material/add:", type="primary", key="home_new0"):
                st.switch_page(common.PAGES["indent"])
        indent_actions.show_dialog(user)
        return

    waiting = rows[rows["status"].isin(WAITING_FOR_PO)].sort_values(["expected_time", "customer"])
    done = int((rows["status"] == STATUS_FROZEN).sum())
    n = len(rows)
    with left:
        with common.card("home_needs"):
            h = st.columns([3, 1.4], vertical_alignment="center")
            if waiting.empty:
                h[0].markdown("### All POs are in")
                st.caption("Every indent for this day has its PO. Nothing waits for you here.")
            else:
                h[0].markdown(f"### Needs you · {len(waiting)} PO{'s' if len(waiting) != 1 else ''} to upload")
                if h[1].button("Open Upload PO", icon=":material/arrow_forward:", type="tertiary",
                               key="home_po_btn2", width="stretch"):
                    st.switch_page(common.PAGES["po"])
                for r in waiting.head(6).itertuples():
                    c = st.columns([4, 1.3], vertical_alignment="center")
                    c[0].markdown(common.name_sub(f"{r.customer} · {r.store}",
                                                  f"{r.indent_id} · {r.lines} item(s) · delivery {r.expected_time}"
                                                  + (f" · {r.city}" if summ['city'].nunique() > 1 else "")),
                                  unsafe_allow_html=True)
                    if c[1].button("Upload PO", type="primary", key=f"home_up_{r.indent_id}", width="stretch"):
                        indent_actions.ask("po", r.indent_id)
                if len(waiting) > 6:
                    st.caption(f"and {len(waiting) - 6} more on Upload PO")

        cities = sorted(set(rows["city"].astype(str)))
        h = st.columns([1.2, 3], vertical_alignment="center")
        h[0].markdown("### All customers")
        city = None
        if len(cities) > 1:
            with h[1]:
                city = st.pills("City", ["All cities"] + cities, default="All cities", key="home_city",
                                label_visibility="collapsed")
        view = rows[rows["city"] == city] if city and city != "All cities" else rows
        groups = list(view.groupby(["customer", "city"], sort=True))
        groups.sort(key=lambda g: (int(g[1]["status"].isin(WAITING_FOR_PO).sum()) == 0, str(g[0][0]).casefold()))
        lines = indents.current_rows(df) if not df.empty else df
        with common.card("home_list"):
            st.markdown(_LIST_CSS, unsafe_allow_html=True)
            for i, ((cust, c_city), part) in enumerate(groups):   # 2 Dec: click a customer to open it
                d = int((part["status"] == STATUS_FROZEN).sum())
                w = int(part["status"].isin(WAITING_FOR_PO).sum())
                state = ":green[PO uploaded]" if w == 0 else f":orange[Waiting for PO · {w}]"
                with st.container(key=f"hl_{'done' if w == 0 else 'open'}_{i}"):
                    with st.expander(f"**{cust}** · {c_city} &nbsp;·&nbsp; {d}/{len(part)} PO &nbsp;·&nbsp; {state}"):
                        for r in part.itertuples():
                            _indent_row(r, lines, user)
                        if st.button(f"Create indent for {cust}", icon=":material/add_circle:", key=f"hl_new_{i}"):
                            _create_for(day, str(c_city), str(cust))

    with right:
        with common.card("home_glance"):
            last = rows.sort_values("last_edited_at").iloc[-1]
            try:
                lt = datetime.fromisoformat(str(last["last_edited_at"])).strftime("%I:%M %p").lstrip("0")
            except ValueError:
                lt = ""
            common.html(f"<div class='gl-sum'>{escape(_fmt_day(day).split(' · ')[0])} at a glance</div>"
                        f"<div class='gl-row' style='margin:.4rem 0 .3rem'>{common.ring(done * 100 / n)}"
                        f"<div><div class='gl-big'>{done} of {n}</div><div class='gl-d'>POs uploaded</div></div></div>"
                        + common.kv("Indents", str(n)) + common.kv("Customers", str(rows["customer"].nunique()))
                        + common.kv("Waiting for PO", str(len(waiting)))
                        + common.kv("Last change", f"{escape(str(last['store']))} · {lt}"))
        with common.card("home_quick"):
            common.html("<div class='gl-sum'>Quick actions</div>")
            if st.button("Create indent", icon=":material/add:", type="primary", width="stretch", key="home_new"):
                st.switch_page(common.PAGES["indent"])
            if st.button(f"Upload PO · {len(waiting)}" if len(waiting) else "Upload PO", icon=":material/upload_file:",
                         width="stretch", key="home_po_btn"):
                st.switch_page(common.PAGES["po"])
            if str(getattr(user, "role", "")).lower() in ("owner", "owner_full"):
                if st.button("Production sheet", icon=":material/factory:", width="stretch", key="home_prod"):
                    st.switch_page(common.PAGES["production"])
                if st.button("Batching sheet", icon=":material/inventory_2:", width="stretch", key="home_batch"):
                    st.switch_page(common.PAGES["batching"])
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
    c[0].markdown(f"**{r.indent_id}** · {r.store} · {r.lines} item{'s' if r.lines != 1 else ''}")
    with c[1].popover("View indent", icon=":material/visibility:", width="stretch"):
        st.markdown(f"**{r.indent_id}** · {r.customer} · {r.store} · delivery {_fmt_day(str(r.delivery_date))}")
        po_upload._items_table(lines, r.indent_id)
    if c[2].button("Open · edit", icon=":material/edit:", key=f"hl_open_{r.indent_id}", width="stretch"):
        st.session_state["mi_open"] = r.indent_id          # All indents opens this indent (edit, PO, history)
        st.switch_page(common.PAGES["my_indents"])
    if waiting:
        if c[3].button("Upload PO", icon=":material/upload_file:", type="primary", key=f"hl_po_{r.indent_id}",
                       width="stretch"):
            indent_actions.ask("po", r.indent_id)
    else:
        with c[3].popover("View PO", icon=":material/description:", width="stretch"):
            po_upload._po_view(r, lines, user)


def _create_for(day: str, city: str, customer: str) -> None:
    """2 Dec: Create indent with the day, city and customer already picked (unsaved work in the form is kept)."""
    from pages_src import state
    if not state.has_unsaved_work():
        state.start_new()
        for f, v in (("delivery_date", day), ("city", city), ("customer", customer)):
            state.set_header_field(f, v)
    st.switch_page(common.PAGES["indent"])
