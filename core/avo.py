"""Avo Monitoring (10 Dec 2026, TRIAL): avocado chamber readings, kept in their OWN Google Sheet.

Nothing here reads or writes the app's main sheet. Every tab this module touches starts with
"Avo_"; the sheet's own tabs (Sheet1 …) are never read or edited.

Sheet: secret `avo_sheet_id` (default = the "Avo Monitoring Master" sheet). The app's service
account needs Editor on it. Tabs are created on first use:

- Avo_Chambers   City, Facility, Chamber, Active                     (Creator edits in the app)
- Avo_Access     Email, Name, Avo Role, Department, Cities, Status, Updated At, Updated By
- Avo_Readings   one row per chamber reading (the team's sheet layout first, then who / when)
- Avo_Photos     Photo ID, Reading ID, Field, Taken At, Uploaded At, Size KB, Data (base64 JPEG)
- Avo_Inputs     Xavier's input per chamber (last row per Date + City + Facility + Chamber wins)
- Avo_Responses  ops reply to that input, per chamber (last row wins)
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
    ("p4", "Pulp temp 4", "Pulp Temp 4", "Outside Photo 4"),     # 10 Dec night (Xavier's call)
]
HINTS = {
    "set": "Photo of the machine panel showing the set temperature",
    "air": "Thermometer inside the chamber, middle height",
    "p1": "Probe into the fruit, do not cut · photo of the outside",
    "p2": "Probe into the fruit, do not cut · photo of the outside",
    "p3": "Probe into the fruit, do not cut · photo of the outside",
    "p4": "Probe into the fruit, do not cut · photo of the outside",
}

HEADERS = {
    "Avo_Chambers": ["City", "Facility", "Chamber", "Active"],
    "Avo_Access": ["Email", "Name", "Avo Role", "Department", "Cities", "Status", "PIN_Hash", "Updated At",
                   "Updated By", "Facilities"],
    "Avo_Readings": (["Date", "Time", "Chamber"]
                     + [c for _, _, v, p in FIELDS[:5] for c in (v, p)]
                     + ["City", "Facility", "Logged At", "Logged By", "Department", "Reading ID"]
                     + [c for _, _, v, p in FIELDS[5:] for c in (v, p)]),
    "Avo_Photos": ["Photo ID", "Reading ID", "Field", "Taken At", "Uploaded At", "Size KB", "Data"],
    "Avo_Inputs": ["Date", "City", "Input", "Given At", "Given By", "Facility", "Chamber", "Option", "Note", "Kind"],
    "Avo_Responses": ["Date", "City", "Response", "Note", "Responded At", "Responded By", "Department",
                      "Facility", "Chamber", "Action", "Action At", "Action By"],
    "Avo_Sunday": ["Date", "City", "Facility", "Chamber", "Done", "Photo", "Done At", "Done By", "Department"],
    "Avo_Settings": ["Key", "Value", "Updated At", "Updated By"],
}

# 10 Dec evening (user): Bangalore + Mumbai stock facilities; chamber names are placeholders until ops send theirs
_SEED = [("PTP Bangalore", "PTP Cheemachandra", "Avocado Chamber 1"),
         ("PTP Bangalore", "PTP Cheemachandra", "Avocado Chamber 2"),
         ("PTP Bangalore", "PTP Spar", "Avocado Chamber 1"),
         ("PTP Bangalore", "PTP Huskur", "Avocado Chamber 1"),
         ("PTP Mumbai", "PTP R Cold", "Avocado Chamber 1"),
         ("PTP Mumbai", "PTP Unit 5", "Avocado Chamber 1"),
         ("PTP Mumbai", "PTP Hiravati", "Avocado Chamber 1")]
SEED_CHAMBERS = [{"City": c, "Facility": f, "Chamber": ch, "Active": "Y"} for c, f, ch in _SEED]
ROLES = ["Owner", "Operations"]   # 10 Dec night: Owner = everything (both departments, Chambers, Avo Access);
#                                   Operations = log, Sunday change, ops reply; never Xavier's input
DEPARTMENTS = ["PTP", "PHD"]   # 10 Dec (user): PTP / PHD
AVO_ROLE = "avo"             # a person who signs in to Avo Monitoring only
# 11 Dec: two quality inputs per chamber (Xavier = Avo Owners; Dhanush = only the e-mails saved on Access) and
# one free-text ops reply per chamber
KINDS = {"xavier": "Xavier", "dhanush": "Dhanush"}
MAX_B64 = 45_000            # one Google Sheets cell holds 50,000 characters
OLD_PHOTO_MIN = 30          # a photo taken this long before upload is marked "old"


def sheet_id() -> str:
    if config.trial_copy():   # 15 Dec: the trial keeps its Avo_ tabs in its own sheet, never the live Avo sheet
        sid = str(config.get("avo_sheet_id", "") or "").strip()
        return sid if sid and sid != DEFAULT_SHEET else config.sheet_id()
    return str(config.get("avo_sheet_id", "") or DEFAULT_SHEET).strip()


def creators_only() -> bool:
    """10 Dec evening (user): people are given access on the Avo Access page. Secret `avo_creators_only = true`
    shuts it back to Creators only (Avo-only sign-ins still work for the people listed)."""
    v = str(config.get("avo_creators_only", "false") or "false").strip().lower()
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


def nice_stamp(s: str) -> str:
    """'2026-12-11 00:14:02' → '11 Dec · 12:14 AM' ; empty → ''."""
    try:
        return datetime.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S").strftime("%-d %b · %-I:%M %p")
    except ValueError:
        return str(s or "")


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
    """The slot a reading goes to, by the clock only (12 Dec, user: no picking). Each gap is split at its middle:
    4:30-10:30 AM = 8:30 AM, 10:30 AM-2:30 PM = 12:30 PM, 2:30-6:30 PM = 4:30 PM, 6:30-10:30 PM = 8:30 PM,
    10:30 PM-4:30 AM = 12:30 AM (of the day before after midnight, see monitoring_day)."""
    at = at or now()
    h = at.hour + at.minute / 60
    if h < DAY_STARTS:
        h += 24
    hours = [SLOT_HOURS[s] for s in SLOTS]
    for s, a, b in zip(SLOTS, hours, hours[1:]):
        if h < (a + b) / 2:               # the half-way time starts the next slot (10:30 AM → 12:30 PM)
            return s
    return SLOTS[-1]


WINDOW_BEFORE, WINDOW_AFTER = 15, 30   # minutes around a slot; shown only (green / amber), nothing is blocked


def slot_time(day: date, slot: str) -> datetime:
    h = SLOT_HOURS[slot]
    return datetime(day.year, day.month, day.day) + timedelta(hours=h)


def on_time(day: date, slot: str, logged_at: str) -> bool:
    """Logged between 15 min before and 30 min after the slot (the 12:30 AM slot is the next morning)."""
    try:
        t = datetime.strptime(str(logged_at)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return False
    st_ = slot_time(day, slot)
    return st_ - timedelta(minutes=WINDOW_BEFORE) <= t <= st_ + timedelta(minutes=WINDOW_AFTER)


def slot_state(day: date, slot: str, at: datetime | None = None) -> str:
    """For a slot with no reading: 'missed' after its window, 'open' inside it, 'later' before it."""
    now_ = (at or now()).replace(tzinfo=None)
    st_ = slot_time(day, slot)
    if now_ > st_ + timedelta(minutes=WINDOW_AFTER):
        return "missed"
    if now_ >= st_ - timedelta(minutes=WINDOW_BEFORE):
        return "open"
    return "later"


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
    """The person's active row on Avo_Access, or None."""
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


