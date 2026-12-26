"""The "All dates" pill with its calendar (Upload PO, All indents, Production sheet, Batching sheet; "Pick a date" on
the Hourly tracker; 22 Dec, user). One click opens the calendar under the pill; a day or "Show all dates" is sent back
as a trigger. `bar` = drawn as the last segment of a dark date bar. Not isolated, so the app's own pill CSS applies."""
from __future__ import annotations

import re

import streamlit as st

ALL = "All dates"

_CSS = """
.dp-wrap { position:relative; display:flex; width:fit-content; }
.dp-wrap > button { display:inline-flex; align-items:center; gap:.4rem; cursor:pointer; font-family:inherit;
  font-size:.875rem; line-height:1.6; box-sizing:border-box; height:2.3rem; }
.dp-wrap > button.dp-seg { height:auto; }
/* the date bar (Production / Batching sheet): one dark box around the days and the calendar segment */
[class*="st-key-"][class*="_datebar"] { background:#1f2328; border-radius:12px; padding:4px; gap:2px !important;
  width:fit-content !important; max-width:100%; box-shadow:0 2px 8px rgba(15,23,42,.2); }
[class*="st-key-"][class*="_datebar"] [role="radiogroup"] { background:transparent !important; padding:0 !important;
  box-shadow:none !important; border-radius:0 !important; }
.dp-grid button.dp-has { position:relative; }
.dp-grid button.dp-has::after { content:""; position:absolute; left:50%; bottom:2px; width:4px; height:4px;
  margin-left:-2px; border-radius:50%; background:#1c6e49; }
.dp-grid button.dp-has.dp-on::after { background:#fff; }
.dp-grid button.dp-has.dp-today { text-decoration:none; font-weight:700; }
.dp-wrap > button svg { width:.95em; height:.95em; }
.dp-cal { position:absolute; top:calc(100% + 6px); left:0; z-index:1000; width:268px; box-sizing:border-box;
  padding:10px 12px 12px; background:#fff; color:#1f2a25; border-radius:10px; box-shadow:0 4px 18px rgba(0,0,0,.2);
  font-size:14px; }
.dp-cal[hidden] { display:none; }
.dp-cal button { font:inherit; color:inherit; background:none; border:0; cursor:pointer; border-radius:7px; }
.dp-cal button:hover { background:#e4eee8; }
.dp-cal button:focus-visible { outline:2px solid #1c6e49; }
.dp-head { display:flex; align-items:center; gap:4px; margin-bottom:6px; }
.dp-head .dp-nav { width:32px; height:32px; font-size:17px; }
.dp-head select { font:inherit; font-weight:600; color:inherit; background:#fff; border:0; cursor:pointer; padding:4px 0; }
.dp-head .dp-mid { flex:1; display:flex; justify-content:center; gap:6px; }
.dp-grid { display:grid; grid-template-columns:repeat(7,1fr); text-align:center; row-gap:2px; }
.dp-grid span { font-weight:600; padding:5px 0; }
.dp-grid button { height:32px; padding:0; }
.dp-grid .dp-out { color:#9aa5a0; }
.dp-grid .dp-today { text-decoration:underline; text-decoration-color:#1c6e49; text-decoration-thickness:2px;
  text-underline-offset:4px; }
.dp-grid .dp-on, .dp-grid .dp-on:hover { background:#1c6e49; color:#fff; font-weight:600; }
.dp-cal .dp-all { width:100%; margin-top:8px; height:34px; border:1px solid #c9d5ce; font-weight:600; }
.dp-cal .dp-all.dp-on { background:#1c6e49; color:#fff; border-color:#1c6e49; }
"""

