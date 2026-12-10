"""Avo Monitoring (10 Dec 2026, TRIAL): avocado chamber readings, kept in their OWN Google Sheet.

Nothing here reads or writes the app's main sheet. Every tab this module touches starts with
"Avo_"; the sheet's own tabs (Sheet1 …) are never read or edited.

Sheet: secret `avo_sheet_id` (default = the "Avo Monitoring Master" sheet). The app's service
account needs Editor on it. Tabs are created on first use:

- Avo_Chambers   City, Facility, Chamber, Active                     (Creator edits in the app)
- Avo_Access     Email, Name, Avo Role, Department, Cities, Status, Updated At, Updated By
- Avo_Readings   one row per chamber reading (the team's sheet layout first, then who / when)
- Avo_Photos     Photo ID, Reading ID, Field, Taken At, Uploaded At, Size KB, Data (base64 JPEG)
- Avo_Inputs     Xavier's one input a day per city (last row per Date + City wins)
- Avo_Responses  ops reply to that input (last row per Date + City wins)
- Avo_Sunday     Sunday fruit change per chamber (last row per Date + Chamber wins)

Local mode (no Google client, tests): CSV files in data/avo/.
"""
from __future__ import annotations

import base64
import io
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from core import config

DEFAULT_SHEET = "1UrUFxv4qrQfmTs3U7l9NQeWhFlVdG-PV1sBQde0PVwk"
PREFIX = "Avo_"

# the reading times of the team's sheet (every 4 hours); the 12:30 AM reading belongs to the day before
SLOTS = ["8:30 AM", "12:30 PM", "4:30 PM", "8:30 PM", "12:30 AM"]
SLOT_HOURS = {"8:30 AM": 8.5, "12:30 PM": 12.5, "4:30 PM": 16.5, "8:30 PM": 20.5, "12:30 AM": 24.5}
DAY_STARTS = 4.5          # before 4:30 AM the reading still belongs to yesterday's monitoring day

# (key, label in the app, value column, photo column)
FIELDS = [
    ("set", "Set temperature", "Set Temp", "Set Temp Photo"),
    ("air", "Air temperature", "Air Temperature", "Air Temp Photo"),
    ("p1", "Pulp temp 1 · top tray", "Pulp Temp 1 (Top Tray)", "Outside Photo 1"),
    ("p2", "Pulp temp 2 · middle tray", "Pulp Temp 2 (Middle Tray)", "Outside Photo 2"),
    ("p3", "Pulp temp 3", "Pulp Temp 3", "Outside Photo 3"),
]
HINTS = {
    "set": "Photo of the machine panel showing the set temperature",
    "air": "Thermometer inside the chamber, middle height",
    "p1": "Probe into the fruit, do not cut · photo of the outside",
    "p2": "Probe into the fruit, do not cut · photo of the outside",
    "p3": "Probe into the fruit, do not cut · photo of the outside",
}

HEADERS = {
    "Avo_Chambers": ["City", "Facility", "Chamber", "Active"],
    "Avo_Access": ["Email", "Name", "Avo Role", "Department", "Cities", "Status", "Updated At", "Updated By"],
    "Avo_Readings": (["Date", "Time", "Chamber"]
                     + [c for _, _, v, p in FIELDS for c in (v, p)]
                     + ["City", "Facility", "Logged At", "Logged By", "Department", "Reading ID"]),
    "Avo_Photos": ["Photo ID", "Reading ID", "Field", "Taken At", "Uploaded At", "Size KB", "Data"],
    "Avo_Inputs": ["Date", "City", "Input", "Given At", "Given By"],
    "Avo_Responses": ["Date", "City", "Response", "Note", "Responded At", "Responded By", "Department"],
    "Avo_Sunday": ["Date", "City", "Facility", "Chamber", "Done", "Photo", "Done At", "Done By", "Department"],
}

# placeholders until the ops team sends the real names (user chose placeholders, 10 Dec)
SEED_CHAMBERS = [
    {"City": "PTP Hyderabad", "Facility": "Hyderabad Facility 1", "Chamber": c, "Active": "Y"}
    for c in ("Cold Store 1", "Cold Store 2", "Ripening Chamber 1", "Ripening Chamber 2")
]
ROLES = ["Ops", "Reviewer"]
DEPARTMENTS = ["PTP", "PHT"]
RESPONSES = ["Followed", "Not followed"]
MAX_B64 = 45_000            # one Google Sheets cell holds 50,000 characters
OLD_PHOTO_MIN = 30          # a photo taken this long before upload is marked "old"


