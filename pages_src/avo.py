"""Avo Monitoring page (10 Dec 2026, TRIAL). All data in its own sheet: core/avo.py.

Parts (one short menu): Log inputs · Quality view · Ops response · Summary · Sunday · Chambers (Owners);
Operations: Log inputs · Ops response · Sunday. People: Avo Access page (render_access).
Phone first: every part fits about one screen; dropdowns only for place / chamber / time (no pills to mis-tap).
Photos: each reading's camera button opens a small window: Take photo (camera) or Choose from gallery."""
from __future__ import annotations

import base64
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
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(1){flex:1.4 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(2){flex:1.2 1 0 !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(3){flex:0 0 46px !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(4){flex:0 0 64px !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(5){flex:0 0 26px !important}
[class*="st-key-avrow"] [data-testid="stColumn"]:nth-child(5) button{min-height:30px;padding:0}
.av-pt{font-size:11px;line-height:1.2;text-align:center}.av-n2{color:#9AA096}
img.av-thumb{width:44px;height:30px;margin:0 auto 1px}
[class*="st-key-avrow"] input,[class*="st-key-avrow"] button{touch-action:manipulation}
.av-scroll{overflow-x:auto}
table.av-cells{min-width:560px}table.av-cells col.l{width:14%}table.av-cells col.p{width:44px}
table.av-cells td{border:1px solid #E3E7E0;height:40px;padding:2px 4px}
table.av-cells td.av-vc{text-align:left;line-height:1.15}table.av-cells td.av-vc b{display:block;font-weight:600}
table.av-cells td.av-vc i{font-style:normal;font-size:10.5px;color:#5B6358}
table.av-cells td.av-pc{padding:2px}table.av-cells td.av-old{outline:2px solid #D9A400}
img.av-zoom{width:38px;height:32px;object-fit:cover;border-radius:5px;cursor:zoom-in;display:block;margin:auto}
img.av-zoom:focus{position:fixed;inset:0;margin:auto;width:auto;height:auto;max-width:94vw;max-height:88vh;
  z-index:999999;border-radius:8px;box-shadow:0 0 0 100vmax rgba(0,0,0,.82);cursor:zoom-out;outline:none}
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


@st.cache_resource(show_spinner=False)
def _drafts() -> dict:
    """Server-side drafts per person (10 Dec night, user: keep what was typed and the photos until Submit, also
    after a refresh). Lost only when the app restarts. e-mail → {"photos", "meta", "vals", "nonce"}."""
    return {}


def _mine() -> dict:
    me = st.session_state.get("av_me", "_")
    return _drafts().setdefault(me, {"photos": {}, "meta": {}, "vals": {}, "nonce": 0})


def _photo_store() -> dict:
    return _mine()["photos"]


def _photo_meta() -> dict:
    """photo key → (time taken, 'camera' / 'gallery', time came from the photo itself)."""
    return _mine()["meta"]


def _drop_photo(pkey: str) -> None:
    _photo_store().pop(pkey, None)
    _photo_meta().pop(pkey, None)


def _photo_time_html(pkey: str) -> str:
    """Thumbnail (tap = full screen) + the time, right next to the camera button once a photo is in."""
    m = _photo_meta().get(pkey)
    data = _photo_store().get(pkey)
    if not m or not data:
        return "<div class='av-pt av-n2'>—</div>"
    t, src, _ = m
    age = (avo.now().replace(tzinfo=None) - t).total_seconds() / 60
    old = age > avo.OLD_PHOTO_MIN or (src == "gallery" and not m[2])
    b64 = base64.b64encode(data).decode("ascii")
    return (f"<div class='av-pt'><img tabindex='0' class='av-zoom av-thumb' src='data:image/jpeg;base64,{b64}'>"
            f"<b class='{'av-wt' if old else 'av-ok'}'>{t:%-I:%M %p}</b></div>")


def _keep(pkey: str, data: bytes, src: str) -> None:
    """Make the photo small once, right when it comes in, and keep it in the draft."""
    cam = avo.photo_time(data)
    b64, _, _ = avo.shrink(data)
    _photo_store()[pkey] = base64.b64decode(b64)
    _photo_meta()[pkey] = (cam or avo.now().replace(tzinfo=None), src, cam is not None)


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
    if pic is not None:                      # saved as soon as it is in: no extra "Use photo" tap
        try:
            with st.spinner("Saving photo…"):
                _keep(pkey, pic.getvalue(), "camera" if how == "Take photo" else "gallery")
        except avo.AvoError as e:
            _err(e)
            return
        st.rerun()
    old = _photo_store().get(pkey)
    if old:
        st.image(old, caption="Current photo", width=220)
        if st.button("Remove photo", key=f"avdlg_rm_{pkey}", icon=":material/delete:", width="stretch"):
            _drop_photo(pkey)
            st.rerun()
    if st.button("Close", key=f"avdlg_no_{pkey}", width="stretch"):
        st.rerun()


def _photo_button(pkey: str, label: str, hint: str, btn_label: str = "") -> bool:
    """Camera button (no photo yet) or green tick (photo taken; tap = see / retake / remove)."""
    has = pkey in _photo_store()
    if st.button(btn_label, key=f"avbtn_{pkey}",
                 icon=":material/check_circle:" if has else ":material/photo_camera:",
                 type="secondary"):
        _photo_dialog(pkey, label, hint)
    return has


def _remove_button(pkey: str) -> None:
    if pkey in _photo_store():
        if st.button("", key=f"avrm_{pkey}", icon=":material/close:", type="tertiary"):
            _drop_photo(pkey)
            st.rerun()


def _save_val(vkey: str, wkey: str) -> None:
    v = str(st.session_state.get(wkey, "") or "").strip()
    if v:
        _mine()["vals"][vkey] = v
    else:
        _mine()["vals"].pop(vkey, None)


# ------------------------------------------------------------------ Log inputs

def _log(user: User, dept: str, day: date) -> None:
    ch = avo.chambers()
    city, fac = _place(user, ch, "avl")
    if not fac:
        return
    names = avo.chamber_names(city, fac, ch)
    if not names:
        st.info("No chamber in this facility yet (Chambers).")
        return
    with st.container(key="avtwo_avl_cs"):
        a, b = st.columns(2)
        with a:
            chamber = _pick("Chamber", names, f"avl_ch_{city}_{fac}")
        with b:
            slot = st.selectbox("Time slot", avo.SLOTS, index=avo.SLOTS.index(avo.nearest_slot()), key="avl_slot")
    nonce = _mine()["nonce"]
    base = f"{day}:{fac}:{chamber}:{slot}"
    values = {}
    for key, label, _, _ in avo.FIELDS:
        pk, vk = f"{base}:{key}", f"{base}:{key}"
        wk = f"avl_v_{vk}_{nonce}"
        if wk not in st.session_state and vk in _mine()["vals"]:
            st.session_state[wk] = _mine()["vals"][vk]          # draft back after a refresh
        with st.container(key=f"avrow_{key}"):
            a, b, c, d, e = st.columns(5, vertical_alignment="center")
            a.markdown(label.replace(" temperature", " temp").replace("Pulp temp ", "Pulp ").split(" · ")[0])
            with b:
                values[key] = st.text_input(f"{label} °C", key=wk, placeholder="°C", label_visibility="collapsed",
                                            on_change=_save_val, args=(vk, wk))
            with c:
                _photo_button(pk, label, avo.HINTS[key])
            with d:
                common.html(_photo_time_html(pk))
            with e:
                _remove_button(pk)
    keys = {key: f"{base}:{key}" for key, *_ in avo.FIELDS}
    files = {k: _photo_store()[pk] for k, pk in keys.items() if pk in _photo_store()}
    taken = {k: _photo_meta()[pk][0] for k, pk in keys.items() if pk in _photo_meta()}
    left = len(avo.FIELDS) - len(files)
    kept = len(files) + sum(1 for k in keys.values() if k in _mine()["vals"])
    st.caption(f"{day:%a %d %b} · probe the fruit, don't cut it"
               + (" · draft kept until you submit (also after a refresh)" if kept else ""))
    if st.button("Submit reading" if not left else f"Submit · {left} photo{'s' if left > 1 else ''} left",
                 type="primary", width="stretch", disabled=bool(left), key=f"avl_go_{base}_{nonce}"):
        try:
            with st.spinner("Saving…"):
                avo.save_reading(day=day, slot=slot, city=city, facility=fac, chamber=chamber, values=values,
                                 files=files, by=user.email, department=dept, taken_at=taken)
        except avo.AvoError as e:
            _err(e)
        else:
            _mine()["nonce"] = nonce + 1
            for k in keys.values():
                _drop_photo(k)
                _mine()["vals"].pop(k, None)
            common.flash("success", f"Saved · {chamber} · {slot} slot")
            st.rerun()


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


def _chambers_of(city: str, facs: list[str], ch) -> list[tuple[str, str]]:
    return [(f, c) for f in facs for c in avo.chamber_names(city, f, ch)]


# ------------------------------------------------------------------ Quality view (Xavier's input + ops reply)

def _slot_head(slot: str) -> str:
    return slot.replace(" AM", "a").replace(" PM", "p").replace(":00", "")


def _cells_table(day: date, sub) -> str:
    """One row per reading; each slot = a value cell (value + photo time in brackets) and its own photo cell
    (tap = full screen, tap again = close). Then Captured at and By across both cells."""
    by_slot = {s: (sub[sub["Time"] == s].iloc[-1] if (sub["Time"] == s).any() else None) for s in avo.SLOTS}
    ids = [r[p] for r in by_slot.values() if r is not None for *_, p in avo.FIELDS if str(r.get(p, "")).strip()]
    got = avo.photos(ids) if ids else {}
    head = ("<tr><th class='l'>Reading</th>"
            + "".join(f"<th colspan='2'>{_slot_head(s)}</th>" for s in avo.SLOTS) + "</tr>")
    body = ""
    for _, label, vcol, pcol in avo.FIELDS:
        short = label.replace(" temperature", " temp").replace("Pulp temp ", "Pulp ").split(" · ")[0]
        body += f"<tr><td class='l'>{common.esc(short)}</td>"
        for s, r in by_slot.items():
            if r is None or not str(r.get(vcol, "")).strip():
                body += "<td class='av-n'>—</td><td class='av-pc av-n'></td>"
                continue
            ph = got.get(str(r.get(pcol, ""))) or {}
            t = avo.nice_time(ph.get("Taken At"))
            old = avo.is_old(ph.get("Taken At"), ph.get("Uploaded At"))
            body += (f"<td class='av-vc'><b>{common.esc(r[vcol])}</b>"
                     + (f"<i>({t})</i>" if t else "") + "</td>")
            if ph.get("Data"):
                body += (f"<td class='av-pc{' av-old' if old else ''}'><img tabindex='0' class='av-zoom' "
                         f"alt='{common.esc(short)} {s}' src='data:image/jpeg;base64,{ph['Data']}'></td>")
            else:
                body += "<td class='av-pc av-n'></td>"
        body += "</tr>"
    body += "<tr><td class='l av-muted'>Captured at</td>" + "".join(
        (f"<td colspan='2' class='{'av-g' if avo.on_time(day, s, r['Logged At']) else 'av-a'}'>"
         f"{avo.nice_time(r['Logged At'])}</td>") if r is not None else
        {"missed": "<td colspan='2' class='av-r'>Missed</td>", "open": "<td colspan='2' class='av-a'>Open</td>"}.get(
            avo.slot_state(day, s), "<td colspan='2' class='av-n'>—</td>")
        for s, r in by_slot.items()) + "</tr>"
    body += "<tr><td class='l av-muted'>By</td>" + "".join(
        f"<td colspan='2' class='av-muted'>{common.esc(str(r['Logged By']).split('@')[0])}</td>" if r is not None
        else "<td colspan='2'></td>" for r in by_slot.values()) + "</tr>"
    cols = "<col class='l'>" + "<col><col class='p'>" * len(avo.SLOTS)
    return f"<div class='av-scroll'><table class='av-t av-cells'><colgroup>{cols}</colgroup>{head}{body}</table></div>"


def _quality(user: User, role: str, dept: str) -> None:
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
    common.html("<div class='av-tiles'>" + _tile("Xavier's inputs", str(n_in)) + _tile("Chambers", str(len(pairs)))
                + _tile("Replies", f"{n_re} / {n_in}") + "</div>")
    for fac in facs:
        st.markdown(f"#### {fac}")
        for chamber in avo.chamber_names(city, fac, ch):
            k = avo._key(fac, chamber)
            with st.container(border=True):
                left, right = st.columns([2.3, 1])
                with left:
                    st.markdown(f"**{chamber}**")
                    sub = df[(df["Facility"] == fac) & (df["Chamber"] == chamber)] if not df.empty else df
                    common.html(_cells_table(day, sub))
                with right:
                    _input_box(user, role, dept, day, city, fac, chamber, ins.get(k), res.get(k))


def _input_box(user: User, role: str, dept: str, day: date, city: str, fac: str, chamber: str, inp, resp) -> None:
    k = avo._key(fac, chamber)
    if role in ("Creator", "Owner"):
        txt = st.text_area("Xavier's input", value=inp["Input"] if inp else "", key=f"avq_t_{day}_{k}",
                           height=80, placeholder="Type the input for this chamber")
        if st.button("Save", type="primary", key=f"avq_s_{day}_{k}", width="stretch"):
            try:
                avo.save_input(day, city, fac, chamber, txt, user.email)
            except avo.AvoError as e:
                _err(e)
            else:
                common.flash("success", f"Xavier's input saved · {chamber}")
                st.rerun()
    else:
        st.markdown("**Xavier's input**")
    if inp:
        common.html(f"<div class='av-q'><b>{avo.nice_time(inp['Given At'])}</b>: {common.esc(inp['Input'])}</div>")
    elif role not in ("Creator", "Owner"):
        st.caption("No input yet.")
    if not inp:
        return
    st.markdown("**Ops reply**")
    r_ = st.selectbox("Ops reply", avo.RESPONSES, key=f"avo_r_{day}_{k}", label_visibility="collapsed",
                      index=avo.RESPONSES.index(resp["Response"]) if resp else None, placeholder="Choose")
    note = st.text_input("Comment", value=resp["Note"] if resp else "", key=f"avo_n_{day}_{k}",
                         label_visibility="collapsed", placeholder="Comment (needed for Not implemented)")
    if st.button("Submit reply" if not resp else "Update reply", key=f"avo_s_{day}_{k}", width="stretch"):
        try:
            avo.save_response(day, city, fac, chamber, r_ or "", note, user.email, dept)
        except avo.AvoError as e:
            _err(e)
        else:
            common.flash("success", f"Reply saved · {chamber}")
            st.rerun()
    if resp:
        st.caption(f"{resp['Response']} · {avo.nice_time(resp['Responded At'])} by "
                   f"{str(resp['Responded By']).split('@')[0]}")


# ------------------------------------------------------------------ Consolidated summary (manager)

def _summary(user: User) -> None:
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avm", facility=False)
    if not city:
        return
    sm = avo.summary(day, city, ch)
    sm = sm[sm["Facility"].isin(facs)]
    given = sm[sm["Xavier's input"] != ""]
    common.html("<div class='av-tiles' style='grid-template-columns:repeat(4,minmax(0,1fr))'>"
                + _tile("Inputs", str(len(given))) + _tile("Followed", str(int((sm["Followed"] == "Yes").sum())))
                + _tile("Not followed", str(int((sm["Followed"] == "No").sum())))
                + _tile("No reply", str(int((sm["Followed"] == "No reply").sum()))) + "</div>")
    colour = {"Yes": "background-color:#E7F3E9;color:#1F4A27", "No": "background-color:#FDECEC;color:#A32D2D",
              "No reply": "background-color:#FFF4E5;color:#7A4A00"}
    st.dataframe(sm.style.map(lambda v: colour.get(v, ""), subset=["Followed"]), hide_index=True,
                 width="stretch")
    st.caption("Decisions and follow-through only: no temperatures or photos here.")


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
                                _drop_photo(k)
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


def _top(user: User, title: str, admin_only: bool = False):
    """Page top: title, who, the sheet box, 'Working for' for PTP + PHD people. None = no access."""
    common.show_flash()
    if not avo.can_open(user) or (admin_only and not avo.is_admin(user)):
        st.error("You do not have access to this page.")
        return None
    common.html(CSS)
    st.session_state["av_me"] = avo._k(user.email)
    role, depts = avo.role_of(user), avo.departments_of(user)
    common.html(f"<div class='av-h'>{common.esc(title)}</div><div class='av-sub'>{common.esc(user.label)} · {role} · "
                f"{' + '.join(depts)}</div>")
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    dept = depts[0]
    if len(depts) > 1 and not admin_only:   # PTP + PHD: the department this entry is for
        dept = st.segmented_control("Working for", depts, default=depts[0], key="av_dept") or depts[0]
    return role, dept


def render_log(user: User) -> None:
    """Log inputs: Date on top, then Readings or Sunday change."""
    top = _top(user, "Log inputs")
    if not top:
        return
    _, dept = top
    md = avo.monitoring_day()
    c = st.columns([1, 1.4])
    with c[0]:
        day = st.date_input("Date", md, min_value=md - timedelta(days=1), max_value=md, key="avl_day",
                            format="DD/MM/YYYY")
    with c[1]:
        part = st.segmented_control("Log", ["Readings", "Sunday change"], default="Readings", key="avl_part",
                                    label_visibility="hidden") or "Readings"
    with st.container(key="avpage"):
        try:
            if part == "Readings":
                _log(user, dept, day)
            else:
                _sunday(user, dept)
        except avo.AvoError as e:
            _err(e)


def render_quality(user: User) -> None:
    top = _top(user, "Quality view")
    if not top:
        return
    try:
        _quality(user, *top)
    except avo.AvoError as e:
        _err(e)


def render_summary(user: User) -> None:
    if not _top(user, "Summary", admin_only=True):
        return
    try:
        _summary(user)
    except avo.AvoError as e:
        _err(e)


def render(user: User) -> None:          # old address /avo-monitoring = Log inputs
    render_log(user)


def avo_pages(user: User) -> list:
    """10 Dec night (user): the Avo pages in the side menu. Operations: Log inputs + Quality view."""
    out = [st.Page(lambda: render_log(user), title="Log inputs", icon="📝", url_path="avo-monitoring"),
           st.Page(lambda: render_quality(user), title="Quality view", icon="🔎", url_path="avo-quality")]
    if avo.is_admin(user):
        out += [st.Page(lambda: render_summary(user), title="Summary", icon="📋", url_path="avo-summary"),
                st.Page(lambda: render_access(user), title="Access", icon="🔐", url_path="avo-access")]
    return out


# ------------------------------------------------------------------ Avo Access page (Creators)

def render_access(user: User) -> None:
    """10 Dec night (user): typed e-mail (no list), role Owner / Operations, department PTP / PHD / Both,
    one row per person with Edit. Creators and Avo Owners manage it."""
    if not _top(user, "Access", admin_only=True):
        return
    part = st.segmented_control("Access", ["People", "Chambers"], default="People", key="avx_part",
                                label_visibility="collapsed") or "People"
    if part == "Chambers":
        try:
            _setup(user)
        except avo.AvoError as e:
            _err(e)
        return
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
            st.caption("Owner: everything, incl. Xavier's input, Chambers and this page. "
                       "Operations: log, Sunday change, ops reply; cannot give Xavier's input.")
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