def is_owner_level(user) -> bool:
    """11 Dec (user): MT Indent Owners and Creators have Avo Monitoring without a row on Avo Access."""
    return str(getattr(user, "role", "") or "").lower() in {"owner_full", "owner"}


def is_avo_only(user) -> bool:
    return str(getattr(user, "role", "") or "").lower() == AVO_ROLE


def can_open(user) -> bool:
    if is_owner_level(user):
        return True
    if is_avo_only(user):
        return access_row(getattr(user, "email", "")) is not None
    if creators_only():
        return False
    return access_row(getattr(user, "email", "")) is not None


# ------------------------------------------------------------------ Avo-only sign-in (own list, own PIN)

def _user_from_row(r: dict):
    from core.auth import User
    cities = [c.strip() for c in str(r.get("Cities", "") or "").split(",") if c.strip()]
    return User(email=str(r.get("Email", "")).strip().lower(), name=str(r.get("Name", "") or ""), role=AVO_ROLE,
                cities=cities)


def avo_user(email: str):
    r = access_row(email)
    return _user_from_row(r) if r else None


def authenticate(email: str, pin: str):
    """(User, '') for an active person on Avo_Access with a PIN; else (None, why)."""
    from core import auth
    email = auth.norm_email(email)
    if not auth.valid_email(email):
        return None, "Enter a valid work email."
    lock = auth._lockout()
    wait = lock.locked_for(email)
    if wait:
        return None, f"Too many wrong PINs. Try again in {max(1, wait // 60)} min."
    try:
        read("Avo_Access", fresh=True)
    except AvoError as e:
        return None, str(e)
    r = access_row(email)
    if not r:
        return None, f"{email} has no Avo Monitoring access. Ask a Creator to add you on Avo Access."
    stored = str(r.get("PIN_Hash", "") or "").strip()
    if not stored:
        return None, "No PIN is set for you yet. Ask a Creator to set one on Avo Access."
    if not auth.verify_pin(pin, stored):
        lock.fail(email)
        return None, "Incorrect PIN."
    lock.reset(email)
    return _user_from_row(r), ""