_JS = r"""
const MON = ["January","February","March","April","May","June","July","August","September","October","November","December"];
const DAY = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];
const pad = n => String(n).padStart(2, "0");
const iso = d => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
const day = s => { const p = s.split("-").map(Number); return new Date(p[0], p[1] - 1, p[2]); };
const ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">' +
  '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>';
export default function (c) {
  const { data, parentElement: root, setTriggerValue } = c;
  const pill = root.querySelector(".dp-pill"), cal = root.querySelector(".dp-cal"), wrap = root.querySelector(".dp-wrap");
  const far = data.far || "", isDay = /^\d{4}-/.test(far);
  const chosen = isDay ? far : (data.near || "");
  const marks = data.marks || null, bar = !!data.bar;
  pill.setAttribute("data-variant", bar ? "segmented_control" : "pills");
  pill.className = "dp-pill" + (bar ? " dp-seg" : "");
  let text = data.every ? "All dates" : "Pick a date";
  if (isDay) { const d = day(far); text = DAY[d.getDay()] + " " + pad(d.getDate()) + " " + MON[d.getMonth()].slice(0, 3) +
    (far.slice(0, 4) === data.today.slice(0, 4) ? "" : " " + far.slice(0, 4)) +
    (bar && marks ? " (" + (marks[far] || 0) + ")" : ""); }
  pill.innerHTML = "<span></span>" + ICON;
  pill.firstChild.textContent = text;
  pill.setAttribute("aria-checked", far ? "true" : "false");
  let at = day(chosen || data.today); at.setDate(1);
  const send = v => { shut(); setTriggerValue("pick", v); };
  const mk = (cls, txt, fn, lab) => { const b = document.createElement("button"); b.type = "button"; b.className = cls;
    b.textContent = txt; b.onclick = fn; if (lab) b.setAttribute("aria-label", lab); return b; };
  function draw() {
    cal.textContent = "";
    const head = document.createElement("div"); head.className = "dp-head";
    const mid = document.createElement("div"); mid.className = "dp-mid";
    const m = document.createElement("select"), y = document.createElement("select");
    m.setAttribute("aria-label", "Month"); y.setAttribute("aria-label", "Year");
    MON.forEach((n, i) => m.add(new Option(n, i, false, i === at.getMonth())));
    const y0 = Number(data.today.slice(0, 4));
    for (let k = Math.min(y0 - 2, at.getFullYear()); k <= Math.max(y0 + 1, at.getFullYear()); k++)
      y.add(new Option(k, k, false, k === at.getFullYear()));
    m.onchange = () => { at.setMonth(Number(m.value)); draw(); };
    y.onchange = () => { at.setFullYear(Number(y.value)); draw(); };
    mid.append(m, y);
    head.append(mk("dp-nav", "\u2190", () => { at.setMonth(at.getMonth() - 1); draw(); }, "Previous month"), mid,
                mk("dp-nav", "\u2192", () => { at.setMonth(at.getMonth() + 1); draw(); }, "Next month"));
    const g = document.createElement("div"); g.className = "dp-grid";
    "SMTWTFS".split("").forEach(x => { const s = document.createElement("span"); s.textContent = x; g.append(s); });
    const d = new Date(at); d.setDate(1 - at.getDay());
    do {
      for (let i = 0; i < 7; i++) {
        const v = iso(d);
        const n = marks ? marks[v] || 0 : 0;
        const b = mk((n ? "dp-has " : "") + (d.getMonth() !== at.getMonth() ? "dp-out " : "") + (v === data.today ? "dp-today " : "") +
                    (v === chosen ? "dp-on" : ""), d.getDate(), () => send(v), v);
        if (n) b.title = n + (n === 1 ? " indent" : " indents");
        g.append(b);
        d.setDate(d.getDate() + 1);
      }
    } while (d.getMonth() === at.getMonth());
    cal.append(head, g);
    if (data.every) cal.append(mk("dp-all" + (far && !isDay ? " dp-on" : ""), "Show all dates", () => send("All dates")));
  }
  function place() {
    cal.style.left = "0px";
    const r = cal.getBoundingClientRect(), over = r.right - (document.documentElement.clientWidth - 8);
    if (over > 0) cal.style.left = -Math.min(over, r.left - 8) + "px";
  }
  function shut() { cal.hidden = true; pill.setAttribute("aria-expanded", "false"); }
  pill.onclick = () => { if (!cal.hidden) { shut(); return; }
    draw(); cal.hidden = false; pill.setAttribute("aria-expanded", "true"); place(); };
  const out = e => { if (!e.composedPath().includes(wrap)) shut(); };
  const esc = e => { if (e.key === "Escape" && !cal.hidden) { shut(); pill.focus(); } };
  document.addEventListener("pointerdown", out); document.addEventListener("keydown", esc);
  return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", esc); };
}
"""

_HTML = """<div class="dp-wrap"><button type="button" class="dp-pill" data-variant="pills" aria-haspopup="true"
aria-expanded="false"></button><div class="dp-cal" role="group" aria-label="Pick a delivery date" hidden></div></div>"""

_pill = st.components.v2.component("mt_date_pill", html=_HTML, css=_CSS, js=_JS, isolate_styles=False)


def picked(result) -> str:
    """The day (ISO) or ALL sent by the pill; anything else is ignored."""
    v = str((result or {}).get("pick") or "")
    return v if v == ALL or re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else ""


def render(key: str, far: str | None, near: str, today: str, on_pick, *, bar: bool = False, every: bool = True,
           marks: dict | None = None) -> None:
    """`every` = "Show all dates" is offered; `marks` = {day: indents}, a dot under those days."""
    _pill(key=key, data={"far": far or "", "near": near, "today": today, "bar": bar, "every": every, "marks": marks},
          on_pick_change=on_pick, width="content")
