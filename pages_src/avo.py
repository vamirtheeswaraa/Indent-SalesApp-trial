"""Avo Monitoring page (10 Dec 2026, TRIAL, Creators only for now). All data in its own sheet: core/avo.py.

Parts: Log inputs · All logs · Sunday change · Chambers (Creator). People: Avo Access page (render_access).
Dropdowns only for City → Facility → Chamber (the team taps the wrong pill)."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from core import avo
from core.auth import User
from pages_src import common

CSS = """
<style>
.av-ok{color:#1F4A27;font-weight:600}
.av-wt{color:#7A4A00;font-weight:600}
.av-muted{color:#5B6358;font-size:13px}
.av-tile{border:1px solid #DDE2DA;border-radius:10px;padding:12px 14px;background:#fff}
.av-tile .l{font-size:12px;color:#5B6358}
.av-tile .v{font-size:20px;font-weight:700;margin-top:2px}
.av-tile .d{font-size:12px;color:#5B6358}
[class*="st-key-avin_"] input{border:1.5px solid #D9A400 !important;background:#FFFBEB !important}
</style>
"""


def _err(e: Exception) -> None:
    st.error(str(e))


def _pick(label: str, options: list[str], key: str) -> str | None:
    if not options:
        st.selectbox(label, ["—"], key=key + "_none", disabled=True)
        return None
    return st.selectbox(label, options, key=key)


def _place(user: User, key: str, with_chamber: bool = True):
    ch = avo.chambers()
    cities = avo.user_cities(user, avo.cities(ch))
    cols = st.columns(3 if with_chamber else 2)
    with cols[0]:
        city = _pick("City", cities, f"{key}_city")
    with cols[1]:
        fac = _pick("Facility", avo.facilities(city, ch) if city else [], f"{key}_fac_{city}")
    chamber = None
    if with_chamber:
        with cols[2]:
            chamber = _pick("Chamber", avo.chamber_names(city, fac, ch) if fac else [], f"{key}_ch_{city}_{fac}")
    return ch, city, fac, chamber


def _tile(label: str, value: str, sub: str = "") -> str:
    return (f"<div class='av-tile'><div class='l'>{common.esc(label)}</div><div class='v'>{common.esc(value)}"
            f"</div><div class='d'>{common.esc(sub)}</div></div>")


# ------------------------------------------------------------------ Log inputs

def _log_inputs(user: User, dept: str) -> None:
    ch, city, fac, chamber = _place(user, "avl")
    if not chamber:
        st.info("No chamber set up for this facility yet (Chambers).")
        return
    day_default = avo.monitoring_day()
    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        day = st.selectbox("Date", [day_default, day_default - timedelta(days=1)],
                           format_func=lambda d: d.strftime("%a %d %b"), key="avl_day")
    with c2:
        slot = st.selectbox("Reading time", avo.SLOTS, index=avo.SLOTS.index(avo.nearest_slot()), key="avl_slot")
    done = avo.readings(day, city, dept)
    hit = done[(done["Facility"] == fac) & (done["Chamber"] == chamber) & (done["Time"] == slot)]
    with c3:
        if not hit.empty:
            r = hit.iloc[-1]
            st.markdown(f"<div class='av-wt' style='margin-top:30px'>Already logged at "
                        f"{avo.nice_time(r['Logged At'])} by {common.esc(r['Logged By'])}. Saving again replaces "
                        f"it.</div>", unsafe_allow_html=True)
        else:
            st.markdown("<div class='av-muted' style='margin-top:32px'>The time you press Submit is saved "
                        "with the reading.</div>", unsafe_allow_html=True)

    nonce = st.session_state.get("avl_nonce", 0)
    values, files = {}, {}
    with st.container(border=True):
        st.markdown(f"**New reading · {chamber}** · {slot}")
        for key, label, _, _ in avo.FIELDS:
            a, b, c = st.columns([1.4, 0.8, 2.2], vertical_alignment="center")
            with a:
                st.markdown(f"**{label}**<br><span class='av-muted'>{avo.HINTS[key]}</span>",
                            unsafe_allow_html=True)
            with b:
                with st.container(key=f"avin_{key}"):
                    values[key] = st.text_input(f"{label} °C", key=f"avl_v_{key}_{nonce}",
                                                placeholder="°C", label_visibility="collapsed")
            with c:
                up = st.file_uploader(f"Photo · {label}", type=["jpg", "jpeg", "png", "webp"],
                                      key=f"avl_p_{key}_{nonce}", label_visibility="collapsed")
                if up is not None:
                    files[key] = up.getvalue()
        missing = [lb for k, lb, _, _ in avo.FIELDS if k not in files]
        if missing:
            st.caption(f"Photos still to add: {', '.join(missing)}. Submit waits for every photo.")
        if st.button("Submit reading", type="primary", key=f"avl_go_{nonce}", disabled=bool(missing)):
            try:
                with st.spinner("Saving the reading and photos…"):
                    avo.save_reading(day=day, slot=slot, city=city, facility=fac, chamber=chamber, values=values,
                                     files=files, by=user.email, department=dept)
            except avo.AvoError as e:
                _err(e)
            else:
                st.session_state["avl_nonce"] = nonce + 1
                common.flash("success", f"Reading saved · {chamber} · {slot}.")
                st.rerun()

    today = done[(done["Facility"] == fac) & (done["Chamber"] == chamber)]
    if not today.empty:
        st.markdown(f"**{day:%d %b} in {chamber}**")
        st.dataframe(avo.grid(today, fac, chamber), hide_index=True, width="stretch")
    inp = avo.day_input(day, city)
    if inp:
        st.info(f"Xavier's input for {day:%d %b}: {inp['Input']}  \nGiven {avo.nice_time(inp['Given At'])}")


# ------------------------------------------------------------------ All logs

def _photos_view(day: date, city: str, df) -> None:
    if df.empty:
        st.info("No readings with photos for this date yet.")
        return
    df = df.sort_values(["Facility", "Chamber", "Logged At"])
    opts = list(range(len(df)))
    lab = lambda i: (f"{df.iloc[i]['Chamber']} · {df.iloc[i]['Time']} · {df.iloc[i]['Logged By']}"  # noqa: E731
                     f" ({df.iloc[i]['Department']})")
    i = st.selectbox("Reading", opts, format_func=lab, key=f"avp_r_{day}_{city}")
    r = df.iloc[i]
    ids = [r[pcol] for _, _, _, pcol in avo.FIELDS]
    try:
        with st.spinner("Loading photos…"):
            got = avo.photos(ids)
    except avo.AvoError as e:
        _err(e)
        return
    cols = st.columns(3)
    for n, (key, label, vcol, pcol) in enumerate(avo.FIELDS):
        with cols[n % 3]:
            with st.container(border=True):
                p = got.get(r[pcol])
                if p and p.get("Data"):
                    st.image(avo.image_bytes(p["Data"]), width="stretch")
                else:
                    st.caption("Photo not found")
                st.markdown(f"**{label}** · **{r[vcol]}°C**")
                if p:
                    taken = avo.nice_time(p.get("Taken At")) or "not in photo"
                    st.caption(f"Taken {taken} · uploaded {avo.nice_time(p.get('Uploaded At'))} · "
                               f"{p.get('Size KB')} KB")
                    if avo.is_old(p.get("Taken At"), p.get("Uploaded At")):
                        st.markdown("<span class='av-wt'>Photo taken more than 30 min before upload</span>",
                                    unsafe_allow_html=True)


def _all_logs(user: User, role: str, dept: str) -> None:
    ch = avo.chambers()
    cities = avo.user_cities(user, avo.cities(ch))
    c1, c2, c3 = st.columns(3)
    with c1:
        day = st.date_input("Date", avo.monitoring_day(), key="ava_day", format="DD/MM/YYYY")
    with c2:
        city = _pick("City", cities, "ava_city")
    with c3:
        dsel = st.selectbox("Department", ["All"] + avo.DEPARTMENTS, key="ava_dept")
    if not city:
        return
    df = avo.readings(day, city, dsel)
    inp, resp = avo.day_input(day, city), avo.day_response(day, city)
    done, total = avo.filled(df, city, ch)
    t1, t2, t3 = st.columns(3)
    t1.markdown(_tile("1 · Readings filled", f"{done} of {total}",
                      f"{len(avo.SLOTS)} times a day per chamber"), unsafe_allow_html=True)
    t2.markdown(_tile("2 · Xavier's input", f"Given {avo.nice_time(inp['Given At'])}" if inp else "Not yet",
                      inp["Given By"] if inp else ""), unsafe_allow_html=True)
    t3.markdown(_tile("3 · Ops response", resp["Response"] if resp else "Not yet",
                      f"{avo.nice_time(resp['Responded At'])} by {resp['Responded By']} ({resp['Department']})"
                      if resp else ""), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown(f"**Input and response · {city} · {day:%d %b}**")
        a, b = st.columns(2)
        with a:
            if role in ("Creator", "Reviewer"):
                txt = st.text_area("Xavier's input (one a day)", value=inp["Input"] if inp else "",
                                   key=f"ava_in_{day}_{city}", height=110)
                if st.button("Save input", key=f"ava_ins_{day}_{city}", type="primary"):
                    try:
                        avo.save_input(day, city, txt, user.email)
                    except avo.AvoError as e:
                        _err(e)
                    else:
                        common.flash("success", "Input saved; its time is recorded.")
                        st.rerun()
            else:
                st.markdown(f"**Xavier's input**<br>{common.esc(inp['Input']) if inp else 'Not given yet.'}",
                            unsafe_allow_html=True)
            if inp:
                st.caption(f"Saved {avo.nice_time(inp['Given At'])} by {inp['Given By']}")
        with b:
            if inp:
                r_ = st.selectbox("Ops response", avo.RESPONSES,
                                  index=avo.RESPONSES.index(resp["Response"]) if resp else 0,
                                  key=f"ava_rs_{day}_{city}")
                note = st.text_input("Note", value=resp["Note"] if resp else "", key=f"ava_rn_{day}_{city}")
                if st.button("Save response", key=f"ava_rss_{day}_{city}"):
                    try:
                        avo.save_response(day, city, r_, note, user.email, dept)
                    except avo.AvoError as e:
                        _err(e)
                    else:
                        common.flash("success", "Response saved; its time is recorded.")
                        st.rerun()
                if resp:
                    st.caption(f"Saved {avo.nice_time(resp['Responded At'])} by {resp['Responded By']}")
            else:
                st.caption("The ops response opens once the input is given.")

    view = st.segmented_control("View", ["Readings", "Photos"], default="Readings", key="ava_view") or "Readings"
    if view == "Photos":
        _photos_view(day, city, df)
        return
    for fac in avo.facilities(city, ch):
        st.markdown(f"### {fac}")
        for chamber in avo.chamber_names(city, fac, ch):
            sub = df[(df["Facility"] == fac) & (df["Chamber"] == chamber)]
            who = ", ".join(sorted({f"{r['Logged By']} ({r['Department']})" for _, r in sub.iterrows()}))
            st.markdown(f"**{chamber}** · {len(sub)} of {len(avo.SLOTS)} readings"
                        + (f" · <span class='av-muted'>{common.esc(who)}</span>" if who else ""),
                        unsafe_allow_html=True)
            st.dataframe(avo.grid(df, fac, chamber), hide_index=True, width="stretch")


# ------------------------------------------------------------------ Sunday change

def _sunday(user: User, dept: str) -> None:
    ch, city, fac, _ = _place(user, "avs", with_chamber=False)
    if not fac:
        return
    sun = avo.last_sunday()
    day = st.selectbox("Sunday", [sun, sun - timedelta(days=7)], format_func=lambda d: d.strftime("%a %d %b"),
                       key="avs_day")
    if avo.now().date().weekday() != 6:
        st.caption("Today is not a Sunday: this records the last Sunday's change.")
    status = avo.sunday_status(day, city, fac)
    names = avo.chamber_names(city, fac, ch)
    st.markdown(f"**{sum(1 for c in names if avo._k(c) in status)} of {len(names)} chambers done** · take the 4 "
                "old fruits out, place 4 new in the same corner, add one photo of the 4 new fruits.")
    nonce = st.session_state.get("avs_nonce", 0)
    for chamber in names:
        s = status.get(avo._k(chamber))
        with st.container(border=True):
            a, b, c = st.columns([1.3, 2, 1.2], vertical_alignment="center")
            a.markdown(f"**{chamber}**")
            if s:
                b.markdown(f"<span class='av-ok'>Done {avo.nice_time(s['Done At'])} · {common.esc(s['Done By'])}"
                           "</span>", unsafe_allow_html=True)
            with b:
                ok = st.checkbox("Took the 4 old out, placed 4 new", key=f"avs_ok_{chamber}_{day}_{nonce}")
                up = st.file_uploader("Photo of the 4 new fruits", type=["jpg", "jpeg", "png", "webp"],
                                      key=f"avs_p_{chamber}_{day}_{nonce}")
            with c:
                if st.button("Save" if not s else "Save again", key=f"avs_go_{chamber}_{day}_{nonce}",
                             disabled=not (ok and up)):
                    try:
                        avo.save_sunday(day=day, city=city, facility=fac, chamber=chamber,
                                        photo=up.getvalue(), by=user.email, department=dept)
                    except avo.AvoError as e:
                        _err(e)
                    else:
                        st.session_state["avs_nonce"] = nonce + 1
                        common.flash("success", f"Sunday change saved · {chamber}.")
                        st.rerun()


# ------------------------------------------------------------------ Setup (Creator)

def _setup(user: User) -> None:
    st.markdown("**Chambers** · one agreed name per chamber (names from the ops team). Untick Active to hide one.")
    ch = avo.chambers(active_only=False)
    ed = st.data_editor(ch[avo.HEADERS["Avo_Chambers"]], key="avx_ch", hide_index=True, width="stretch",
                        num_rows="dynamic",
                        column_config={"Active": st.column_config.SelectboxColumn(options=["Y", "N"])})
    if st.button("Save chambers", key="avx_ch_go", type="primary"):
        try:
            n = avo.save_chambers(ed.to_dict("records"))
        except avo.AvoError as e:
            _err(e)
        else:
            common.flash("success", f"{n} chamber(s) saved.")
            st.rerun()

    st.caption(f"Data sheet: Avo Monitoring Master ({avo.sheet_id()[:10]}…). The app writes only its Avo_ tabs.")


# ------------------------------------------------------------------ page

def _setup_box(problem: str) -> None:
    email = avo.service_email()
    with st.container(border=True):
        st.markdown("**Preview mode: the Avo Monitoring sheet is not shared with the app yet.** "
                    "Every part below shows, but nothing can be saved until this is done.")
        st.markdown("1. Open the sheet **Avo Monitoring Master** → **Share**.\n"
                    "2. Add this e-mail as **Editor** (untick \"Notify people\"):")
        if email:
            st.code(email, language=None)
        else:
            st.caption("The service account e-mail is the `client_email` in the app's secrets.")
        st.markdown("3. Press **Check again**.")
        st.caption(f"Reason: {problem}")
        if st.button("Check again", key="av_recheck", icon=":material/refresh:"):
            avo.connection_problem(fresh=True)
            st.rerun()


def render(user: User) -> None:
    common.show_flash()
    common.page_head("Avo Monitoring", "Avocado chamber readings · Xavier's daily input · ops response")
    if not avo.can_open(user):
        st.error("You do not have Avo Monitoring access.")
        return
    common.html(CSS)
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    role, dept = avo.role_of(user), avo.department_of(user)
    names = ["Log inputs", "All logs", "Sunday change"] + (["Chambers"] if role == "Creator" else [])
    st.caption(f"Signed in as {user.email} · {role} · department {dept}")
    # only the chosen part runs (st.tabs would run all four and read every Avo tab on each click)
    part = st.segmented_control("Avo menu", names, default=names[0], key="av_part",
                                label_visibility="collapsed") or names[0]
    try:
        if part == "Log inputs":
            _log_inputs(user, dept)
        elif part == "All logs":
            _all_logs(user, role, dept)
        elif part == "Sunday change":
            _sunday(user, dept)
        elif part == "Chambers" and role == "Creator":
            _setup(user)
    except avo.AvoError as e:
        _err(e)


# ------------------------------------------------------------------ Avo Access page (Creators)

def render_access(user: User) -> None:
    """10 Dec evening (user): its own Access page. People added here sign in to Avo Monitoring only
    (own e-mail + PIN), grouped by department PTP / PHD."""
    common.show_flash()
    common.page_head("Avo Access", "Who can use Avo Monitoring · separate from the app's Access page")
    if not avo.is_creator(user):
        st.error("Only Creators manage Avo access.")
        return
    common.html(CSS)
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    try:
        df = avo.people()
        cities = avo.cities()
    except avo.AvoError as e:
        _err(e)
        return
    active = df[df["Status"].map(avo._k) != "revoked"]
    t = st.columns(3)
    t[0].markdown(_tile("People", str(len(active)), "active"), unsafe_allow_html=True)
    for i, d in enumerate(avo.DEPARTMENTS, start=1):
        t[i].markdown(_tile(d, str(int((active["Department"] == d).sum())), "people"), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("**Add or edit a person** · same e-mail = edit. They sign in on the sign-in page with "
                    "**Sign in to: Avo Monitoring** and see only Avo Monitoring.")
        known = sorted(df["Email"].astype(str).tolist())
        email = st.selectbox("E-mail", known, index=None, accept_new_options=True, key="avx_email",
                             placeholder="Choose or type a new e-mail")
        old = df[df["Email"].map(avo._k) == avo._k(email)].iloc[-1].to_dict() if email and \
            (df["Email"].map(avo._k) == avo._k(email)).any() else {}
        k = avo._k(email) or "new"
        a, b, c = st.columns(3)
        name = a.text_input("Name", value=old.get("Name", ""), key=f"avx_n_{k}")
        dept = b.selectbox("Department", avo.DEPARTMENTS,
                           index=avo.DEPARTMENTS.index(avo.norm_dept(old.get("Department"))), key=f"avx_d_{k}")
        role = c.selectbox("Role", avo.ROLES, index=1 if avo._k(old.get("Avo Role")) == "reviewer" else 0,
                           key=f"avx_r_{k}", help="Ops: log readings, Sunday change, reply. Reviewer: daily input.")
        d, e2, f = st.columns(3)
        mine = [x.strip() for x in str(old.get("Cities", "") or "").split(",") if x.strip() in cities]
        pick = d.multiselect("Cities (empty = all)", cities, default=mine, key=f"avx_c_{k}")
        status = e2.selectbox("Status", ["active", "revoked"],
                              index=1 if avo._k(old.get("Status")) == "revoked" else 0, key=f"avx_s_{k}")
        pin = f.text_input("PIN (4–6 digits)" + (" · leave empty to keep" if old else ""), type="password",
                           max_chars=6, key=f"avx_p_{k}")
        if st.button("Save person", type="primary", key=f"avx_go_{k}", disabled=not email):
            try:
                what = avo.save_person(email=email, name=name, role=role, department=dept, cities=pick,
                                       status=status, pin=pin or None, by=user.email)
            except avo.AvoError as e:
                _err(e)
            else:
                common.flash("success", f"{email} {what} ({dept}). Send them the app link, their e-mail and PIN "
                             "privately.")
                st.rerun()

    show = st.segmented_control("Department", ["All"] + avo.DEPARTMENTS, default="All", key="avx_show") or "All"
    view = df if show == "All" else df[df["Department"] == show]
    cols = ["Name", "Email", "Department", "Avo Role", "Cities", "Status", "PIN", "Updated At"]
    if view.empty:
        st.info("Nobody here yet.")
    else:
        for dpt in ([show] if show != "All" else avo.DEPARTMENTS):
            part = view[view["Department"] == dpt]
            if part.empty:
                continue
            st.markdown(f"**{dpt}** · {len(part)}")
            st.dataframe(part[cols].replace({"Cities": {"": "All"}}), hide_index=True, width="stretch")


def sidebar(user: User) -> None:
    """Side menu for an Avo-only sign-in: name, department, Refresh, Sign out."""
    with st.sidebar:
        common.html("<div class='gl-brand'><i>🥑</i>Avo Monitoring</div>")
        common.html(f"<div class='gl-me'><span class='gl-av'>{common.esc((user.label or user.email)[:1].upper())}"
                    f"</span><div style='min-width:0;overflow:hidden;text-overflow:ellipsis'><b>"
                    f"{common.esc(user.label)}</b><span class='r'>{common.esc(avo.role_of(user))} · "
                    f"{common.esc(avo.department_of(user))} · "
                    f"{common.esc(', '.join(user.cities) if user.cities else 'All cities')}</span></div></div>")
        c = st.columns(2)
        if c[0].button("Refresh", icon=":material/refresh:", width="stretch", key="avsb_ref"):
            avo._CACHE.clear()
        if c[1].button("Sign out", width="stretch", key="avsb_out"):
            common.sign_out()
            st.rerun()
        st.caption("Forgot your PIN? Ask a Creator to reset it on Avo Access.")