def _token_frame() -> pd.DataFrame:
    df = read("Avo_Access")
    return df[~df["Status"].map(_k).isin({"revoked", "off", "no"})]


def make_token(email: str) -> str:
    from core import auth
    return auth.make_session_token(_token_frame(), email)


def user_from_token(token: str):
    """The Avo-only user for a valid stored sign-in (same token format as the main app)."""
    import base64
    import hmac
    import time as _t
    from core import auth
    try:
        raw = base64.urlsafe_b64decode(str(token) + "=" * (-len(str(token)) % 4)).decode()
        email, exp, sig = raw.split("|")
        if int(exp) < _t.time():
            return None
        r = access_row(email)
        if not r or not hmac.compare_digest(sig, auth._session_sig(auth.norm_email(email), int(exp),
                                                                    str(r.get("PIN_Hash", "") or ""))):
            return None
    except Exception:  # noqa: BLE001
        return None
    return _user_from_row(r)


def role_of(user) -> str:
    """'Creator' / 'Owner' (everything) or 'Operations' (log, Sunday, reply). Old values: Reviewer → Owner, Ops →
    Operations."""
    if is_creator(user):
        return "Creator"
    if is_owner_level(user):
        return "Owner"
    r = access_row(getattr(user, "email", "")) or {}
    return "Owner" if _k(r.get("Avo Role")) in {"owner", "reviewer"} else "Operations"


def is_admin(user) -> bool:
    """Creator / Owner of the app or an Avo Owner: every Avo function (Chambers, Avo Access)."""
    if is_owner_level(user):
        return True
    try:
        return role_of(user) == "Owner"
    except AvoError:
        return False


DEPT_CHOICES = ["PTP", "PHD", "Both"]


def norm_dept(v) -> str:
    d = str(v or "").strip().upper()
    return "PHD" if d in {"PHD", "PHT"} else "PTP"


def dept_choice(v) -> str:
    """Access value: PTP, PHD or Both (PTP + PHD)."""
    d = str(v or "").strip().upper().replace(" ", "")
    if d in {"BOTH", "ALL", "PTP,PHD", "PHD,PTP", "PTP+PHD", "PTP,PHT"}:
        return "Both"
    return norm_dept(d)


def departments_of(user) -> list[str]:
    """Departments a person works for: Creators / Owners and 'Both' = PTP and PHD."""
    if is_owner_level(user):
        return list(DEPARTMENTS)
    r = access_row(getattr(user, "email", "")) or {}
    c = dept_choice(r.get("Department"))
    return list(DEPARTMENTS) if c == "Both" else [c]


