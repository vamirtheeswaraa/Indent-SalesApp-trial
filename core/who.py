"""24 Dec (user): who created an indent, who last edited it, who uploaded its PO and who last changed a PO,
each with a date and time, kept on the indent's own rows in Indent_Lines and shown wherever the indent is.

Rules (user 24 Dec):
- Created = the person who first submitted the indent.
- Edited = only a real change to the indent: items added / removed (qty 0) / qty, price or remark changed, or the
  delivery date moved (versions noted "Edited by" / "Date moved by"). A PO upload, End of POs, a PO removed, a lock
  or a delete is NOT an edit.
- PO uploaded = the latest PO added (any kind except the End-of-POs mark; a PO later removed still counts as an
  upload that happened). The count shown is the POs that still count.
- PO edited = the latest PO replaced, removed or corrected (Change_Log po_removed / po_corrected).

Stored in Indent_Lines columns `COLS` (names, not e-mails; the e-mail stays in submitted_by). The latest version's
rows always hold the current answer: a new version is written with it (`for_version`), and a PO action that writes
no new version updates the latest version's rows in place (`touch`). Older versions keep what was true then.
Everything here can be worked out again from the history already in the sheet (`events`), which is also how old
rows are filled once (`backfill`) and how the screens read it (`current`).
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core.schema import ACCESS, CHANGE_LOG, INDENT_LINES, PO_END, PO_FREEZE, PO_REMOVED

LABELS = [("Created by", "created_by"), ("Created at", "created_at"), ("Last edited by", "edited_by"),
          ("Last edited at", "edited_at"), ("PO uploaded by", "po_by"), ("PO uploaded at", "po_at"),
          ("PO edited by", "po_edited_by"), ("PO edited at", "po_edited_at")]
COLS = ["created_by", "created_at", "edited_by", "edited_at", "po_by", "po_at", "po_edited_by", "po_edited_at"]
EDIT_ACTIONS = ("Edited by", "Date moved by")
PO_CHANGES = ("po_removed", "po_corrected")
KNOWN = {"vamirtheeswaraa@ninjacart.com": "Vamirtheeswaraa"}   # sign-ins with no name in Access (24 Dec)


def _s(v) -> str:
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in ("nan", "none", "nat") else s


# ------------------------------------------------------------------ names and times

@st.cache_data(ttl=300, show_spinner=False)
def _access_names() -> dict[str, str]:
    from core.sheets import get_backend
    try:
        df = get_backend().read(ACCESS)
    except Exception:  # noqa: BLE001 - names are a nicety; e-mails still work
        return {}
    if df is None or df.empty or "Email" not in df.columns:
        return {}
    return {_s(e).lower(): _s(n) for e, n in zip(df["Email"], df.get("Name", "")) if _s(e) and _s(n)}


def name_of(email: str, names: dict | None = None) -> str:
    e = _s(email)
    if not e:
        return ""
    if "@" not in e:
        return e                       # already a name
    names = _access_names() if names is None else names
    got = names.get(e.lower()) or KNOWN.get(e.lower())
    return got or e.split("@")[0].replace("_", " ").replace(".", " ").title()


def stamp(iso: str) -> str:
    """Stored form: '2026-12-24 10:01' (IST, sorts and reads well)."""
    s = _s(iso)
    if not s:
        return ""
    try:
        return datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return s[:16].replace("T", " ")


def nice(stored: str) -> str:
    """Screen form: '24 Dec, 10:01 AM'."""
    s = _s(stored)
    if not s:
        return ""
    try:
        d = datetime.fromisoformat(s.replace(" ", "T")[:16])
    except ValueError:
        return s
    return f"{d.day} {d:%b}, {d:%I:%M %p}".replace(", 0", ", ")


# ------------------------------------------------------------------ working it out from the history

def _po_events(po: pd.DataFrame | None) -> dict[str, list[tuple[str, str, bool]]]:
    """indent -> [(confirmed_at, by, still counts)] for every PO upload (End-of-POs marks left out)."""
    out: dict[str, list] = {}
    if po is None or po.empty or "indent_id" not in po.columns:
        return out
    for r in po.to_dict("records"):
        kind = _s(r.get("kind")).lower()
        if kind == PO_END or not _s(r.get("confirmed_at")):
            continue
        out.setdefault(_s(r.get("indent_id")), []).append(
            (_s(r.get("confirmed_at")), _s(r.get("confirmed_by")), kind != PO_REMOVED))
    for v in out.values():
        v.sort()
    return out


def _po_changes(cl: pd.DataFrame | None) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list] = {}
    if cl is None or cl.empty or "change_type" not in cl.columns:
        return out
    hit = cl[cl["change_type"].astype(str).str.strip().isin(PO_CHANGES)]
    for r in hit.to_dict("records"):
        out.setdefault(_s(r.get("indent_id")), []).append((_s(r.get("changed_at")), _s(r.get("changed_by"))))
    for v in out.values():
        v.sort()
    return out


def _versions(lines: pd.DataFrame, indent_id: str | None = None) -> dict[str, list[dict]]:
    """indent -> one dict per version (version, submitted_at, submitted_by, change_note), oldest first."""
    if lines is None or lines.empty:
        return {}
    df = lines if indent_id is None else lines[lines["indent_id"].astype(str) == str(indent_id)]
    if df.empty:
        return {}
    cols = [c for c in ("indent_id", "version", "submitted_at", "submitted_by", "change_note") if c in df.columns]
    first = df[cols].copy()
    first["_v"] = pd.to_numeric(first["version"], errors="coerce").fillna(0).astype(int)
    first = first.drop_duplicates(["indent_id", "_v"]).sort_values(["indent_id", "_v"])
    out: dict[str, list] = {}
    for r in first.to_dict("records"):
        out.setdefault(_s(r["indent_id"]), []).append(r)
    return out


def _values(vers: list[dict], upto: int | None, pos: list, changes: list, names: dict,
            cap_time: str | None) -> dict:
    """The 8 values as true at version `upto` (None = now). `cap_time`: only PO events up to then."""
    rows = vers if upto is None else [v for v in vers if v["_v"] <= upto]
    if not rows:
        return {c: "" for c in COLS}
    c0 = rows[0]
    out = {"created_by": name_of(c0.get("submitted_by"), names), "created_at": stamp(c0.get("submitted_at"))}
    ed = [v for v in rows[1:] if _s(v.get("change_note")).startswith(EDIT_ACTIONS)]
    out["edited_by"] = name_of(ed[-1]["submitted_by"], names) if ed else ""
    out["edited_at"] = stamp(ed[-1]["submitted_at"]) if ed else ""
    cap = cap_time or ""
    p = [x for x in pos if not cap or x[0] <= cap]
    out["po_by"] = name_of(p[-1][1], names) if p else ""
    out["po_at"] = stamp(p[-1][0]) if p else ""
    c = [x for x in changes if not cap or x[0] <= cap]
    out["po_edited_by"] = name_of(c[-1][1], names) if c else ""
    out["po_edited_at"] = stamp(c[-1][0]) if c else ""
    return out


def current(lines: pd.DataFrame, po: pd.DataFrame | None, cl: pd.DataFrame | None,
            names: dict | None = None) -> dict[str, dict]:
    """indent -> the 8 values now, plus 'pos' (POs that still count). For the screens."""
    names = _access_names() if names is None else names
    pe, ch = _po_events(po), _po_changes(cl)
    out = {}
    for iid, vers in _versions(lines).items():
        d = _values(vers, None, pe.get(iid, []), ch.get(iid, []), names, None)
        d["pos"] = sum(1 for x in pe.get(iid, []) if x[2])
        out[iid] = d
    return out


def for_rows(lines: pd.DataFrame, po: pd.DataFrame | None, cl: pd.DataFrame | None,
             names: dict | None = None) -> pd.DataFrame:
    """The 8 values for every row of `lines` (each version as it was when written; the latest version of each
    indent as it is now). Same index as `lines`."""
    names = _access_names() if names is None else names
    pe, ch = _po_events(po), _po_changes(cl)
    vers = _versions(lines)
    latest = {iid: v[-1]["_v"] for iid, v in vers.items()}
    cache: dict[tuple, dict] = {}
    recs = []
    vnum = pd.to_numeric(lines["version"], errors="coerce").fillna(0).astype(int)
    for iid, v in zip(lines["indent_id"].astype(str).str.strip(), vnum):
        key = (iid, int(v))
        if key not in cache:
            vv = vers.get(iid, [])
            at = next((x["submitted_at"] for x in vv if x["_v"] == v), "")
            is_last = latest.get(iid) == v
            cache[key] = _values(vv, int(v), pe.get(iid, []), ch.get(iid, []), names, None if is_last else _s(at))
        recs.append(cache[key])
    return pd.DataFrame(recs, index=lines.index, columns=COLS)


# ------------------------------------------------------------------ writing

def _prep(df: pd.DataFrame) -> pd.DataFrame:
    df = df[df["indent_id"].astype(str).str.strip() != ""].copy()
    df["version"] = pd.to_numeric(df["version"], errors="coerce").fillna(0).astype(int)
    return df


def for_version(lines: pd.DataFrame, indent_id: str, user: str, at_iso: str, *, created: bool = False,
                edited: bool = False, po: pd.DataFrame | None = None, cl: pd.DataFrame | None = None) -> dict:
    """The 8 values for a version about to be written by `user` at `at_iso`."""
    if created:
        return {**{c: "" for c in COLS}, "created_by": name_of(user), "created_at": stamp(at_iso)}
    if po is None or cl is None:
        from core import indents
        try:
            po = indents._cached_tab(PO_FREEZE) if po is None else po
            cl = indents._cached_tab(CHANGE_LOG) if cl is None else cl
        except Exception:  # noqa: BLE001 - never block a save for this
            pass
    names = _access_names()
    vers = _versions(lines, indent_id).get(str(indent_id), [])
    d = _values(vers, None, _po_events(po).get(str(indent_id), []), _po_changes(cl).get(str(indent_id), []),
                names, None)
    if edited:
        d["edited_by"], d["edited_at"] = name_of(user, names), stamp(at_iso)
    return d


def touch(backend, indent_id: str) -> None:
    """After a PO action that wrote no new version: put the current values on the latest version's rows."""
    try:
        lines = _prep(backend.read(INDENT_LINES))
        mine = lines[lines["indent_id"].astype(str) == str(indent_id)]
        if mine.empty:
            return
        last = mine["version"].max()
        rows = mine[mine["version"] == last]
        d = for_version(lines, indent_id, "", "", po=backend.read(PO_FREEZE), cl=backend.read(CHANGE_LOG))
        backend.update_rows(INDENT_LINES, [int(r) for r in rows["_row"]], d)
    except Exception as exc:  # noqa: BLE001 - the PO itself is saved; never fail it over this
        print(f"[who] touch {indent_id} failed: {exc}")


