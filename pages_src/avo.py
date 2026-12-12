"""Avo Monitoring page (10 Dec 2026, TRIAL). All data in its own sheet: core/avo.py.

Parts (one short menu): Log inputs · Quality view · Ops response · Summary · Sunday · Chambers (Owners);
Operations: Log inputs · Ops response · Sunday. People: Avo Access page (render_access).
Phone first: every part fits about one screen; dropdowns only for place / chamber / time (no pills to mis-tap).
Photos: each reading's camera button opens a small window: Take photo (camera) or Choose from gallery."""
from __future__ import annotations

import base64
from datetime import date, datetime, timedelta
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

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
img.av-zoom:focus{position:fixed;inset:0;margin:auto !important;width:auto !important;height:auto !important;
  max-width:94vw;max-height:88vh;z-index:999999;border-radius:8px;outline:none;pointer-events:none}
.av-veil{display:none}
img.av-zoom:focus + .av-veil{display:block;position:fixed;inset:0;z-index:999998;background:rgba(0,0,0,.82);cursor:zoom-out}
table.av-q2{width:100%;border-collapse:collapse;table-layout:fixed;min-width:620px}
table.av-q2 col.l{width:12%}
table.av-q2,table.av-q2 th,table.av-q2 td{border-left:none !important;border-right:none !important;border-top:none !important;
  background:transparent !important}