def sheet_id() -> str:
    return str(config.get("avo_sheet_id", "") or DEFAULT_SHEET).strip()


def creators_only() -> bool:
    """10 Dec (user): only Creators see Avo Monitoring for now. Secret `avo_creators_only = false` opens it
    to the people listed (active) on the Avo_Access tab."""
    v = str(config.get("avo_creators_only", "true") or "true").strip().lower()
    return v not in {"0", "false", "no", "off"}


# ------------------------------------------------------------------ storage

class AvoError(Exception):
    pass


def _guard(tab: str) -> None:
    if not tab.startswith(PREFIX):
        raise AvoError(f"Avo Monitoring only writes its own Avo_ tabs, not '{tab}'.")


class _LocalStore:
    """CSV files in data/avo/ (local runs and tests)."""

    def __init__(self, folder: Path):
        self.folder = folder

    def _path(self, tab: str) -> Path:
        return self.folder / f"{tab}.csv"

    def read(self, tab: str) -> pd.DataFrame:
        _guard(tab)
        p = self._path(tab)
        if not p.exists():
            return pd.DataFrame(columns=HEADERS[tab])
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        for c in HEADERS[tab]:
            if c not in df.columns:
                df[c] = ""
        return df

    def append(self, tab: str, rows: list[dict]) -> None:
        _guard(tab)
        self.folder.mkdir(parents=True, exist_ok=True)
        df = pd.concat([self.read(tab), pd.DataFrame(rows)], ignore_index=True).fillna("")
        df.to_csv(self._path(tab), index=False)

    def replace(self, tab: str, rows: list[dict]) -> None:
        _guard(tab)
        self.folder.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows, columns=HEADERS[tab]).fillna("").to_csv(self._path(tab), index=False)

    def photos(self, ids: list[str]) -> dict[str, dict]:
        df = self.read("Avo_Photos")
        df = df[df["Photo ID"].isin(ids)]
        return {r["Photo ID"]: dict(r) for _, r in df.iterrows()}