def touch_soon(backend, indent_id: str) -> None:
    """`touch` in the background on Google (the user never waits for it); at once on the local test backend."""
    if type(backend).__name__ != "GoogleBackend":
        touch(backend, indent_id)
        return
    import threading
    threading.Thread(target=touch, args=(backend, indent_id), name=f"who-{indent_id}", daemon=True).start()


def backfill(backend, since: str = "", dry_run: bool = False) -> dict:
    """Fill COLS on the rows of indents with a delivery date on/after `since` ('YYYY-MM-DD'; '' = every
    indent). Other rows keep what they have. One block write. Returns counts."""
    lines = _prep(backend.read(INDENT_LINES))
    po, cl = backend.read(PO_FREEZE), backend.read(CHANGE_LOG)
    if lines.empty:
        return {"rows": 0}
    vals = for_rows(lines, po, cl)
    want = lines["delivery_date"].astype(str).str[:10] >= since if since else pd.Series(True, index=lines.index)
    ids = set(lines.loc[want, "indent_id"].astype(str))
    target = lines["indent_id"].astype(str).isin(ids)
    if not target.any():
        return {"rows": 0, "indents": 0}
    rows = lines.loc[target, "_row"].astype(int)
    first, last = int(rows.min()), int(rows.max())
    block = lines[(lines["_row"] >= first) & (lines["_row"] <= last)].sort_values("_row")
    if len(block) != last - first + 1:
        raise RuntimeError("Indent_Lines has rows the app could not read in that range; nothing written.")
    out = []
    for i, r in block.iterrows():
        if target.loc[i]:
            out.append([vals.loc[i, c] for c in COLS])
        else:
            out.append([_s(r.get(c, "")) for c in COLS])
    if not dry_run:
        backend.write_block(INDENT_LINES, first, COLS, out)
    return {"rows": int(target.sum()), "indents": len(ids), "first_row": first, "last_row": last,
            "sample": {k: v for k, v in zip(COLS, out[-1])}}


