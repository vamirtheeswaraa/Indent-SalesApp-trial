"""Avo Monitoring page (10 Dec 2026, TRIAL). All data in its own sheet: core/avo.py.

Parts (one short menu): Log inputs · Quality view · Ops response · Summary · Sunday · Chambers (Owners);
Operations: Log inputs · Ops response · Sunday. People: Avo Access page (render_access).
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
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(1){flex:1.6 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(2){flex:1.2 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(3){flex:0 0 52px !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(4){flex:0 0 74px !important}
.av-pt{font-size:12px;line-height:1.25}.av-n2{color:#9AA096}
[class*="st-key-avrow"] input,[class*="st-key-avrow"] button{touch-action:manipulation}
.av-q{border-left:3px solid #378ADD;background:#E6F1FB;color:#0C447C;padding:6px 10px;font-size:13.5px;margin:4px 0}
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


def _photo_meta() -> dict:
    """photo key → (time taken, 'camera' / 'gallery', time came from the photo itself)."""
    return st.session_state.setdefault("av_photo_meta", {})


def _photo_time_html(pkey: str) -> str:
    """The time shown right next to the camera button once a photo is in (green fresh, amber old / gallery)."""
    m = _photo_meta().get(pkey)
    if not m:
        return "<div class='av-pt av-n2'>—</div>"
    t, src, _ = m
    age = (avo.now().replace(tzinfo=None) - t).total_seconds() / 60
    old = age > avo.OLD_PHOTO_MIN or (src == "gallery" and not m[2])
    return (f"<div class='av-pt'><b class='{'av-wt' if old else 'av-ok'}'>{t:%-I:%M %p}</b><br>"
            f"<span class='av-muted'>{src}{' · old' if age > avo.OLD_PHOTO_MIN else ''}</span></div>")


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
        data = pic.getvalue()
        _photo_store()[pkey] = data
        cam = avo.photo_time(data)
        src = "camera" if how == "Take photo" else "gallery"
        _photo_meta()[pkey] = (cam or avo.now().replace(tzinfo=None), src, cam is not None)
        st.rerun()
    if b.button("Cancel", key=f"avdlg_no_{pkey}", width="stretch"):
        st.rerun()


def _photo_button(pkey: str, label: str, hint: str, btn_label: str = "") -> bool:
    """Camera button (no photo yet) or green tick (photo taken; tap = see / retake). True when a photo is held."""
    has = pkey in _photo_store()
    if st.button(btn_label, key=f"avbtn_{pkey}",
                 icon=":material/check_circle:" if has else ":material/photo_camera:",
                 type="secondary"):
        _photo_dialog(pkey, label, hint)
    return has


# ------------------------------------------------------------------ Log inputs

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
            slot = st.selectbox("Time slot", avo.SLOTS, index=avo.SLOTS.index(avo.nearest_slot()), key="avl_slot")
    nonce = st.session_state.get("avl_nonce", 0)
    values = {}
    for key, label, _, _ in avo.FIELDS:
        pk = f"r{nonce}:{chamber}:{key}"
        with st.container(key=f"avrow_{key}"):
            a, b, c, d = st.columns(4, vertical_alignment="center")
            a.markdown(label.replace(" temperature", " temp").replace("Pulp temp ", "Pulp ").split(" · ")[0])
            with b:
                values[key] = st.text_input(f"{label} °C", key=f"avl_v_{key}_{nonce}", placeholder="°C",
                                            label_visibility="collapsed")
            with c:
                _photo_button(pk, label, avo.HINTS[key])
            with d:
                common.html(_photo_time_html(pk))
    keys = {key: f"r{nonce}:{chamber}:{key}" for key, *_ in avo.FIELDS}
    files = {k: _photo_store()[pk] for k, pk in keys.items() if pk in _photo_store()}
    taken = {k: _photo_meta()[pk][0] for k, pk in keys.items() if pk in _photo_meta()}
    left = len(avo.FIELDS) - len(files)
    st.caption(f"{day:%a %d %b} · probe the fruit, don't cut it · photo time = camera time, else when added")
    if st.button("Submit reading" if not left else f"Submit · {left} photo{'s' if left > 1 else ''} left",
                 type="primary", width="stretch", disabled=bool(left), key=f"avl_go_{nonce}"):
        try:
            with st.spinner("Saving…"):
                avo.save_reading(day=day, slot=slot, city=city, facility=fac, chamber=chamber, values=values,
                                 files=files, by=user.email, department=dept, taken_at=taken)
        except avo.AvoError as e:
            _err(e)
        else:
            st.session_state["avl_nonce"] = nonce + 1
            for k in [k for k in _photo_store() if k.startswith(f"r{nonce}:")]:
                _photo_store().pop(k, None)
                _photo_meta().pop(k, None)
            common.flash("success", f"Saved · {chamber} · {slot} slot")
            st.rerun()
    with st.popover("Another date", icon=":material/calendar_month:"):
        st.selectbox("Date", [avo.monitoring_day(), avo.monitoring_day() - timedelta(days=1)],
                     format_func=lambda d: d.strftime("%a %d %b"), key="avl_day")


# ------------------------------------------------------------------ shared: filters, readings card

def _filters(user: User, ch, key: str, facility: bool = True):
    """Date · City · Facility (All). Returns (day, city, [facilities])."""
    places = _places(user, ch)
    cities = list(dict.fromkeys(c for c, _ in places))
    with st.container(key=f"avtwo_{key}"):
        cols = st.columns(3 if facility else 2)
        with cols[0]:
            day = st.date_input("Date", avo.monitoring_day(), key=f"{key}_day", format="DD/MM/YYYY")
        with cols[1]:
            city = _pick("City", cities, f"{key}_city")
        facs = [f for c_, f in places if c_ == city]
        if facility and city:
            with cols[2]:
                pick = st.selectbox("Facility", ["All"] + facs, key=f"{key}_fac_{city}")
            facs = facs if pick == "All" else [pick]
    return day, city, facs


def _readings_block(day: date, df, fac: str, chamber: str, key: str) -> None:
    sub = df[(df["Facility"] == fac) & (df["Chamber"] == chamber)] if not df.empty else df
    if sub.empty:
        st.caption("No reading yet today.")
        return
    common.html(_detail_table(day, sub))
    _photos(day, sub, key)


def _chambers_of(city: str, facs: list[str], ch) -> list[tuple[str, str]]:
    return [(f, c) for f in facs for c in avo.chamber_names(city, f, ch)]


# ------------------------------------------------------------------ Quality view (Javier)

def _quality(user: User, role: str) -> None:
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avq")
    if not city:
        return
    df = avo.readings(day, city)
    ins, res = avo.inputs_for(day, city), avo.responses_for(day, city)
    pairs = _chambers_of(city, facs, ch)
    keys = [avo._key(f, c) for f, c in pairs]
    n_in = sum(1 for k in keys if k in ins)
    n_re = sum(1 for k in keys if k in res)
    common.html("<div class='av-tiles'>" + _tile("Total inputs", str(n_in)) + _tile("Chambers", str(len(pairs)))
                + _tile("Replies", f"{n_re} / {n_in}") + "</div>")
    if pairs:
        rows = "".join(
            f"<tr><td class='l'>{common.esc(f)} · {common.esc(c)}</td><td>{int(avo._key(f, c) in ins)}</td>"
            f"<td>{int(avo._key(f, c) in res)}</td><td class='"
            + ("av-g'>matched" if (avo._key(f, c) in ins) == (avo._key(f, c) in res) and avo._key(f, c) in ins
               else "av-a'>1 waiting" if avo._key(f, c) in ins else "av-n'>—") + "</td></tr>"
            for f, c in pairs)
        common.html("<table class='av-t'><tr><th class='l'>Chamber</th><th>Inputs</th><th>Replies</th><th></th></tr>"
                    f"{rows}</table>")
    for fac in facs:
        st.markdown(f"#### {fac}")
        for chamber in avo.chamber_names(city, fac, ch):
            k = avo._key(fac, chamber)
            with st.container(border=True):
                left, right = st.columns([1.9, 1])
                with left:
                    st.markdown(f"**{chamber}**")
                    _readings_block(day, df, fac, chamber, f"q_{k}")
                with right:
                    _input_box(user, role, day, city, fac, chamber, ins.get(k), res.get(k))


def _input_box(user: User, role: str, day: date, city: str, fac: str, chamber: str, inp, resp) -> None:
    k = avo._key(fac, chamber)
    if role not in ("Creator", "Owner"):
        st.markdown("**Javier's input**")
        common.html(f"<div class='av-q'>{common.esc(inp['Input']) if inp else 'Not given yet'}</div>")
    else:
        opts = avo.INPUT_OPTIONS
        idx = opts.index(inp["Option"]) if inp and inp.get("Option") in opts else None
        opt = st.selectbox("Javier's input", opts, index=idx, key=f"avq_o_{day}_{k}", placeholder="Choose")
        note = st.text_input("Note", value=inp.get("Note", "") if inp else "", key=f"avq_n_{day}_{k}",
                             placeholder="Optional (needed for Other)")
        if st.button("Save", type="primary", key=f"avq_s_{day}_{k}", width="stretch"):
            try:
                avo.save_input(day, city, fac, chamber, opt or "", note, user.email)
            except avo.AvoError as e:
                _err(e)
            else:
                common.flash("success", f"Input saved · {chamber}")
                st.rerun()
    if inp:
        st.caption(f"Given {avo.nice_time(inp['Given At'])} by {str(inp['Given By']).split('@')[0]}")
    if resp:
        st.caption(f"Ops: {resp['Response']} · {avo.nice_time(resp['Responded At'])}"
                   + (f" · {resp['Note']}" if resp.get("Note") else ""))


# ------------------------------------------------------------------ Ops response

def _ops(user: User, dept: str) -> None:
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avo")
    if not city:
        return
    df = avo.readings(day, city)
    ins, res = avo.inputs_for(day, city), avo.responses_for(day, city)
    pairs = _chambers_of(city, facs, ch)
    due = sum(1 for _ in pairs for s in avo.SLOTS if avo.slot_state(day, s) != "later")
    done = (len(df[df["Facility"].isin(facs)].drop_duplicates(["Time", "Facility", "Chamber"]))
            if not df.empty else 0)
    with_in = [(f, c) for f, c in pairs if avo._key(f, c) in ins]
    waiting = [(f, c) for f, c in with_in if avo._key(f, c) not in res]
    common.html("<div class='av-tiles' style='grid-template-columns:repeat(4,minmax(0,1fr))'>"
                + _tile("Readings", f"{done}/{due}", "of those due") + _tile("Javier's inputs", str(len(with_in)))
                + _tile("Replied", str(len(with_in) - len(waiting))) + _tile("Waiting", str(len(waiting)))
                + "</div>")
    if not with_in:
        st.info("No input from Javier for these chambers yet.")
    for f, c in sorted(with_in, key=lambda x: avo._key(*x) in res):
        k = avo._key(f, c)
        inp, resp = ins[k], res.get(k)
        with st.container(border=True):
            st.markdown(f"**{c}** · {f} · " + (f"<span class='av-ok'>{common.esc(resp['Response'])} · "
                        f"{avo.nice_time(resp['Responded At'])}</span>" if resp
                        else "<span class='av-wt'>Waiting for your reply</span>"), unsafe_allow_html=True)
            common.html(f"<div class='av-q'><b>Javier · {avo.nice_time(inp['Given At'])}</b>: "
                        f"{common.esc(inp['Input'])}</div>")
            with st.expander("Readings and photos", expanded=resp is None):
                _readings_block(day, df, f, c, f"o_{k}")
            with st.container(key=f"avtwo_or_{k}"):
                a, b = st.columns([1, 1.6])
                with a:
                    r_ = st.selectbox("Reply", avo.RESPONSES, key=f"avo_r_{day}_{k}",
                                      index=avo.RESPONSES.index(resp["Response"]) if resp else None,
                                      placeholder="Choose")
                with b:
                    note = st.text_input("Comment", value=resp["Note"] if resp else "", key=f"avo_n_{day}_{k}",
                                         placeholder="What was done (needed for Not implemented)")
            if st.button("Submit reply" if not resp else "Update reply", key=f"avo_s_{day}_{k}",
                         type="primary" if not resp else "secondary", width="stretch"):
                try:
                    avo.save_response(day, city, f, c, r_ or "", note, user.email, dept)
                except avo.AvoError as e:
                    _err(e)
                else:
                    common.flash("success", f"Reply saved · {c}")
                    st.rerun()


# ------------------------------------------------------------------ Consolidated summary (manager)

def _summary(user: User) -> None:
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avm", facility=False)
    if not city:
        return
    sm = avo.summary(day, city, ch)
    sm = sm[sm["Facility"].isin(facs)]
    given = sm[sm["Javier's input"] != ""]
    common.html("<div class='av-tiles' style='grid-template-columns:repeat(4,minmax(0,1fr))'>"
                + _tile("Inputs", str(len(given))) + _tile("Followed", str(int((sm["Followed"] == "Yes").sum())))
                + _tile("Not followed", str(int((sm["Followed"] == "No").sum())))
                + _tile("No reply", str(int((sm["Followed"] == "No reply").sum()))) + "</div>")
    colour = {"Yes": "background-color:#E7F3E9;color:#1F4A27", "No": "background-color:#FDECEC;color:#A32D2D",
              "No reply": "background-color:#FFF4E5;color:#7A4A00"}
    st.dataframe(sm.style.map(lambda v: colour.get(v, ""), subset=["Followed"]), hide_index=True,
                 width="stretch")
    st.caption("Decisions and follow-through only: no temperatures or photos here.")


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


def _photos(day: date, sub, key: str = "") -> None:
    logged = [s for s in avo.SLOTS if (sub["Time"] == s).any()]
    if not logged:
        return
    slot = st.selectbox("Photos of", logged, key=f"avp_slot_{day}_{key}", index=len(logged) - 1, format_func=lambda s: f"{s} reading")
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
    if st.button("Open photos big", icon=":material/fullscreen:", key=f"avp_big_{day}_{slot}_{key}"):
        st.session_state["av_view_i"] = 0
        _viewer(items)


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
    owner = role in ("Creator", "Owner")
    names = (["Log inputs", "Quality view", "Ops response", "Summary", "Sunday", "Chambers"] if owner
             else ["Log inputs", "Ops response", "Sunday"])
    # only the chosen part runs (tabs would run all of them and read every Avo tab on each click)
    part = st.segmented_control("Avo menu", names, default=names[0], key="av_part",
                                label_visibility="collapsed", width="stretch") or names[0]
    with st.container(key="avpage"):
        try:
            if part == "Log inputs":
                _log(user, dept)
            elif part == "Quality view" and owner:
                _quality(user, role)
            elif part == "Ops response":
                _ops(user, dept)
            elif part == "Summary" and owner:
                _summary(user)
            elif part == "Sunday":
                _sunday(user, dept)
            elif part == "Chambers" and owner:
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