class _GoogleStore:
    """The Avo sheet through the app's own service account (same client as the main sheet)."""

    def __init__(self, client, sid: str):
        self.client = client
        self.sid = sid
        self._ss = None
        self._ws: dict[str, object] = {}
        self._lock = threading.Lock()

    @property
    def ss(self):
        if self._ss is None:
            try:
                self._ss = self.client.open_by_key(self.sid)
            except Exception as e:  # noqa: BLE001
                raise AvoError("Cannot open the Avo Monitoring sheet. Share it with the app's service account "
                               f"as Editor. ({type(e).__name__})") from e
        return self._ss

    def _ws_for(self, tab: str):
        _guard(tab)
        if tab in self._ws:
            return self._ws[tab]
        with self._lock:
            titles = {w.title: w for w in self.ss.worksheets()}
            ws = titles.get(tab)
            if ws is None:
                ws = self.ss.add_worksheet(title=tab, rows=500, cols=max(8, len(HEADERS[tab])))
                ws.update([HEADERS[tab]], "A1")
                try:
                    ws.freeze(rows=1)
                except Exception:  # noqa: BLE001
                    pass
            self._ws[tab] = ws
            return ws

    def _header(self, ws, tab: str) -> list[str]:
        head = [h.strip() for h in ws.row_values(1)]
        missing = [h for h in HEADERS[tab] if h not in head]
        if not head:
            head = list(HEADERS[tab])
            ws.update([head], "A1")
        elif missing:                       # a newer column: added at the end, older rows keep their place
            head = head + missing
            ws.update([head], "A1")
        return head

    def read(self, tab: str) -> pd.DataFrame:
        ws = self._ws_for(tab)
        if tab == "Avo_Photos":            # never pull every picture: ids and details only
            vals = ws.get("A:F")
        else:
            vals = ws.get_all_values()
        if not vals:
            return pd.DataFrame(columns=HEADERS[tab])
        head = [h.strip() for h in vals[0]]
        rows = [r + [""] * (len(head) - len(r)) for r in vals[1:]]
        df = pd.DataFrame([r[:len(head)] for r in rows], columns=head)
        for c in HEADERS[tab]:
            if c not in df.columns:
                df[c] = ""
        return df

    def append(self, tab: str, rows: list[dict]) -> None:
        ws = self._ws_for(tab)
        head = self._header(ws, tab)
        ws.append_rows([[str(r.get(h, "") if r.get(h) is not None else "") for h in head] for r in rows],
                       value_input_option="RAW", insert_data_option="INSERT_ROWS")

    def replace(self, tab: str, rows: list[dict]) -> None:
        ws = self._ws_for(tab)
        head = HEADERS[tab]
        ws.clear()
        ws.update([head] + [[str(r.get(h, "") or "") for h in head] for r in rows], "A1",
                  value_input_option="RAW")

    def photos(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        ws = self._ws_for("Avo_Photos")
        vals = ws.get("A:F")
        head = [h.strip() for h in vals[0]] if vals else HEADERS["Avo_Photos"][:6]
        want = {}
        for i, r in enumerate(vals[1:], start=2):
            if r and r[0] in ids:
                want[r[0]] = (i, dict(zip(head, r + [""] * (len(head) - len(r)))))
        if not want:
            return {}
        data = ws.batch_get([f"G{i}" for i, _ in want.values()])
        out = {}
        for (pid, (_, info)), cell in zip(want.items(), data):
            info["Data"] = cell[0][0] if cell and cell[0] else ""
            out[pid] = info
        return out


_STORES: dict[str, object] = {}


def store():
    from core.sheets import get_backend
    client = getattr(get_backend(), "client", None)
    if client is None:
        key = "local"
        if key not in _STORES:
            _STORES[key] = _LocalStore(Path(__file__).resolve().parent.parent / "data" / "avo")
        return _STORES[key]
    sid = sheet_id()
    key = f"g:{sid}:{id(client)}"
    if key not in _STORES:
        _STORES[key] = _GoogleStore(client, sid)
    return _STORES[key]


_CACHE: dict[str, tuple[float, pd.DataFrame]] = {}
CACHE_SECONDS = 45
_CHECK: dict[str, tuple[float, str]] = {}


def service_email() -> str:
    """The app's Google service account (the address to share the Avo sheet with)."""
    from core.sheets import get_backend
    return str(getattr(get_backend(), "service_email", "") or "")


def connection_problem(fresh: bool = False) -> str:
    """'' when the Avo sheet opens; else why not. Checked at most once a minute for everyone."""
    import time
    s = store()
    if not isinstance(s, _GoogleStore):
        return ""
    hit = _CHECK.get(s.sid)
    if hit and not fresh and time.time() - hit[0] < 60:
        return hit[1]
    try:
        _ = s.ss
        msg = ""
    except AvoError as e:
        msg = str(e)
    _CHECK[s.sid] = (time.time(), msg)
    return msg


def _preview(tab: str) -> pd.DataFrame:
    """Sheet not shared yet: the pages still show, with the placeholder chambers and no data."""
    if tab == "Avo_Chambers":
        return pd.DataFrame(SEED_CHAMBERS, columns=HEADERS[tab])
    return pd.DataFrame(columns=HEADERS[tab])


def read(tab: str, fresh: bool = False) -> pd.DataFrame:
    import time
    if connection_problem():
        return _preview(tab)
    hit = _CACHE.get(tab)
    if hit and not fresh and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1].copy()
    try:
        df = store().read(tab)
    except AvoError:
        raise
    except Exception as e:  # noqa: BLE001
        raise AvoError(f"Could not read {tab} ({type(e).__name__}).") from e
    _CACHE[tab] = (time.time(), df)
    return df.copy()


def _write(fn, tab: str, rows: list[dict]) -> None:
    if connection_problem(fresh=True):
        raise AvoError("Not saved: the Avo Monitoring sheet is not shared with the app yet (see the box at the top).")
    try:
        fn(tab, rows)
    except AvoError:
        raise
    except Exception as e:  # noqa: BLE001
        raise AvoError(f"Not saved to {tab} ({type(e).__name__}). Try again.") from e
    _CACHE.pop(tab, None)


def append(tab: str, rows: list[dict]) -> None:
    _write(store().append, tab, rows)


def replace(tab: str, rows: list[dict]) -> None:
    _write(store().replace, tab, rows)


# ------------------------------------------------------------------ helpers