def department_of(user) -> str:
    """Set on Avo Access, never picked by the user (a 'Both' person picks on the page). Default PTP."""
    return departments_of(user)[0]


def user_facilities(user, city: str, all_facilities: list[str]) -> list[str]:
    """Ops are tied to their warehouses (Avo_Access Facilities; empty = every facility of the city)."""
    if role_of(user) in ("Creator", "Owner"):
        return all_facilities
    r = access_row(getattr(user, "email", "")) or {}
    mine = {_k(f) for f in str(r.get("Facilities", "") or "").split(",") if f.strip()}
    if not mine:
        return all_facilities
    return [f for f in all_facilities if _k(f) in mine]


def user_cities(user, all_cities: list[str]) -> list[str]:
    if role_of(user) in ("Creator", "Owner"):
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


def photo_rows(reading_id: str, files: dict[str, bytes], at: datetime | None = None,
               taken_at: dict[str, datetime] | None = None) -> tuple[list[dict], dict[str, str]]:
    """files: field key → photo bytes. Returns the Avo_Photos rows and field key → Photo ID.
    Taken At = the camera's own time in the photo, else the time it was added in the app (taken_at)."""
    at = at or now()
    rows, ids = [], {}
    for key, data in files.items():
        b64, kb, taken = shrink(data)
        taken = taken or (taken_at or {}).get(key)
        pid = f"P-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        ids[key] = pid
        rows.append({"Photo ID": pid, "Reading ID": reading_id, "Field": key,
                     "Taken At": stamp(taken) if taken else "", "Uploaded At": stamp(at),
                     "Size KB": kb, "Data": b64})
    return rows, ids


def merge_four(photos: list[bytes]) -> bytes:
    """Four fruit photos → one 2 × 2 JPEG, numbered 1-4 (Sunday change)."""
    from PIL import Image, ImageDraw, ImageOps
    cell = 600
    out = Image.new("RGB", (cell * 2 + 6, cell * 2 + 6), "white")
    draw = ImageDraw.Draw(out)
    for i, data in enumerate(photos[:4]):
        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        except Exception as e:  # noqa: BLE001
            raise AvoError(f"Could not read the photo of fruit {i + 1}. Take it again.") from e
        im = ImageOps.fit(im, (cell, cell))
        x, y = (i % 2) * (cell + 6), (i // 2) * (cell + 6)
        out.paste(im, (x, y))
        draw.rectangle([x + 10, y + 10, x + 70, y + 70], fill="white")
        try:
            draw.text((x + 30, y + 22), str(i + 1), fill="black", font_size=40)
        except TypeError:          # older Pillow: default small font
            draw.text((x + 36, y + 34), str(i + 1), fill="black")
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=85)
    return buf.getvalue()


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
                 files: dict[str, bytes], by: str, department: str,
                 taken_at: dict[str, datetime] | None = None) -> str:
    errs = check_reading(values, files)
    if errs:
        raise AvoError("; ".join(errs))
    at = now()
    rid = f"R-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    prow, pids = photo_rows(rid, files, at, taken_at)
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


# ------------------------------------------------------------------ Xavier's input + ops reply (per chamber)

def photo_time(data: bytes) -> datetime | None:
    """The camera's own time inside the photo (EXIF), if any."""
    from PIL import Image
    try:
        return _exif_time(Image.open(io.BytesIO(data)))
    except Exception:  # noqa: BLE001
        return None


def setting(key: str) -> str:
    try:
        df = read("Avo_Settings")
    except AvoError:
        return ""
    m = df["Key"].map(_k) == _k(key)
    return str(df[m].iloc[-1]["Value"]) if m.any() else ""


def set_setting(key: str, value: str, by: str) -> None:
    append("Avo_Settings", [{"Key": key, "Value": value, "Updated At": stamp(), "Updated By": by}])


def _emails(key: str, default: str = "") -> list[str]:
    v = setting(key) or default
    return [e.strip().lower() for e in v.replace(";", ",").split(",") if e.strip()]


def dhanush_emails() -> list[str]:
    return _emails("dhanush_emails")


XAVIER_DEFAULT = "xavier@ninjacart.com"


def xavier_emails() -> list[str]:
    return _emails("xavier_emails", XAVIER_DEFAULT)