# ------------------------------------------------------------------ screens

@st.cache_data(ttl=60, show_spinner=False, max_entries=4)
def _current_v(v_lines: int, v_po: int, v_cl: int) -> dict:
    from core import indents
    return current(indents._cached_lines(), indents._cached_tab(PO_FREEZE), indents._cached_tab(CHANGE_LOG))


def current_all() -> dict[str, dict]:
    """Every indent's who / when now, cached until one of the three tabs is written."""
    from core.sheets import tab_version
    try:
        return _current_v(tab_version(INDENT_LINES), tab_version(PO_FREEZE), tab_version(CHANGE_LOG))
    except Exception:  # noqa: BLE001 - a missing line is better than a broken page
        return {}


def parts(d: dict | None) -> list[tuple[str, str]]:
    """[(kind, text)] in reading order: created, edited, po, po_edited (only those that happened)."""
    if not d:
        return []
    out = [("c", f"Created by {d['created_by']} · {nice(d['created_at'])}")] if d.get("created_by") else []
    if d.get("edited_by"):
        out.append(("e", f"Last edited by {d['edited_by']} · {nice(d['edited_at'])}"))
    if d.get("po_by"):
        n = int(d.get("pos") or 0)
        out.append(("p", f"PO uploaded by {d['po_by']} · {nice(d['po_at'])}" + (f" · {n} POs" if n > 1 else "")))
    if d.get("po_edited_by"):
        out.append(("x", f"PO edited by {d['po_edited_by']} · {nice(d['po_edited_at'])}"))
    return out


def text(d: dict | None) -> str:
    return " · ".join(t for _, t in parts(d))


CSS = """<style>
.who-line{display:flex;flex-wrap:wrap;gap:6px;margin:2px 0 6px;font-size:12px}
.who-line span{background:#F4F6F8;border:1px solid #E3E6EA;border-radius:12px;padding:1px 9px;color:#4A5160}
.who-line b{color:#1F2430;font-weight:600}
.who-line .e{background:#FFF7E0;border-color:#F1DFA6}.who-line .p{background:#EAF5EE;border-color:#BFE0CB}
.who-line .x{background:#FDECEC;border-color:#F3C2C2}
</style>"""


def html(d: dict | None) -> str:
    """The chips line (CSS included once per page by the caller via `CSS`)."""
    import html as _h
    ps = parts(d)
    if not ps:
        return ""
    out = []
    for k, t in ps:
        label, _, rest = t.partition(" by ")
        name, _, when = rest.partition(" · ")
        out.append(f"<span class='{k}'>{_h.escape(label)} by <b>{_h.escape(name)}</b> · {_h.escape(when)}</span>")
    return "<div class='who-line'>" + "".join(out) + "</div>"