def _k(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def now() -> datetime:
    return config.now_ist()


def stamp(dt: datetime | None = None) -> str:
    return (dt or now()).strftime("%Y-%m-%d %H:%M:%S")


def nice_time(s: str) -> str:
    """'2026-12-10 16:31:02' → '4:31 PM' ; empty → ''."""
    try:
        return datetime.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S").strftime("%-I:%M %p")
    except ValueError:
        return str(s or "")


def monitoring_day(at: datetime | None = None) -> date:
    at = at or now()
    h = at.hour + at.minute / 60
    return (at - timedelta(days=1)).date() if h < DAY_STARTS else at.date()


def nearest_slot(at: datetime | None = None) -> str:
    at = at or now()
    h = at.hour + at.minute / 60
    if h < DAY_STARTS:
        h += 24
    return min(SLOTS, key=lambda s: abs(SLOT_HOURS[s] - h))


def last_sunday(at: datetime | None = None) -> date:
    d = (at or now()).date()
    return d - timedelta(days=(d.weekday() + 1) % 7)


# ------------------------------------------------------------------ chambers + access

def chambers(active_only: bool = True) -> pd.DataFrame:
    df = read("Avo_Chambers")
    if df.empty and not connection_problem():
        replace("Avo_Chambers", SEED_CHAMBERS)
        df = read("Avo_Chambers", fresh=True)
    df = df[df["Chamber"].astype(str).str.strip() != ""]
    if active_only:
        df = df[~df["Active"].astype(str).str.strip().str.upper().isin({"N", "NO", "FALSE", "0"})]
    return df.reset_index(drop=True)


def cities(df: pd.DataFrame | None = None) -> list[str]:
    df = chambers() if df is None else df
    return sorted({str(c).strip() for c in df["City"] if str(c).strip()})


def facilities(city: str, df: pd.DataFrame | None = None) -> list[str]:
    df = chambers() if df is None else df
    out = []
    for f in df.loc[df["City"].map(_k) == _k(city), "Facility"]:
        f = str(f).strip()
        if f and f not in out:
            out.append(f)
    return out


def chamber_names(city: str, facility: str, df: pd.DataFrame | None = None) -> list[str]:
    df = chambers() if df is None else df
    m = (df["City"].map(_k) == _k(city)) & (df["Facility"].map(_k) == _k(facility))
    return [str(c).strip() for c in df.loc[m, "Chamber"]]


def access_row(email: str) -> dict | None:
    try:
        df = read("Avo_Access")
    except AvoError:
        return None
    m = df["Email"].map(_k) == _k(email)
    if not m.any():
        return None
    r = df[m].iloc[-1].to_dict()
    if _k(r.get("Status")) in {"revoked", "off", "no"}:
        return None
    return r


def is_creator(user) -> bool:
    return str(getattr(user, "role", "") or "").lower() == "owner_full"


def can_open(user) -> bool:
    if is_creator(user):
        return True
    if creators_only():
        return False
    return access_row(getattr(user, "email", "")) is not None


def role_of(user) -> str:
    """'Creator' (everything), 'Reviewer' (daily input + all logs) or 'Ops' (log, Sunday, reply)."""
    if is_creator(user):
        return "Creator"
    r = access_row(getattr(user, "email", "")) or {}
    return "Reviewer" if _k(r.get("Avo Role")) == "reviewer" else "Ops"


def department_of(user) -> str:
    """Set on Avo_Access by the Creator, never picked by the user. Default PTP."""
    r = access_row(getattr(user, "email", "")) or {}
    d = str(r.get("Department", "") or "").strip().upper()
    return d if d in DEPARTMENTS else "PTP"


def user_cities(user, all_cities: list[str]) -> list[str]:
    if role_of(user) in ("Creator", "Reviewer"):
        return all_cities
    r = access_row(getattr(user, "email", "")) or {}
    mine = [c.strip() for c in str(r.get("Cities", "") or "").split(",") if c.strip()]
    if not mine or any(_k(c) in {"all", "all cities"} for c in mine):
        return all_cities
    return [c for c in all_cities if _k(c) in {_k(x) for x in mine}]


# ------------------------------------------------------------------ photos

def _exif_time(im) -> datetime | None:
    try:
        ex = im.getexif()
        raw = ex.get_ifd(0x8769).get(36867) or ex.get(306)
        if raw:
            return datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S")
    except Exception:  # noqa: BLE001
        return None
    return None


def shrink(data: bytes, limit: int = MAX_B64) -> tuple[str, float, datetime | None]:
    """Photo bytes → (base64 JPEG that fits one sheet cell, size in KB, time the photo was taken or None)."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise AvoError("Could not read this photo. Take it again (JPG or PNG).") from e
    taken = _exif_time(im)
    im = ImageOps.exif_transpose(im).convert("RGB")
    side, q = 900, 70
    while True:
        cp = im.copy()
        cp.thumbnail((side, side))
        buf = io.BytesIO()
        cp.save(buf, "JPEG", quality=q, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(b64) <= limit or side < 200:
            return b64, round(len(buf.getvalue()) / 1024, 1), taken
        if q > 45:
            q -= 10
        else:
            side = int(side * 0.8)


def photo_rows(reading_id: str, files: dict[str, bytes], at: datetime | None = None
               ) -> tuple[list[dict], dict[str, str]]:
    """files: field key → photo bytes. Returns the Avo_Photos rows and field key → Photo ID."""
    at = at or now()
    rows, ids = [], {}
    for key, data in files.items():
        b64, kb, taken = shrink(data)
        pid = f"P-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        ids[key] = pid
        rows.append({"Photo ID": pid, "Reading ID": reading_id, "Field": key,
                     "Taken At": stamp(taken) if taken else "", "Uploaded At": stamp(at),
                     "Size KB": kb, "Data": b64})
    return rows, ids


def is_old(taken_at: str, uploaded_at: str, minutes: int = OLD_PHOTO_MIN) -> bool:
    try:
        t = datetime.strptime(str(taken_at)[:19], "%Y-%m-%d %H:%M:%S")
        u = datetime.strptime(str(uploaded_at)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return False
    return (u - t).total_seconds() > minutes * 60


def photos(ids: list[str]) -> dict[str, dict]:
    ids = [i for i in ids if str(i).strip()]
    if connection_problem():
        return {}
    try:
        return store().photos(ids)
    except Exception as e:  # noqa: BLE001
        raise AvoError(f"Could not load the photos ({type(e).__name__}).") from e


def image_bytes(b64: str) -> bytes:
    return base64.b64decode(b64) if b64 else b""


# ------------------------------------------------------------------ readings

def parse_temp(v) -> float | None:
    s = str(v or "").strip().replace("°", "").replace("C", "").replace("c", "")
    try:
        return round(float(s), 1)
    except ValueError:
        return None


def check_reading(values: dict, files: dict) -> list[str]:
    errs = []
    for key, label, _, _ in FIELDS:
        t = parse_temp(values.get(key))
        if t is None:
            errs.append(f"{label}: type the temperature")
        elif not -10 <= t <= 50:
            errs.append(f"{label}: {t}°C looks wrong")
        if not files.get(key):
            errs.append(f"{label}: add the photo")
    return errs


def save_reading(*, day: date, slot: str, city: str, facility: str, chamber: str, values: dict,
                 files: dict[str, bytes], by: str, department: str) -> str:
    errs = check_reading(values, files)
    if errs:
        raise AvoError("; ".join(errs))
    at = now()
    rid = f"R-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    prow, pids = photo_rows(rid, files, at)
    append("Avo_Photos", prow)                  # photos first: a reading never points at a missing photo
    row = {"Date": day.isoformat(), "Time": slot, "Chamber": chamber, "City": city, "Facility": facility,
           "Logged At": stamp(at), "Logged By": by, "Department": department, "Reading ID": rid}
    for key, _, vcol, pcol in FIELDS:
        row[vcol] = parse_temp(values.get(key))
        row[pcol] = pids.get(key, "")
    append("Avo_Readings", [row])
    return rid


def readings(day: date | None = None, city: str | None = None, department: str | None = None) -> pd.DataFrame:
    """Latest reading per Date + Time + City + Facility + Chamber (+ Department): a re-log replaces it."""
    df = read("Avo_Readings")
    if df.empty:
        return df
    if day is not None:
        df = df[df["Date"] == day.isoformat()]
    if city:
        df = df[df["City"].map(_k) == _k(city)]
    if department and department != "All":
        df = df[df["Department"].map(_k) == _k(department)]
    df = df.sort_values("Logged At")
    keys = ["Date", "Time", "City", "Facility", "Chamber", "Department"]
    return df.drop_duplicates(keys, keep="last").reset_index(drop=True)


def grid(df: pd.DataFrame, facility: str, chamber: str) -> pd.DataFrame:
    """Rows = the five readings, columns = the slots; '—' where nothing was logged."""
    sub = df[(df["Facility"].map(_k) == _k(facility)) & (df["Chamber"].map(_k) == _k(chamber))]
    out = {"Reading": [label for _, label, _, _ in FIELDS]}
    for s in SLOTS:
        hit = sub[sub["Time"] == s]
        if hit.empty:
            out[s] = ["—"] * len(FIELDS)
        else:
            r = hit.iloc[-1]
            dept = f" · {r['Department']}" if len(sub["Department"].unique()) > 1 else ""
            out[s] = [f"{r[vcol]}" + (dept if i == 0 else "") for i, (_, _, vcol, _) in enumerate(FIELDS)]
    return pd.DataFrame(out)


def filled(df: pd.DataFrame, city: str, ch: pd.DataFrame | None = None) -> tuple[int, int]:
    ch = chambers() if ch is None else ch
    total = int((ch["City"].map(_k) == _k(city)).sum()) * len(SLOTS)
    done = len(df.drop_duplicates(["Time", "Facility", "Chamber"])) if not df.empty else 0
    return done, total


# ------------------------------------------------------------------ Xavier's input + ops reply

def _last(tab: str, day: date, city: str) -> dict | None:
    df = read(tab)
    m = (df["Date"] == day.isoformat()) & (df["City"].map(_k) == _k(city))
    return df[m].iloc[-1].to_dict() if m.any() else None


def day_input(day: date, city: str) -> dict | None:
    return _last("Avo_Inputs", day, city)


def day_response(day: date, city: str) -> dict | None:
    return _last("Avo_Responses", day, city)


def save_input(day: date, city: str, text: str, by: str) -> None:
    text = " ".join(str(text or "").split())
    if not text:
        raise AvoError("Type the input first.")
    append("Avo_Inputs", [{"Date": day.isoformat(), "City": city, "Input": text, "Given At": stamp(),
                           "Given By": by}])


def save_response(day: date, city: str, response: str, note: str, by: str, department: str) -> None:
    if response not in RESPONSES:
        raise AvoError("Choose Followed or Not followed.")
    if response == "Not followed" and not str(note or "").strip():
        raise AvoError("Say why it was not followed.")
    append("Avo_Responses", [{"Date": day.isoformat(), "City": city, "Response": response,
                              "Note": " ".join(str(note or "").split()), "Responded At": stamp(),
                              "Responded By": by, "Department": department}])


# ------------------------------------------------------------------ Sunday fruit change

def sunday_status(day: date, city: str, facility: str) -> dict[str, dict]:
    df = read("Avo_Sunday")
    m = ((df["Date"] == day.isoformat()) & (df["City"].map(_k) == _k(city))
         & (df["Facility"].map(_k) == _k(facility)))
    out = {}
    for _, r in df[m].sort_values("Done At").iterrows():
        out[_k(r["Chamber"])] = r.to_dict()
    return out


def save_sunday(*, day: date, city: str, facility: str, chamber: str, photo: bytes, by: str,
                department: str) -> None:
    if not photo:
        raise AvoError("Add the photo of the 4 new fruits.")
    at = now()
    rid = f"S-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    prow, pids = photo_rows(rid, {"sunday": photo}, at)
    append("Avo_Photos", prow)
    append("Avo_Sunday", [{"Date": day.isoformat(), "City": city, "Facility": facility, "Chamber": chamber,
                           "Done": "Y", "Photo": pids["sunday"], "Done At": stamp(at), "Done By": by,
                           "Department": department}])


def save_access(rows: list[dict], by: str) -> int:
    out = []
    for r in rows:
        email = str(r.get("Email", "") or "").strip().lower()
        if not email:
            continue
        role = str(r.get("Avo Role", "") or "Ops").strip().title()
        dept = str(r.get("Department", "") or "PTP").strip().upper()
        out.append({"Email": email, "Name": str(r.get("Name", "") or "").strip(),
                    "Avo Role": role if role in ROLES else "Ops",
                    "Department": dept if dept in DEPARTMENTS else "PTP",
                    "Cities": str(r.get("Cities", "") or "").strip(),
                    "Status": str(r.get("Status", "") or "active").strip().lower() or "active",
                    "Updated At": stamp(), "Updated By": by})
    replace("Avo_Access", out)
    return len(out)


def save_chambers(rows: list[dict]) -> int:
    out = []
    for r in rows:
        c = {k: str(r.get(k, "") or "").strip() for k in HEADERS["Avo_Chambers"]}
        if c["City"] and c["Facility"] and c["Chamber"]:
            c["Active"] = "N" if c["Active"].upper() in {"N", "NO", "FALSE"} else "Y"
            out.append(c)
    if not out:
        raise AvoError("Keep at least one chamber.")
    replace("Avo_Chambers", out)
    return len(out)