def protected_emails() -> set[str]:
    """11 Dec (user): Xavier and Dhanush are seen and changed on Avo Access only by Creators."""
    return {_k(e) for e in xavier_emails() + dhanush_emails()}


def may_change(user, email: str) -> bool:
    return is_creator(user) or _k(email) not in protected_emails()


def can_give(user, kind: str, city: str | None = None, facility: str | None = None) -> bool:
    """Who types what (12 Dec, user): Xavier's input only Xavier, Dhanush's only Dhanush (their e-mails on Access),
    Creators everything. Ops input / action output: never Xavier or Dhanush; Owners (MT or Avo) in every city;
    Operations only in their own cities / warehouses on Avo Access (none set = every city)."""
    if is_creator(user):
        return True
    me = _k(getattr(user, "email", ""))
    if kind in ("ops", "act"):
        if me in protected_emails():
            return False
        if role_of(user) == "Owner" or not city:
            return True
        if not user_cities(user, [city]):
            return False
        return not facility or bool(user_facilities(user, city, [facility]))
    who = dhanush_emails() if kind == "dhanush" else xavier_emails()
    return me in {_k(e) for e in who}


def _latest(tab: str, day: date, city: str, kind: str | None = None) -> pd.DataFrame:
    """Last row per chamber of the day (old city-level rows with no chamber are left out)."""
    df = read(tab)
    m = (df["Date"] == day.isoformat()) & (df["City"].map(_k) == _k(city)) & (df["Chamber"].astype(str).str.strip() != "")
    if kind is not None:                     # old input rows have no Kind = Xavier's
        m &= df["Kind"].map(lambda v: _k(v) or "xavier") == kind
    df = df[m].copy()
    if df.empty:
        return df
    df["_k"] = df["Facility"].map(_k) + "|" + df["Chamber"].map(_k)
    return df.drop_duplicates("_k", keep="last").set_index("_k")


def _key(facility: str, chamber: str) -> str:
    return _k(facility) + "|" + _k(chamber)


def inputs_for(day: date, city: str, kind: str = "xavier") -> dict[str, dict]:
    df = _latest("Avo_Inputs", day, city, kind)
    return {k: r.to_dict() for k, r in df.iterrows()}


def responses_for(day: date, city: str) -> dict[str, dict]:
    df = _latest("Avo_Responses", day, city)
    return {k: r.to_dict() for k, r in df.iterrows()}


def chamber_input(day: date, city: str, facility: str, chamber: str, kind: str = "xavier") -> dict | None:
    return inputs_for(day, city, kind).get(_key(facility, chamber))


def chamber_response(day: date, city: str, facility: str, chamber: str) -> dict | None:
    return responses_for(day, city).get(_key(facility, chamber))


def save_input(day: date, city: str, facility: str, chamber: str, text: str, by: str, kind: str = "xavier") -> None:
    """Xavier's / Dhanush's input for one chamber: free text."""
    text = " ".join(str(text or "").split())
    if not text:
        raise AvoError("Type the input first.")
    append("Avo_Inputs", [{"Date": day.isoformat(), "City": city, "Facility": facility, "Chamber": chamber,
                           "Input": text, "Given At": stamp(), "Given By": by, "Kind": kind}])


def save_response(day: date, city: str, facility: str, chamber: str, text: str, by: str, department: str) -> None:
    """Ops input (11 Dec: open any time, also before Xavier / Dhanush): free text. A change keeps the action output."""
    text = " ".join(str(text or "").split())
    if not text:
        raise AvoError("Type the ops input first.")
    old = chamber_response(day, city, facility, chamber) or {}
    append("Avo_Responses", [{"Date": day.isoformat(), "City": city, "Facility": facility, "Chamber": chamber,
                              "Response": "Replied", "Note": text, "Responded At": stamp(),
                              "Responded By": by, "Department": department,
                              **{c: old.get(c, "") for c in ("Action", "Action At", "Action By")}}])


