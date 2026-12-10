"""Avo Monitoring page (10 Dec 2026, TRIAL). All data in its own sheet: core/avo.py.

Parts (one short menu): Log · Logs · Sunday (+ Chambers for Creators). People: Avo Access page (render_access).
Phone first: every part fits about one screen; dropdowns only for place / chamber / time (no pills to mis-tap).
Photos: each reading's camera button opens a small window: Take photo (camera) or Choose from gallery."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from core import avo
from core.auth import User
from pages_src import common

CSS = """
<style>
.av-h{font-size:22px;font-weight:600;margin:0}
.av-sub{color:#5B6358;font-size:13px;margin:-2px 0 4px}
.av-ok{color:#1F4A27;font-weight:600}
.av-wt{color:#7A4A00;font-weight:600}
.av-muted{color:#5B6358;font-size:12.5px}
.av-tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.av-tile{background:#F3F5F1;border-radius:8px;padding:6px 9px}
.av-tile .l{font-size:11.5px;color:#5B6358}.av-tile .v{font-size:17px;font-weight:600}
.av-win{border-radius:10px;padding:7px 10px;font-size:13.5px}
.av-g{background:#E7F3E9;color:#1F4A27}.av-a{background:#FFF4E5;color:#7A4A00}
.av-r{background:#FDECEC;color:#A32D2D}.av-n{background:#F1F2EF;color:#5B6358}
table.av-t{width:100%;border-collapse:separate;border-spacing:3px;font-size:12.5px;table-layout:fixed}
table.av-t th{font-weight:500;color:#5B6358;font-size:11.5px}
table.av-t td{text-align:center;padding:5px 2px;border-radius:6px}
table.av-t td.l,table.av-t th.l{text-align:left;width:31%}
.av-ph{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}
.av-ph figure{margin:0;border:1px solid #DDE2DA;border-radius:10px;padding:5px}
.av-ph img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:7px}
.av-ph figcaption{font-size:12.5px;margin-top:3px}
[class*="st-key-avrow"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:.5rem !important;
  align-items:center}
[class*="st-key-avrow"] [data-testid="stColumn"]{min-width:0 !important;width:auto !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(1){flex:2.2 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(2){flex:1.1 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(3){flex:1 1 0 !important}
[class*="st-key-avtwo"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:.5rem !important}
[class*="st-key-avtwo"] [data-testid="stColumn"]{min-width:0 !important;width:auto !important;flex:1 1 0 !important}
[class*="st-key-avrow"] input{border:1.5px solid #D9A400 !important;background:#FFFBEB !important;
  text-align:center;font-weight:600}
[class*="st-key-avrow"] button{min-height:44px;width:100%}
[class*="st-key-avrow"] p{margin:0}
[class*="st-key-avfruit"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:.4rem !important}
[class*="st-key-avfruit"] [data-testid="stColumn"]{min-width:0 !important;width:auto !important;flex:1 1 0 !important}
[class*="st-key-avfruit"] button{min-height:56px;width:100%;padding:2px}
[class*="st-key-avpage"] [data-testid="stVerticalBlock"]{gap:.55rem}
</style>
"""

PHOTOS = "av_photos"     # session: photo key → bytes (until saved)


def _err(e: Exception) -> None:
    st.error(str(e))


def _pick(label: str, options: list[str], key: str, index: int = 0) -> str | None:
    if not options:
        st.selectbox(label, ["—"], key=key + "_none", disabled=True)
        return None
    return st.selectbox(label, options, index=min(index, len(options) - 1), key=key)


def _tile(label: str, value: str, sub: str = "") -> str:
    return (f"<div class='av-tile'><div class='l'>{common.esc(label)}</div><div class='v'>{common.esc(value)}"
            f"</div>" + (f"<div class='av-muted'>{common.esc(sub)}</div>" if sub else "") + "</div>")


def _places(user: User, ch) -> list[tuple[str, str]]:
    out = []
    for c in avo.user_cities(user, avo.cities(ch)):
        for f in avo.user_facilities(user, c, avo.facilities(c, ch)):
            out.append((c, f))
    return out


def _place(user: User, ch, key: str) -> tuple[str | None, str | None]:
    """The person's warehouse: fixed when they have one, else City + Facility dropdowns."""
    places = _places(user, ch)
    if not places:
        st.info("No warehouse is set up for you yet. Ask a Creator (Chambers / Avo Access).")
        return None, None
    if len(places) == 1:
        return places[0]
    cities = list(dict.fromkeys(c for c, _ in places))
    with st.container(key=f"avtwo_{key}"):
        a, b = st.columns(2)
        with a:
            city = _pick("City", cities, f"{key}_city")
        with b:
            fac = _pick("Facility", [f for c, f in places if c == city], f"{key}_fac_{city}")
    return city, fac


def _photo_store() -> dict:
    return st.session_state.setdefault(PHOTOS, {})


@st.dialog("Photo")
def _photo_dialog(pkey: str, label: str, hint: str) -> None:
    st.markdown(f"**{label}**")
    if hint:
        st.caption(hint)
    how = st.segmented_control("How", ["Take photo", "Choose from gallery"], default="Take photo",
                               key=f"avdlg_how_{pkey}", label_visibility="collapsed") or "Take photo"
    if how == "Take photo":
        pic = st.camera_input("Take photo", key=f"avdlg_cam_{pkey}", label_visibility="collapsed")
    else:
        pic = st.file_uploader("Choose from gallery", type=["jpg", "jpeg", "png", "webp"],
                               key=f"avdlg_up_{pkey}", label_visibility="collapsed")
    old = _photo_store().get(pkey)
    if old and pic is None:
        st.image(old, caption="Current photo", width=220)
    a, b = st.columns(2)
    if a.button("Use photo", type="primary", disabled=pic is None, key=f"avdlg_ok_{pkey}", width="stretch"):
        _photo_store()[pkey] = pic.getvalue()
        st.rerun()
    if b.button("Cancel", key=f"avdlg_no_{pkey}", width="stretch"):
        st.rerun()


def _photo_button(pkey: str, label: str, hint: str, btn_label: str = "") -> bool:
    """Camera button (no photo yet) or green tick (photo taken; tap = see / retake). True when a photo is held."""
    has = pkey in _photo_store()
    if st.button(btn_label, key=f"avbtn_{pkey}", help=f"Photo · {label}",
                 icon=":material/check_circle:" if has else ":material/photo_camera:",
                 type="secondary"):
        _photo_dialog(pkey, label, hint)
    return has


# ------------------------------------------------------------------ Log

def _slot_strip(day: date, city: str, fac: str, slot: str, ch, dept: str) -> None:
    df = avo.readings(day, city, dept)
    rows = []
    for c in avo.chamber_names(city, fac, ch):
        hit = df[(df["Facility"] == fac) & (df["Chamber"] == c) & (df["Time"] == slot)]
        if not hit.empty:
            t = hit.iloc[-1]["Logged At"]
            cls = "av-g" if avo.on_time(day, slot, t) else "av-a"
            cell = f"<span class='av-win {cls}'>Done {avo.nice_time(t)}</span>"
        else:
            stt = avo.slot_state(day, slot)
            cell = {"missed": "<span class='av-win av-r'>Missed</span>",
                    "open": "<span class='av-win av-a'>Open</span>"}.get(stt, "<span class='av-win av-n'>—</span>")
        rows.append(f"<div style='display:flex;justify-content:space-between;align-items:center;padding:4px 0'>"
                    f"<span>{common.esc(c)}</span>{cell}</div>")
    common.html(f"<div style='border:1px solid #DDE2DA;border-radius:10px;padding:6px 10px'>"
                f"<div class='av-muted'>{slot} · {common.esc(fac)}</div>{''.join(rows)}</div>")


def _log(user: User, dept: str) -> None:
    ch = avo.chambers()
    city, fac = _place(user, ch, "avl")
    if not fac:
        return
    names = avo.chamber_names(city, fac, ch)
    if not names:
        st.info("No chamber in this facility yet (Chambers).")
        return
    day = st.session_state.get("avl_day") or avo.monitoring_day()
    with st.container(key="avtwo_avl_cs"):
        a, b = st.columns(2)
        with a:
            chamber = _pick("Chamber", names, f"avl_ch_{city}_{fac}")
        with b:
            slot = st.selectbox("Time", avo.SLOTS, index=avo.SLOTS.index(avo.nearest_slot()), key="avl_slot")
    nonce = st.session_state.get("avl_nonce", 0)
    values = {}
    for key, label, _, _ in avo.FIELDS:
        with st.container(key=f"avrow_{key}"):
            a, b, c = st.columns(3, vertical_alignment="center")
            a.markdown(label.replace(" temperature", " temp").replace("Pulp temp ", "Pulp "))
            with b:
                values[key] = st.text_input(f"{label} °C", key=f"avl_v_{key}_{nonce}", placeholder="°C",
                                            label_visibility="collapsed")
            with c:
                _photo_button(f"r{nonce}:{chamber}:{key}", label, avo.HINTS[key])
    files = {key: _photo_store()[f"r{nonce}:{chamber}:{key}"] for key, *_ in avo.FIELDS
             if f"r{nonce}:{chamber}:{key}" in _photo_store()}
    left = len(avo.FIELDS) - len(files)
    st.caption(f"{day:%a %d %b} · probe the fruit, don't cut it · the time you submit is saved with the reading")
    if st.button("Submit reading" if not left else f"Submit · {left} photo{'s' if left > 1 else ''} left",
                 type="primary", width="stretch", disabled=bool(left), key=f"avl_go_{nonce}"):
        try:
            with st.spinner("Saving…"):
                avo.save_reading(day=day, slot=slot, city=city, facility=fac, chamber=chamber, values=values,
                                 files=files, by=user.email, department=dept)
        except avo.AvoError as e:
            _err(e)
        else:
            st.session_state["avl_nonce"] = nonce + 1
            for k in [k for k in _photo_store() if k.startswith(f"r{nonce}:")]:
                _photo_store().pop(k, None)
            common.flash("success", f"Saved · {chamber} · {slot} slot · logged {avo.now():%-I:%M %p}")
            st.rerun()
    _slot_strip(day, city, fac, slot, ch, dept)
    inp = avo.day_input(day, city)
    if inp:
        common.html(f"<div class='av-win' style='background:#E6F1FB;color:#0C447C'><b>Xavier · "
                    f"{avo.nice_time(inp['Given At'])}</b><br>{common.esc(inp['Input'])}</div>")
    with st.popover("Another date", icon=":material/calendar_month:"):
        st.selectbox("Date", [avo.monitoring_day(), avo.monitoring_day() - timedelta(days=1)],
                     format_func=lambda d: d.strftime("%a %d %b"), key="avl_day")


# ------------------------------------------------------------------ Logs

def _cell(day: date, slot: str, hit) -> str:
    if hit is not None:
        t = hit["Logged At"]
        return f"<td class='{'av-g' if avo.on_time(day, slot, t) else 'av-a'}'>{avo.nice_time(t)}</td>"
    stt = avo.slot_state(day, slot)
    return {"missed": "<td class='av-r'>Missed</td>", "open": "<td class='av-a'>Open</td>"}.get(
        stt, "<td class='av-n'>—</td>")


def _status_grid(day: date, fac: str, chambers: list[str], df) -> str:
    head = "<tr><th class='l'></th>" + "".join(f"<th>{s.replace(' AM', 'a').replace(' PM', 'p')}</th>"
                                                for s in avo.SLOTS) + "</tr>"
    body = ""
    for c in chambers:
        sub = df[(df["Facility"] == fac) & (df["Chamber"] == c)]
        cells = "".join(_cell(day, s, sub[sub["Time"] == s].iloc[-1] if (sub["Time"] == s).any() else None)
                        for s in avo.SLOTS)
        body += f"<tr><td class='l'>{common.esc(c)}</td>{cells}</tr>"
    return (f"<div style='border:1px solid #DDE2DA;border-radius:10px;padding:6px 8px'><b>{common.esc(fac)}</b>"
            f"<table class='av-t'>{head}{body}</table></div>")


def _detail_table(day: date, sub) -> str:
    head = "<tr><th class='l'>Reading</th>" + "".join(
        f"<th>{s.replace(' AM', 'a').replace(' PM', 'p')}</th>" for s in avo.SLOTS) + "</tr>"
    by_slot = {s: (sub[sub["Time"] == s].iloc[-1] if (sub["Time"] == s).any() else None) for s in avo.SLOTS}
    body = ""
    for _, label, vcol, _ in avo.FIELDS:
        body += f"<tr><td class='l'>{common.esc(label)}</td>" + "".join(
            f"<td>{common.esc(r[vcol])}</td>" if r is not None else "<td class='av-n'>—</td>"
            for r in by_slot.values()) + "</tr>"
    body += "<tr><td class='l av-muted'>Captured at</td>" + "".join(
        f"<td class='{'av-g' if avo.on_time(day, s, r['Logged At']) else 'av-a'}'>{avo.nice_time(r['Logged At'])}</td>"
        if r is not None else "<td class='av-n'>—</td>" for s, r in by_slot.items()) + "</tr>"
    body += "<tr><td class='l av-muted'>By</td>" + "".join(
        f"<td class='av-muted'>{common.esc(str(r['Logged By']).split('@')[0])}</td>" if r is not None else "<td></td>"
        for r in by_slot.values()) + "</tr>"
    return f"<table class='av-t'>{head}{body}</table>"


@st.dialog("Photos", width="large")
def _viewer(items: list[dict]) -> None:
    i = st.session_state.get("av_view_i", 0) % len(items)
    it = items[i]
    st.markdown(f"**{it['label']}** · {i + 1} of {len(items)} · typed **{it['value']}°C**")
    if it.get("data"):
        st.image(avo.image_bytes(it["data"]), width="stretch")
    st.caption(f"Photo taken {avo.nice_time(it.get('taken')) or 'not in photo'} · uploaded "
               f"{avo.nice_time(it.get('uploaded'))}" + (" · older than 30 min" if it.get("old") else ""))
    a, b = st.columns(2)
    if a.button("Previous", icon=":material/chevron_left:", width="stretch", key="avv_prev"):
        st.session_state["av_view_i"] = i - 1
        st.rerun(scope="fragment")
    if b.button("Next", icon=":material/chevron_right:", width="stretch", key="avv_next"):
        st.session_state["av_view_i"] = i + 1
        st.rerun(scope="fragment")


def _photos(day: date, sub) -> None:
    logged = [s for s in avo.SLOTS if (sub["Time"] == s).any()]
    if not logged:
        return
    slot = st.selectbox("Photos of", logged, key=f"avp_slot_{day}", format_func=lambda s: f"{s} reading")
    r = sub[sub["Time"] == slot].iloc[-1]
    try:
        got = avo.photos([r[p] for *_, p in avo.FIELDS])
    except avo.AvoError as e:
        _err(e)
        return
    items, figs = [], []
    for _, label, vcol, pcol in avo.FIELDS:
        p = got.get(r[pcol]) or {}
        old = avo.is_old(p.get("Taken At"), p.get("Uploaded At"))
        items.append({"label": label, "value": r[vcol], "data": p.get("Data", ""), "taken": p.get("Taken At"),
                      "uploaded": p.get("Uploaded At"), "old": old})
        img = f"<img src='data:image/jpeg;base64,{p['Data']}'>" if p.get("Data") else "<div class='av-n'>No photo</div>"
        figs.append(f"<figure>{img}<figcaption>{common.esc(label)} · <b>{common.esc(r[vcol])}°C</b>"
                    + ("<br><span class='av-wt'>photo older than 30 min</span>" if old else "") + "</figcaption></figure>")
    common.html(f"<div class='av-muted'>Logged {avo.nice_time(r['Logged At'])} by {common.esc(r['Logged By'])} "
                f"({common.esc(r['Department'])})</div><div class='av-ph'>{''.join(figs)}</div>")
    if st.button("Open photos big", icon=":material/fullscreen:", key=f"avp_big_{day}_{slot}"):
        st.session_state["av_view_i"] = 0
        _viewer(items)


def _input_box(user: User, role: str, dept: str, day: date, city: str, inp, resp) -> None:
    with st.container(border=True):
        if role in ("Creator", "Owner"):
            txt = st.text_area("Xavier's input (one a day)", value=inp["Input"] if inp else "",
                               key=f"ava_in_{day}_{city}", height=80)
            if st.button("Save input", key=f"ava_ins_{day}_{city}", type="primary"):
                try:
                    avo.save_input(day, city, txt, user.email)
                except avo.AvoError as e:
                    _err(e)
                else:
                    common.flash("success", "Input saved; its time is recorded.")
                    st.rerun()
        else:
            st.markdown(f"**Xavier's input** · {common.esc(inp['Input']) if inp else 'not given yet'}")
        if inp:
            st.caption(f"Given {avo.nice_time(inp['Given At'])} by {inp['Given By']}")
            with st.container(key=f"avtwo_resp_{day}"):
                a, b = st.columns(2)
                with a:
                    r_ = st.selectbox("Ops response", avo.RESPONSES,
                                      index=avo.RESPONSES.index(resp["Response"]) if resp else 0,
                                      key=f"ava_rs_{day}_{city}")
                with b:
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
                st.caption(f"Ops {resp['Response']} · {avo.nice_time(resp['Responded At'])} by {resp['Responded By']}"
                           + (f" · \"{resp['Note']}\"" if resp.get("Note") else ""))


def _logs(user: User, role: str, dept: str) -> None:
    ch = avo.chambers()
    places = _places(user, ch)
    cities = list(dict.fromkeys(c for c, _ in places))
    with st.container(key="avtwo_logs"):
        a, b, c = st.columns(3)
        with a:
            day = st.date_input("Date", avo.monitoring_day(), key="ava_day", format="DD/MM/YYYY")
        with b:
            city = _pick("City", cities, "ava_city")
        with c:
            dsel = st.selectbox("Dept", ["All"] + avo.DEPARTMENTS, key="ava_dept")
    if not city:
        return
    df = avo.readings(day, city, dsel)
    facs = [f for c_, f in places if c_ == city]
    due = sum(1 for f in facs for _c in avo.chamber_names(city, f, ch) for s in avo.SLOTS
              if avo.slot_state(day, s) != "later")
    done = len(df[df["Facility"].isin(facs)].drop_duplicates(["Time", "Facility", "Chamber"])) if not df.empty else 0
    inp, resp = avo.day_input(day, city), avo.day_response(day, city)
    common.html("<div class='av-tiles'>" + _tile("Filled", f"{done}/{due}", "of those due")
                + _tile("Input", avo.nice_time(inp["Given At"]) if inp else "Not yet")
                + _tile("Reply", resp["Response"] if resp else "Not yet") + "</div>")
    _input_box(user, role, dept, day, city, inp, resp)
    for fac in facs:
        common.html(_status_grid(day, fac, avo.chamber_names(city, fac, ch), df))
    opts = [(f, c_) for f in facs for c_ in avo.chamber_names(city, f, ch)]
    if not opts:
        return
    pick = st.selectbox("Open a chamber", opts, format_func=lambda x: f"{x[0]} · {x[1]}", key=f"ava_open_{city}")
    sub = df[(df["Facility"] == pick[0]) & (df["Chamber"] == pick[1])]
    common.html(_detail_table(day, sub))
    st.caption("Captured at: green = within 15 min before to 30 min after the slot, amber = outside it (shown only).")
    _photos(day, sub)


# ------------------------------------------------------------------ Sunday

def _sunday(user: User, dept: str) -> None:
    ch = avo.chambers()
    city, fac = _place(user, ch, "avs")
    if not fac:
        return
    sun = avo.last_sunday()
    day = st.selectbox("Sunday", [sun, sun - timedelta(days=7)], format_func=lambda d: d.strftime("%a %d %b"),
                       key="avs_day")
    st.caption("Take the 4 old fruits out, put 4 new in the same corner, photograph each new fruit. "
               "The 4 photos are joined into one picture when you save.")
    status = avo.sunday_status(day, city, fac)
    for chamber in avo.chamber_names(city, fac, ch):
        s = status.get(avo._k(chamber))
        pk = [f"s{day}:{fac}:{chamber}:{i}" for i in range(1, 5)]
        have = [k for k in pk if k in _photo_store()]
        with st.container(border=True):
            top = f"**{chamber}** · {len(have)} of 4"
            if s:
                top += (f" · <span class='av-ok'>Done {avo.nice_time(s['Done At'])} · "
                        f"{common.esc(str(s['Done By']).split('@')[0])}</span>")
            st.markdown(top, unsafe_allow_html=True)
            with st.container(key=f"avfruit_{avo._k(chamber).replace(' ', '_')}"):
                cols = st.columns(4)
                for i, (col, k) in enumerate(zip(cols, pk), start=1):
                    with col:
                        _photo_button(k, f"Fruit {i}", "The new fruit, outside, in its corner", f"Fruit {i}")
            if len(have) == 4:
                merged = avo.merge_four([_photo_store()[k] for k in pk])
                a, b = st.columns([1, 2], vertical_alignment="center")
                a.image(merged, width=150)
                with b:
                    if st.button(f"Save {chamber}", type="primary", key=f"avs_go_{fac}_{chamber}_{day}",
                                 width="stretch"):
                        try:
                            avo.save_sunday(day=day, city=city, facility=fac, chamber=chamber, photo=merged,
                                            by=user.email, department=dept)
                        except avo.AvoError as e:
                            _err(e)
                        else:
                            for k in pk:
                                _photo_store().pop(k, None)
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
    if not avo.can_open(user):
        st.error("You do not have Avo Monitoring access.")
        return
    common.html(CSS)
    role, depts = avo.role_of(user), avo.departments_of(user)
    common.html(f"<div class='av-h'>Avo Monitoring</div><div class='av-sub'>{common.esc(user.label)} · {role} · "
                f"{' + '.join(depts)}</div>")
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    dept = depts[0]
    if len(depts) > 1:   # PTP + PHD: the department this entry is for
        dept = st.segmented_control("Working for", depts, default=depts[0], key="av_dept") or depts[0]
    names = ["Log", "Logs", "Sunday"] + (["Chambers"] if role in ("Creator", "Owner") else [])
    # only the chosen part runs (tabs would run all of them and read every Avo tab on each click)
    part = st.segmented_control("Avo menu", names, default=names[0], key="av_part",
                                label_visibility="collapsed", width="stretch") or names[0]
    with st.container(key="avpage"):
        try:
            if part == "Log":
                _log(user, dept)
            elif part == "Logs":
                _logs(user, role, dept)
            elif part == "Sunday":
                _sunday(user, dept)
            elif part == "Chambers" and role in ("Creator", "Owner"):
                _setup(user)
        except avo.AvoError as e:
            _err(e)


# ------------------------------------------------------------------ Avo Access page (Creators)

def render_access(user: User) -> None:
    """10 Dec night (user): typed e-mail (no list), role Owner / Operations, department PTP / PHD / Both,
    one row per person with Edit. Creators and Avo Owners manage it."""
    common.show_flash()
    common.page_head("Avo Access", "Who can use Avo Monitoring · separate from the app's Access page")
    if not avo.is_admin(user):
        st.error("Only Creators and Avo Owners manage Avo access.")
        return
    common.html(CSS)
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    try:
        df = avo.people()
        cities = avo.cities()
        ch_all = avo.chambers()
    except avo.AvoError as e:
        _err(e)
        return
    active = df[df["Status"].map(avo._k) != "revoked"]
    t = st.columns(4)
    t[0].markdown(_tile("People", str(len(active)), "active"), unsafe_allow_html=True)
    t[1].markdown(_tile("Owners", str(int((active["Avo Role"] == "Owner").sum())), "full access"),
                  unsafe_allow_html=True)
    for i, d in enumerate(avo.DEPARTMENTS, start=2):
        n = int(active["Department"].isin([d, "Both"]).sum())
        t[i].markdown(_tile(d, str(n), "people"), unsafe_allow_html=True)

    edit = st.session_state.get("avx_edit")
    m = df["Email"].map(avo._k) == avo._k(edit) if edit else None
    old = df[m].iloc[-1].to_dict() if edit and m.any() else {}
    wh_opts = [f"{c_} · {f_}" for c_ in cities for f_ in avo.facilities(c_, ch_all)]
    old_c = [x.strip() for x in str(old.get("Cities", "") or "").split(",") if x.strip() in cities]
    old_f = {avo._k(x) for x in str(old.get("Facilities", "") or "").split(",") if x.strip()}
    with st.container(border=True):
        top = st.columns([4, 1])
        top[0].markdown(f"**{'Edit ' + old.get('Name', '') if old else 'Add a person'}**")
        if old and top[1].button("New person", key="avx_new", width="stretch"):
            st.session_state.pop("avx_edit", None)
            st.rerun()
        with st.form(f"avx_form_{avo._k(edit) or 'new'}", border=False, clear_on_submit=not old):
            a, b = st.columns([2, 1.2])
            email = a.text_input("Work e-mail", value=old.get("Email", ""), placeholder="name@ninjacart.com",
                                 disabled=bool(old))
            name = b.text_input("Name", value=old.get("Name", ""), placeholder="Full name")
            c, d = st.columns([1, 1.3])
            role = c.segmented_control("Role", avo.ROLES, default=old.get("Avo Role") or "Operations",
                                       key=f"avx_role_{avo._k(edit) or 'new'}")
            dept = d.segmented_control("Department", avo.DEPT_CHOICES, default=old.get("Department") or "PTP",
                                       key=f"avx_dept_{avo._k(edit) or 'new'}")
            e1, e2, e3 = st.columns(3)
            pick = e1.multiselect("Cities (empty = all)", cities, default=old_c)
            whs = e2.multiselect("Warehouses (empty = all)", wh_opts,
                                 default=[w for w in wh_opts if avo._k(w.split(" · ", 1)[1]) in old_f])
            pin = e3.text_input("PIN (4–6 digits)" + (" · empty = keep" if old else ""), type="password",
                                max_chars=6)
            status = "active"
            if old:
                status = st.segmented_control("Status", ["active", "revoked"],
                                              default="revoked" if avo._k(old.get("Status")) == "revoked" else "active",
                                              key=f"avx_st_{avo._k(edit)}") or "active"
            go = st.form_submit_button("Save changes" if old else "Give access", type="primary")
            st.caption("Owner: everything, incl. Javier's input, Chambers and this page. "
                       "Operations: log, Sunday change, ops reply; cannot give Javier's input.")
        if go:
            who = old.get("Email", "") if old else email
            facs = [w.split(" · ", 1)[1] for w in whs]
            pick = sorted(set(pick) | {w.split(" · ", 1)[0] for w in whs})
            try:
                what = avo.save_person(email=who, name=name, role=role or "Operations", department=dept or "PTP",
                                       cities=pick, status=status, pin=pin or None, by=user.email,
                                       facilities=facs)
            except avo.AvoError as e:
                _err(e)
            else:
                st.session_state.pop("avx_edit", None)
                common.flash("success", f"{who} {what} ({role or 'Operations'} · {dept or 'PTP'}). Send them the "
                             "app link, their e-mail and PIN privately.")
                st.rerun()

    show = st.segmented_control("Show", ["All"] + avo.DEPT_CHOICES, default="All", key="avx_show") or "All"
    view = df if show == "All" else df[df["Department"] == show]
    if view.empty:
        st.info("Nobody here yet.")
        return
    h = st.columns([1.3, 2.4, 1, 1, 2, 0.8, 0.8, 0.8])
    for c_, t_ in zip(h, ["Name", "E-mail", "Role", "Dept", "Cities · warehouses", "PIN", "Status", ""]):
        c_.caption(t_)
    for _, r in view.sort_values(["Avo Role", "Name"], ascending=[False, True]).iterrows():
        c = st.columns([1.3, 2.4, 1, 1, 2, 0.8, 0.8, 0.8], vertical_alignment="center")
        c[0].write(r["Name"] or "—")
        c[1].write(r["Email"])
        c[2].write(r["Avo Role"])
        c[3].write("PTP + PHD" if r["Department"] == "Both" else r["Department"])
        c[4].write(" · ".join(x for x in [r["Cities"] or "All", r["Facilities"] or "All"]))
        c[5].write(r["PIN"])
        c[6].write(r["Status"])
        if c[7].button("Edit", key=f"avx_e_{avo._k(r['Email'])}"):
            st.session_state["avx_edit"] = r["Email"]
            st.rerun()


def sidebar(user: User) -> None:
    """Side menu for an Avo-only sign-in: name, department, Refresh, Sign out."""
    with st.sidebar:
        common.html("<div class='gl-brand'><i>🥑</i>Avo Monitoring</div>")
        common.html(f"<div class='gl-me'><span class='gl-av'>{common.esc((user.label or user.email)[:1].upper())}"
                    f"</span><div style='min-width:0;overflow:hidden;text-overflow:ellipsis'><b>"
                    f"{common.esc(user.label)}</b><span class='r'>{common.esc(avo.role_of(user))} · "
                    f"{common.esc(' + '.join(avo.departments_of(user)))} · "
                    f"{common.esc(', '.join(user.cities) if user.cities else 'All cities')}</span></div></div>")
        c = st.columns(2)
        if c[0].button("Refresh", icon=":material/refresh:", width="stretch", key="avsb_ref"):
            avo._CACHE.clear()
        if c[1].button("Sign out", width="stretch", key="avsb_out"):
            common.sign_out()
            st.rerun()
        st.caption("Forgot your PIN? Ask a Creator to reset it on Avo Access.")