table.av-q2 th{font-weight:400;color:#5B6358;font-size:12px;text-align:left;padding:0 6px 5px;border-bottom:1px solid #E6E9E3}
table.av-q2 td{padding:3px 6px;border-bottom:1px solid #EEF0EC;vertical-align:middle}
table.av-q2 td.l{color:#5B6358;font-size:13px}table.av-q2 td.d{color:#A3A9A0}
table.av-q2 td.m{color:#A32D2D;font-size:12.5px}table.av-q2 td.o{color:#7A4A00;font-size:12.5px}
table.av-q2 tr.f td{border-bottom:none;padding-top:6px}
table.av-q2 .c{display:flex;gap:8px;align-items:center;justify-content:space-between}
table.av-q2 .v b{display:inline;font-size:13.5px;font-weight:600;white-space:nowrap}
table.av-q2 .v i{font-style:normal;font-size:10.5px;margin-left:5px;color:#5B6358;white-space:nowrap}
table.av-q2 img.av-zoom{width:30px;height:24px;border-radius:6px;margin:0;flex:none}
table.av-q2 img.av-oldimg{outline:2px solid #D9A400}
.av-chip{display:inline-block;font-size:11.5px;padding:2px 10px;border-radius:999px;margin:0 0 4px 6px;white-space:nowrap}
.av-chg{background:#E7F3E9;color:#1F4A27}.av-cha{background:#FFF4E5;color:#7A4A00}.av-chn{background:#F1F2EF;color:#5B6358}
.av-top{display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:6px;margin-bottom:6px}
.av-top b{font-size:16px;font-weight:600}
[class*="st-key-avbox_"]{border:1px solid #DADCE0;border-radius:12px;background:#fff;padding:11px 13px;gap:.45rem;
  height:100%}
[class*="st-key-avbox_"] [data-testid="stMarkdownContainer"],[class*="st-key-avcard_"] [data-testid="stMarkdownContainer"]{
  margin-bottom:0 !important}
.av-bh{display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:11px;color:#5f6368}
.av-bh .t{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:500;color:#1f1f1f}
.av-bh .t.s{font-size:12px}
.av-bh .t i{width:7px;height:7px;border-radius:50%;display:inline-block}
.av-bt{font-size:13.5px;line-height:1.5;color:#1f1f1f}
.av-be{font-size:12px;color:#80868b}
.av-sep{border-top:1px solid #ECEEF0;margin-top:2px}
[class*="st-key-avfld_"]{background:#F1F3F4;border-radius:8px;padding:0 3px 0 10px;gap:0}
[class*="st-key-avfld_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:0 !important;align-items:center}
[class*="st-key-avfld_"] [data-testid="stColumn"]:first-child{flex:1 1 auto !important;min-width:0 !important;width:auto !important}
[class*="st-key-avfld_"] [data-testid="stColumn"]:last-child{flex:0 0 28px !important;min-width:28px !important;width:28px !important}
[class*="st-key-avfld_"] [data-baseweb="input"],[class*="st-key-avfld_"] [data-baseweb="base-input"]{
  border:none !important;background:transparent !important;min-height:34px;height:34px}
[class*="st-key-avfld_"] [data-testid="stTextInputRootElement"],[class*="st-key-avfld_"] [data-testid="stTextInputRootElement"] *{
  border-color:transparent !important;background:transparent !important;box-shadow:none !important}
[class*="st-key-avfld_"] [data-testid="stTextInputRootElement"]{border:none !important}
[class*="st-key-avcard_"] [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{height:100%}
[class*="st-key-avcard_"] [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [class*="st-key-avbox_"]{flex:1 1 auto}
[class*="st-key-avfld_"] input{background:transparent !important;font-size:13px;padding:0 !important}
[class*="st-key-avfld_"] button{width:26px;height:26px;min-height:26px;padding:0;border-radius:50%;color:#5f6368;
  border:none !important;background:transparent !important}
[class*="st-key-avfld_"] button:hover{background:#E8F0FE !important;color:#0b57d0}
[class*="st-key-avfld_"] button p{display:none}
table.av-sum{width:100%;border-collapse:collapse;table-layout:fixed;min-width:620px}
table.av-sum th,table.av-sum td{padding:6px 8px;border:1px solid #E3E7E0 !important;font-size:12.5px;vertical-align:top;
  text-align:left;overflow-wrap:break-word;line-height:1.45;background:transparent}
table.av-sum th{background:#F3F5F1 !important;color:#5B6358;font-weight:500;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
table.av-sum .ts{font-size:10.5px;color:#5B6358;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
  margin-bottom:2px}
table.av-sum td.nm{position:relative;white-space:nowrap;outline:none}
table.av-sum td.nm .t{display:block;overflow:hidden;text-overflow:ellipsis;cursor:default}
table.av-sum td.nm .tip{display:none;position:absolute;left:4px;top:calc(100% - 2px);z-index:20;background:#fff;
  border:1px solid #C9CFC5;border-radius:6px;padding:3px 8px;font-size:12px;white-space:nowrap;
  box-shadow:0 2px 6px rgba(0,0,0,.08)}
table.av-sum td.nm:hover .tip,table.av-sum td.nm:focus .tip{display:block}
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
            "<span class='av-veil' tabindex='-1'></span>"
            f"<b class='{'av-wt' if old else 'av-ok'}'>{t:%-I:%M %p}</b></div>")


_cam = components.declare_component("avo_cam", path=str(Path(__file__).parent / "avocam"))


def _keep(pkey: str, b64: str, taken_ms, src: str) -> None:
    """The phone already made the photo small (11 Dec: back camera + shrink on the phone, so the upload is tiny).
    One more pass here only guarantees it fits one sheet cell; on a 900 px picture that is instant."""
    small, _, _ = avo.shrink(base64.b64decode(b64))
    _photo_store()[pkey] = base64.b64decode(small)
    tz = avo.now().tzinfo
    try:
        t = datetime.fromtimestamp(float(taken_ms) / 1000, tz).replace(tzinfo=None)
    except (TypeError, ValueError, OSError):
        t = avo.now().replace(tzinfo=None)
    _photo_meta()[pkey] = (t, src, True)


def _photo_button(pkey: str, label: str, hint: str, btn_label: str = "") -> bool:
    """Camera button: opens the phone's BACK camera at once (a 'gallery' link under it). The photo is shrunk on
    the phone and saved here the moment it arrives; no window, no extra tap. True when a photo is held."""
    has = pkey in _photo_store()
    val = _cam(key=f"avcam_{pkey}", has=has, label=btn_label, pk=f"{st.session_state.get('av_me', '')}|{pkey}",
               default=None)
    seen = _mine().setdefault("seen", set())
    if isinstance(val, dict) and val.get("id") and val["id"] not in seen:
        seen.add(val["id"])
        if val.get("error"):
            st.error(f"{label}: could not read this photo. Take it again.")
        elif val.get("b64"):
            try:
                _keep(pkey, val["b64"], val.get("taken"), val.get("src", "camera"))
            except avo.AvoError as e:
                _err(e)
            else:
                st.rerun()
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

def _carry_draft(base: str, day: date, slot: str) -> None:
    """A draft belongs to the day + slot it was started in. When the clock moves to the next slot the draft goes
    with it (the photos keep their own times); from an earlier day it is cleared (12 Dec, user)."""
    owner = _mine().setdefault("draft_of", {})
    was = owner.get(base)
    if was and was[0] != str(day):
        for key, *_ in avo.FIELDS:
            _drop_photo(f"{base}:{key}")
            _mine()["vals"].pop(f"{base}:{key}", None)
        st.info("Yesterday's unsent draft was cleared.")
    elif was and was[1] != slot and any(f"{base}:{k}" in _photo_store() or f"{base}:{k}" in _mine()["vals"]
                                        for k, *_ in avo.FIELDS):
        st.info(f"The {was[1]} slot has closed. What you entered goes to the {slot} slot.")
    owner[base] = (str(day), slot)


def _log(user: User, dept: str, day: date, city: str, fac: str, chamber: str, slot: str) -> None:
    nonce = _mine()["nonce"]
    base = f"r:{fac}:{chamber}"           # one draft per chamber; the clock decides its day + slot at Submit
    _carry_draft(base, day, slot)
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
    st.caption(f"{day:%a %d %b} · {slot} slot · probe the fruit, don't cut it"
               + (" · draft kept until you submit (also after a refresh)" if kept else ""))
    if st.button("Submit reading" if not left else f"Submit · {left} photo{'s' if left > 1 else ''} left",
                 type="primary", width="stretch", disabled=bool(left), key=f"avl_go_{base}_{nonce}"):
        day, slot = avo.monitoring_day(), avo.nearest_slot()        # the clock at the moment of Submit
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
    """11 Dec (user-approved preview): one clean table across the card. Each slot: the value with its photo time
    under it and the photo next to it (tap = full screen); last row = captured time · by, or Missed."""
    by_slot = {s: (sub[sub["Time"] == s].iloc[-1] if (sub["Time"] == s).any() else None) for s in avo.SLOTS}
    ids = [r[p] for r in by_slot.values() if r is not None for *_, p in avo.FIELDS if str(r.get(p, "")).strip()]
    got = avo.photos(ids) if ids else {}
    head = "<tr><th></th>" + "".join(f"<th>{s}</th>" for s in avo.SLOTS) + "</tr>"
    body = ""
    for _, label, vcol, pcol in avo.FIELDS:
        short = label.replace(" temperature", " temp").replace("Pulp temp ", "Pulp ").split(" · ")[0]
        body += f"<tr><td class='l'>{common.esc(short)}</td>"
        for s, r in by_slot.items():
            if r is None or not str(r.get(vcol, "")).strip():
                body += "<td class='d'>—</td>"
                continue
            ph = got.get(str(r.get(pcol, ""))) or {}
            t = avo.nice_time(ph.get("Taken At"))
            old = avo.is_old(ph.get("Taken At"), ph.get("Uploaded At"))
            img = (f"<img tabindex='0' class='av-zoom{' av-oldimg' if old else ''}' alt='{common.esc(short)} {s}' "
                   f"src='data:image/jpeg;base64,{ph['Data']}'><span class='av-veil' tabindex='-1'></span>") if ph.get("Data") else ""
            body += (f"<td><div class='c'><div class='v'><b>{common.esc(r[vcol])}</b>"
                     + (f"<i>{t}</i>" if t else "") + f"</div>{img}</div></td>")
        body += "</tr>"
    cells = ""
    for s, r in by_slot.items():
        if r is not None:
            ok = avo.on_time(day, s, r["Logged At"])
            cells += (f"<td><span class='av-chip {'av-chg' if ok else 'av-cha'}'>{avo.nice_time(r['Logged At'])} · "
                      f"{common.esc(str(r['Logged By']).split('@')[0])}</span></td>")
        else:
            stt = avo.slot_state(day, s)
            cells += {"missed": "<td class='m'>Missed</td>", "open": "<td class='o'>Open</td>"}.get(stt, "<td class='d'>—</td>")
    body += f"<tr class='f'><td class='l'>Captured</td>{cells}</tr>"
    return (f"<div class='av-scroll'><table class='av-q2'><colgroup><col class='l'>{'<col>' * len(avo.SLOTS)}"
            f"</colgroup>{head}{body}</table></div>")


def _chip(text: str, cls: str, tick: bool = False) -> str:
    return f"<span class='av-chip {cls}'>{'✓ ' if tick else ''}{common.esc(text)}</span>"


def _quality(user: User, role: str, dept: str) -> None:
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avq")
    if not city:
        return
    df = avo.readings(day, city)
    xi, di, res = avo.inputs_for(day, city), avo.inputs_for(day, city, "dhanush"), avo.responses_for(day, city)
    pairs = _chambers_of(city, facs, ch)
    keys = [avo._key(f, c) for f, c in pairs]
    n_in = sum(1 for k in keys if k in xi or k in di)
    n_re = sum(1 for k in keys if k in res)
    common.html("<div class='av-tiles'>" + _tile("Chambers", str(len(pairs))) + _tile("With input", str(n_in))
                + _tile("Ops input", str(n_re)) + "</div>")
    for fac in facs:
        st.markdown(f"#### {fac}")
        for chamber in avo.chamber_names(city, fac, ch):
            k = avo._key(fac, chamber)
            sub = df[(df["Facility"] == fac) & (df["Chamber"] == chamber)] if not df.empty else df
            last = sub["Logged At"].max() if not sub.empty else ""
            x, d, r = xi.get(k), di.get(k), res.get(k)
            chips = (_chip(f"Last reading {avo.nice_time(last)}" if last else "No reading yet", "av-chn")
                     + (_chip("Xavier", "av-chg", True) if x else _chip("Xavier · waiting", "av-cha"))
                     + (_chip("Dhanush", "av-chg", True) if d else _chip("Dhanush · waiting", "av-cha"))
                     + (_chip("Ops", "av-chg", True) if r else _chip("Ops · open", "av-chn")))
            with st.container(border=True, key=f"avcard_{k.replace('|', '__').replace(' ', '_')}"):
                common.html(f"<div class='av-top'><b>{common.esc(chamber)}</b><div>{chips}</div></div>")
                common.html(_cells_table(day, sub))
                a, b, c = st.columns(3)
                with a:
                    _note_box(user, "xavier", "Xavier's input", day, city, fac, chamber, x, dept)
                with b:
                    _note_box(user, "dhanush", "Dhanush's input", day, city, fac, chamber, d, dept)
                with c:
                    _note_box(user, "ops", "Ops input", day, city, fac, chamber, r, dept)


DOT = {"xavier": "#378ADD", "dhanush": "#7F77DD", "ops": "#1D9E75"}


def _note_box(user: User, kind: str, title: str, day: date, city: str, fac: str, chamber: str, row, dept: str) -> None:
    """One of the three cards under a chamber's table (11 Dec 1 PM, user-approved preview): white rounded card, a
    coloured dot + title, date · time on the right (only ops names who), the text, then a soft grey field with a small
    tick / send icon. Ops input is open any time; Action output follows it under a thin line."""
    k = avo._key(fac, chamber).replace("|", "__").replace(" ", "_")
    if kind == "ops":
        text, at = (row["Note"], row["Responded At"]) if row else ("", "")
        meta = (f"{avo.nice_stamp(at)} · {common.esc(str(row['Responded By']).split('@')[0])}" if row else "Open")
        may = avo.can_give(user, "ops", city, fac)
    else:
        text, at = (row["Input"], row["Given At"]) if row else ("", "")
        meta = avo.nice_stamp(at) if row else "Waiting"
        may = avo.can_give(user, kind)
    with st.container(key=f"avbox_{kind}_{k}"):
        common.html(f"<div class='av-bh'><span class='t'><i style='background:{DOT[kind]}'></i>{title}</span>"
                    f"<span>{meta}</span></div>" + (f"<div class='av-bt'>{common.esc(text)}</div>" if text else ""))
        if not may:
            if kind == "dhanush" and not avo.dhanush_emails():
                common.html("<div class='av-be'>Set Dhanush's e-mail on Access to enable.</div>")
            elif kind == "ops":
                common.html("<div class='av-be'>Only the ops team of this city can type here.</div>")
            else:
                common.html(f"<div class='av-be'>Only {title.split(chr(39))[0]} can type here.</div>")
        else:
            ph = ("Change input" if row else "Add input") if kind != "ops" else ("Update" if row else "Add input")
            _entry(kind, "send" if kind == "ops" else "check", ph, f"{kind}_{day}_{k}", title,
                   lambda v: (avo.save_response(day, city, fac, chamber, v, user.email, dept) if kind == "ops"
                              else avo.save_input(day, city, fac, chamber, v, user.email, kind)), chamber)
        if kind == "ops" and row:
            act = str(row.get("Action", "") or "")
            meta2 = avo.nice_stamp(row.get("Action At", "")) if act else "After ops input"
            common.html(f"<div class='av-sep'></div><div class='av-bh'><span class='t s'>Action output</span>"
                        f"<span>{meta2}</span></div>" + (f"<div class='av-bt'>{common.esc(act)}</div>" if act else ""))
            if may:
                _entry("act", "check", "Change" if act else "What was done", f"act_{day}_{k}", "Action output",
                       lambda v: avo.save_action(day, city, fac, chamber, v, user.email), chamber)


def _entry(kind: str, icon: str, placeholder: str, key: str, title: str, save, chamber: str) -> None:
    """A soft grey field with a small icon button inside its right end."""
    n = st.session_state.get(f"avnb_n_{key}", 0)      # a new field after each save (it opens empty)
    with st.container(key=f"avfld_{key}"):
        p, q = st.columns([1, 0.0001], vertical_alignment="center", gap=None)
        with p:
            new = st.text_input(title, key=f"avnb_{key}_{n}", label_visibility="collapsed", placeholder=placeholder)
        with q:
            go = st.button("", key=f"avnbs_{key}", icon=":material/send:" if icon == "send" else ":material/check:",
                           type="tertiary", help=None)
    if go:
        try:
            save(new)
        except avo.AvoError as e:
            _err(e)
        else:
            st.session_state[f"avnb_n_{key}"] = n + 1
            common.flash("success", f"{title} saved · {chamber}")
            st.rerun()


# ------------------------------------------------------------------ Consolidated summary (manager)

EDIT_COLS = {"Xavier's input": "xavier", "Dhanush's input": "dhanush", "Ops input": "ops", "Action output": "act"}


def _summary(user: User) -> None:
    """12 Dec (user-approved preview): an Excel-like grid. Click a cell, type, press Enter: it is saved with its
    date · time stamp. Each person types only in their own columns (avo.can_give); the rest is grey."""
    ch = avo.chambers()
    day, city, facs = _filters(user, ch, "avm", facility=False)
    if not city:
        return
    sm = avo.summary(day, city, ch)
    sm = sm[sm["Facility"].isin(facs)].reset_index(drop=True)
    cols = []
    for c, sc in avo.STAMP_COLS.items():
        cols += [c, sc]
    view = sm[["Facility", "Chamber"] + cols].copy()
    for sc in avo.STAMP_COLS.values():            # the date is the one picked above: show the time (· who)
        view[sc] = view[sc].astype(str).str.replace(r"^\d{1,2} \w{3} · ", "", regex=True)
    today = day == avo.monitoring_day()           # earlier days are read only (12 Dec, user)
    mine = {c: today and avo.can_give(user, k, city) for c, k in EDIT_COLS.items()}
    cfg = {"Facility": st.column_config.TextColumn("Facility", width="small", disabled=True),
           "Chamber": st.column_config.TextColumn("Chamber", width="small", disabled=True)}
    for c, sc in avo.STAMP_COLS.items():
        cfg[c] = st.column_config.TextColumn(c, width="medium", disabled=not mine[c], max_chars=500)
        cfg[sc] = st.column_config.TextColumn("at", width="small", disabled=True)
    key = f"avsum_{day}_{city}_{st.session_state.get('avsum_n', 0)}"
    st.data_editor(view, column_config=cfg, hide_index=True, num_rows="fixed", width="stretch", key=key,
                   on_change=_summary_saved, args=(user, key, view, day, city))
    yours = [c for c, ok in mine.items() if ok]
    st.caption(("You can type in: " + ", ".join(yours) + ". Click a cell, type, press Enter."
                if yours else "Read only for you.")
               + ("" if today else " · An earlier day is read only."))


def _summary_saved(user: User, key: str, view, day: date, city: str) -> None:
    """Save every changed cell of the grid (Enter in a cell), each with its own stamp."""
    edits = (st.session_state.get(key) or {}).get("edited_rows", {})
    done, errs = 0, []
    for i, change in edits.items():
        r = view.iloc[int(i)]
        for c, v in change.items():
            kind = EDIT_COLS.get(c)
            text = " ".join(str(v or "").split())
            if not kind or text == " ".join(str(r[c] or "").split()):
                continue
            if day != avo.monitoring_day() or not avo.can_give(user, kind, city, r["Facility"]):
                errs.append(f"{r['Chamber']}: you can't type in {c}.")
                continue
            try:
                if kind == "ops":
                    avo.save_response(day, city, r["Facility"], r["Chamber"], text, user.email, avo.department_of(user))
                elif kind == "act":
                    avo.save_action(day, city, r["Facility"], r["Chamber"], text, user.email)
                else:
                    avo.save_input(day, city, r["Facility"], r["Chamber"], text, user.email, kind)
                done += 1
            except avo.AvoError as e:
                errs.append(f"{r['Chamber']} · {c}: {e}")
    st.session_state["avsum_n"] = st.session_state.get("avsum_n", 0) + 1     # fresh grid from the sheet
    if errs:
        common.flash("error", " ".join(errs))
    elif done:
        common.flash("success", f"Saved · {done} entr{'y' if done == 1 else 'ies'}")


# ------------------------------------------------------------------ Sunday

def _sunday(user: User, dept: str, city: str, fac: str, day: date) -> None:
    ch = avo.chambers()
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


def _esc_closes_photo() -> None:
    """11 Dec (user): Esc closes a full-screen photo (the zoom is the photo's :focus, so Esc takes the focus off)."""
    components.html("<script>const d = window.parent.document;"      # replaced each run: an old frame's listener dies
                    "if (d.avEsc) d.removeEventListener('keydown', d.avEsc, true);"
                    "d.avEsc = e => { const a = d.activeElement; if (e.key === 'Escape' && a && a.classList && "
                    "a.classList.contains('av-zoom')) { a.blur(); e.stopPropagation(); } };"
                    "d.addEventListener('keydown', d.avEsc, true);</script>", height=0)


def _top(user: User, title: str, admin_only: bool = False, picker: bool = True):
    """Page top: title, who, the sheet box, 'Working for' for PTP + PHD people. None = no access."""
    common.show_flash()
    if not avo.can_open(user) or (admin_only and not avo.is_admin(user)):
        st.error("You do not have access to this page.")
        return None
    common.html(CSS)
    _esc_closes_photo()
    st.session_state["av_me"] = avo._k(user.email)
    role, depts = avo.role_of(user), avo.departments_of(user)
    common.html(f"<div class='av-h'>{common.esc(title)}</div><div class='av-sub'>{common.esc(user.label)} · {role} · "
                f"{' + '.join(depts)}</div>")
    problem = avo.connection_problem()
    if problem:
        _setup_box(problem)
    dept = depts[0]
    if len(depts) > 1 and not admin_only and picker:   # PTP + PHD: the department this entry is for
        dept = st.segmented_control("Working for", depts, default=depts[0], key="av_dept") or depts[0]
    return role, dept


def render_log(user: User) -> None:
    """Log inputs (11 Dec, user-approved preview): row 1 Working for + Readings / Sunday change; row 2 Date + City;
    row 3 Facility + Chamber + Time slot (Sunday change: Facility + Sunday)."""
    top = _top(user, "Log inputs", picker=False)
    if not top:
        return
    depts = avo.departments_of(user)
    dept = depts[0]
    with st.container(key="avtwo_avl_r1"):
        cols = st.columns([1, 1.6] if len(depts) > 1 else [1])
        if len(depts) > 1:
            with cols[0]:
                dept = st.segmented_control("Working for", depts, default=depts[0], key="av_dept") or depts[0]
        with cols[-1]:
            part = st.segmented_control("Log", ["Readings", "Sunday change"], default="Readings", key="avl_part",
                                        label_visibility="hidden" if len(depts) > 1 else "collapsed") or "Readings"
    ch = avo.chambers()
    places = _places(user, ch)
    if not places:
        st.info("No warehouse is set up for you yet. Ask a Creator (Chambers / Avo Access).")
        return
    md = avo.monitoring_day()
    with st.container(key="avtwo_avl_r2"):
        a, b = st.columns(2)
        with a:                       # 12 Dec (user): today only, set by the clock
            day = md
            st.text_input("Date", f"{md:%a %d %b %Y}", disabled=True, key=f"avl_day_{md}")
        with b:
            city = _pick("City", list(dict.fromkeys(c for c, _ in places)), "avl_city")
    facs = [f for c, f in places if c == city]
    with st.container(key="avtwo_avl_r3"):
        cols = st.columns(3 if part == "Readings" else 2)
        with cols[0]:
            fac = _pick("Facility", facs, f"avl_fac_{city}")
        if part == "Readings":
            with cols[1]:
                chamber = _pick("Chamber", avo.chamber_names(city, fac, ch) if fac else [], f"avl_ch_{city}_{fac}")
            with cols[2]:                 # 12 Dec (user): the slot is set by the clock, never picked
                slot = avo.nearest_slot()
                st.text_input("Time slot", slot, disabled=True, key=f"avl_slot_{md}_{slot}")
        else:
            sun = avo.last_sunday()
            with cols[1]:
                sday = st.selectbox("Sunday", [sun, sun - timedelta(days=7)],
                                    format_func=lambda d: d.strftime("%a %d %b"), key="avs_day")
    if not fac:
        return
    with st.container(key="avpage"):
        try:
            if part == "Readings":
                if not chamber:
                    st.info("No chamber in this facility yet (Chambers).")
                else:
                    _log(user, dept, day, city, fac, chamber, slot)
            else:
                _sunday(user, dept, city, fac, sday)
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
    if not _top(user, "Summary", picker=False):
        return
    try:
        _summary(user)
    except avo.AvoError as e:
        _err(e)


def render(user: User) -> None:          # old address /avo-monitoring = Log inputs
    render_log(user)


def avo_pages(user: User) -> list:
    """The Avo pages in the side menu (11 Dec, user): Log inputs, Quality view and Summary for everyone with Avo
    access; Access for Creators, Owners and Avo Owners."""
    out = [st.Page(lambda: render_log(user), title="Log inputs", icon="📝", url_path="avo-monitoring"),
           st.Page(lambda: render_quality(user), title="Quality view", icon="🔎", url_path="avo-quality"),
           st.Page(lambda: render_summary(user), title="Summary", icon="📋", url_path="avo-summary")]
    if avo.is_admin(user):
        out.append(st.Page(lambda: render_access(user), title="Access", icon="🔐", url_path="avo-access"))
    return out


AVO_PATHS = ("avo-monitoring", "avo-quality", "avo-summary", "avo-access")


def render_no_access() -> None:
    """11 Dec (user): an Avo address opened by someone without Avo access."""
    common.html("<div style='max-width:460px;margin:12vh auto 0;text-align:center;border:1px solid #DADCE0;"
                "border-radius:14px;padding:28px 22px;background:#fff'><div style='font-size:30px'>🔒</div>"
                "<div style='font-size:17px;font-weight:600;margin-top:6px'>You don't have access to Avo Monitoring"
                "</div><div style='font-size:13.5px;color:#5f6368;margin-top:6px'>Ask a Creator to add your e-mail "
                "on Avo Monitoring → Access.</div></div>")


# ------------------------------------------------------------------ Avo Access page (Creators)

def _who_gives(user: User) -> None:
    """Creators only (11 Dec): the logins that type Xavier's / Dhanush's input."""
    with st.container(border=True):
        st.markdown("**Who gives the inputs** · only these logins can type them on Quality view (Creators both; "
                    "Owners neither)")
        for kind, label in (("xavier", "Xavier's"), ("dhanush", "Dhanush's")):
            cur = avo.xavier_emails() if kind == "xavier" else avo.dhanush_emails()
            a, b = st.columns([4, 1], vertical_alignment="bottom")
            with a:
                val = st.text_input(f"{label} e-mail", value=", ".join(cur), key=f"avx_{kind[:2]}",
                                    placeholder="name@ninjacart.com (several: comma between)")
            with b:
                go = st.button("Save", key=f"avx_{kind[:2]}_go", width="stretch")
            if go:
                parts = [e.strip().lower() for e in val.replace(";", ",").split(",") if e.strip()]
                if any("@" not in e for e in parts):
                    st.error("Type a full e-mail.")
                else:
                    try:
                        avo.set_setting(f"{kind}_emails", ", ".join(parts), user.email)
                    except avo.AvoError as e:
                        _err(e)
                    else:
                        common.flash("success", f"{label} e-mail saved.")
                        st.rerun()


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
    creator = avo.is_creator(user)
    if not creator:   # 11 Dec (user): Xavier and Dhanush are shown and changed only to Creators
        df = df[df["Email"].map(lambda e_: avo.may_change(user, e_))]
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
        if go and not avo.may_change(user, old.get("Email", "") if old else email):
            st.error("Only a Creator can change this person.")
            go = False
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

    if creator:
        _who_gives(user)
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


# 11 Dec: the side menu's look also where the app's own theme has no such classes (the live app)
SB_CSS = """<style>
.gl-brand{display:flex;align-items:center;gap:10px;font-size:19px;font-weight:700;margin-bottom:.6rem}
.gl-brand i{width:32px;height:32px;border-radius:30%;background:var(--gl-p,#e8f0fe);display:flex;align-items:center;
  justify-content:center;font-style:normal;font-size:16px}
.gl-me{display:flex;align-items:center;gap:10px;border-top:1px solid var(--gl-line,#e3e3e3);padding-top:12px;
  margin-bottom:.6rem}
.gl-me b{font-weight:600}.gl-me span.r{display:block;font-size:12.5px;color:var(--gl-ov,#5f6368)}
.gl-av{flex:0 0 36px;width:36px;height:36px;border-radius:50%;background:#d3e3fd;color:#041e49;display:inline-flex;
  align-items:center;justify-content:center;font-weight:600}
</style>"""


def sidebar(user: User) -> None:
    """Side menu for an Avo-only sign-in: name, department, Refresh, Sign out."""
    with st.sidebar:
        common.html(SB_CSS + "<div class='gl-brand'><i>🥑</i>Avo Monitoring</div>")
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