def save_action(day: date, city: str, facility: str, chamber: str, text: str, by: str) -> None:
    """11 Dec (user): the action output, typed by ops after the reply (same row, last row wins)."""
    text = " ".join(str(text or "").split())
    if not text:
        raise AvoError("Type the action output first.")
    old = chamber_response(day, city, facility, chamber)
    if not old:
        raise AvoError("Save the ops input first.")
    row = {c: old.get(c, "") for c in HEADERS["Avo_Responses"]}
    row.update({"Action": text, "Action At": stamp(), "Action By": by})
    append("Avo_Responses", [row])


# 11 Dec (user-approved preview): one cell per input = time stamp (date · time) above the text; only the ops
# reply names who sent it; no Followed / reason columns
SUMMARY_COLS = ["Facility", "Chamber", "Xavier's input", "Dhanush's input", "Ops input", "Action output"]
STAMP_COLS = {"Xavier's input": "Xavier at", "Dhanush's input": "Dhanush at", "Ops input": "Ops at",
              "Action output": "Action at"}


def summary(day: date, city: str, ch: pd.DataFrame | None = None) -> pd.DataFrame:
    """Manager view: per facility + chamber both inputs, the ops reply (who) and the action output, each with its
    date · time stamp (columns in STAMP_COLS)."""
    ch = chambers() if ch is None else ch
    xi, di, res = inputs_for(day, city), inputs_for(day, city, "dhanush"), responses_for(day, city)
    rows = []
    for f in facilities(city, ch):
        for c in chamber_names(city, f, ch):
            k = _key(f, c)
            i, d, r = xi.get(k) or {}, di.get(k) or {}, res.get(k) or {}
            who = str(r.get("Responded By", "")).split("@")[0]
            rows.append({"Facility": f, "Chamber": c,
                         "Xavier's input": i.get("Input", ""), "Xavier at": nice_stamp(i.get("Given At", "")),
                         "Dhanush's input": d.get("Input", ""), "Dhanush at": nice_stamp(d.get("Given At", "")),
                         "Ops input": r.get("Note", ""),
                         "Ops at": (nice_stamp(r["Responded At"]) + (f" · {who}" if who else "")) if r else "",
                         "Action output": r.get("Action", ""), "Action at": nice_stamp(r.get("Action At", ""))})
    return pd.DataFrame(rows, columns=SUMMARY_COLS + list(STAMP_COLS.values()))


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


def save_person(*, email: str, name: str, role: str, department: str, cities: list[str], status: str,
                pin: str | None, by: str, facilities: list[str] | None = None) -> str:
    """Add or edit one person on Avo_Access (the tab is rewritten, one row per e-mail). Returns 'added' / 'updated'."""
    from core import auth
    email = auth.norm_email(email)
    if not auth.valid_email(email):
        raise AvoError("Enter a valid e-mail.")
    if pin and not auth.valid_pin(pin):
        raise AvoError("The PIN must be 4 to 6 digits.")
    df = read("Avo_Access", fresh=True)
    rows = [r for r in df.to_dict("records") if _k(r.get("Email"))]
    old = next((r for r in rows if _k(r["Email"]) == _k(email)), None)
    if old is None and not pin:
        raise AvoError("Set a PIN for a new person.")
    row = {"Email": email, "Name": " ".join(str(name or "").split()),
           "Avo Role": role if role in ROLES else "Operations", "Department": dept_choice(department),
           "Cities": ", ".join(c for c in cities if c), "Status": "revoked" if _k(status) == "revoked" else "active",
           "PIN_Hash": auth.hash_pin(pin) if pin else str((old or {}).get("PIN_Hash", "") or ""),
           "Updated At": stamp(), "Updated By": by, "Facilities": ", ".join(f for f in (facilities or []) if f)}
    rows = [r for r in rows if _k(r["Email"]) != _k(email)] + [row]
    replace("Avo_Access", rows)
    return "updated" if old else "added"


def people() -> pd.DataFrame:
    df = read("Avo_Access").copy()
    df["Department"] = df["Department"].map(dept_choice)
    df["Avo Role"] = df["Avo Role"].map(lambda v: "Owner" if _k(v) in {"owner", "reviewer"} else "Operations")
    df["PIN"] = df["PIN_Hash"].map(lambda v: "set" if str(v or "").strip() else "not set")
    return df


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
