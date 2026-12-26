"""Reads settings from Streamlit secrets with safe defaults.

Works outside a running Streamlit app too (tests), where secrets are empty.
"""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from core.schema import TIMEZONE

IST = ZoneInfo(TIMEZONE)


def _secrets() -> dict:
    try:
        import streamlit as st
        return dict(st.secrets)
    except Exception:  # no secrets.toml, or not running inside Streamlit
        return {}


def get(key: str, default=None):
    return _secrets().get(key, default)


LIVE_SHEET_ID = "1cxOtb4Q4CQsgkYzdnCgetsQsibKFlpmzsKeV6yUoTuA"


def trial_copy() -> bool:
    """Secret `trial_copy = true`: the trial app (15 Dec: branch `trial` of this repo). E-mails, PO alerts and the
    ops-sheet sync are switched off, it refuses to run on the live Google Sheet, and it copies the live data into
    its own sheet every hour (core/trial_mirror.py). Never set on the live app."""
    return str(get("trial_copy", "") or "").strip().lower() in {"1", "true", "yes", "on"}


def sheet_id() -> str:
    """Accepts either `sheet_id` or a full `sheet_url` in secrets."""
    conn = dict(get("connections") or {}).get("gsheets") or {}
    raw = str(get("sheet_id", "") or get("sheet_url", "") or dict(conn).get("spreadsheet", "") or "").strip()
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", raw)
    return m.group(1) if m else raw


def _raw_service_account() -> tuple[dict | None, str]:
    """The service account from the secrets, in any of three forms:
    1. gcp_service_account_json = the whole JSON key file pasted as text
    2. [gcp_service_account] with one line per field
    3. [connections.gsheets] (the st-gsheets-connection layout)
    Returns (info or None, error text)."""
    import json

    raw = get("gcp_service_account_json")
    if raw:
        try:
            info = json.loads(str(raw))
        except json.JSONDecodeError as e:
            return None, ("`gcp_service_account_json` is not valid JSON (line "
                          f"{e.lineno}). Paste the whole key file between the triple quotes.")
        return (info if isinstance(info, dict) else None), ""
    info = get("gcp_service_account")
    if info:
        return dict(info), ""
    conn = (get("connections") or {})
    gs = dict(conn).get("gsheets") if conn else None
    if gs:
        return {k: v for k, v in dict(gs).items() if k not in ("spreadsheet", "worksheet")}, ""
    return None, ""


def service_account_info() -> dict | None:
    info, _ = _raw_service_account()
    if not info or not info.get("private_key") or not info.get("client_email"):
        return None
    return info


_SA_REQUIRED = ("type", "project_id", "private_key", "client_email", "token_uri")


def google_status() -> tuple[bool, str]:
    """(connected_config_ok, reason). Explains why the app would fall back to
    local mode, so a missing secret is never silent."""
    if not sheet_id():
        return False, "`sheet_id` is missing from the app secrets."
    info, err = _raw_service_account()
    if err:
        return False, err
    if not info:
        return False, ("The service account key is missing from the app secrets "
                       "(add `gcp_service_account_json` with the key file, see README).")
    missing = [k for k in _SA_REQUIRED if not str(info.get(k, "")).strip()]
    if missing:
        return False, "The service account key is missing: " + ", ".join(missing) + "."
    if "BEGIN PRIVATE KEY" not in str(info.get("private_key", "")):
        return False, "`private_key` in the service account key does not look like a key (paste it whole)."
    return True, ""


def secret_names() -> list[str]:
    """Names (never values) of the top-level secrets, to help fix setup."""
    return sorted(_secrets().keys())


DEFAULT_APPLE_VARIETIES = ["Gala", "Granny Smith", "Queen", "RD", "Pink Lady", "Crispy Pink",
                           "Braeburn", "Sonya", "Fuji", "Jazz", "Envy", "Honey Crisp", "Cosmic Crisp", "Shimla"]


def ask_variety_parents() -> list[str]:
    """24 Nov: fruits whose variety must be chosen on Create indent when nothing maps it (Mandarin /
    Orange take their list from the New Mapping Parent tab). Secret `ask_variety_parents`."""
    v = get("ask_variety_parents", ["Apple"])      # 24 Nov 10 AM (user): only Apple asks
    return [str(x) for x in (v if isinstance(v, (list, tuple)) else [v])]


def variety_parents() -> list[str]:
    """Only these parent SKUs ask for a variety (default: Apple)."""
    v = get("variety_parents", ["Apple"])
    return [str(x) for x in (v if isinstance(v, (list, tuple)) else [v])]


def delivery_days_ahead() -> int:
    """Latest delivery date = today + this many days (default 1: T and T+1)."""
    try:
        return max(0, int(get("delivery_days_ahead", 1)))
    except (TypeError, ValueError):
        return 1


def delivery_window() -> tuple[str, str]:
    """Earliest and latest expected delivery time (HH:MM). 15 Dec (user): the whole day, every city,
    in 30-minute slots (was 10 AM-8 PM). Secrets `delivery_from` / `delivery_to` still win."""
    return str(get("delivery_from", "00:00")), str(get("delivery_to", "23:59"))


def po_drive_folder_id() -> str:
    """Google Drive folder (in a Shared drive) where uploaded PO PDFs are kept.
    Empty: only the file name is recorded."""
    raw = str(get("po_drive_folder_id", "") or "").strip()
    import re as _re
    m = _re.search(r"/folders/([a-zA-Z0-9_-]+)", raw)
    return m.group(1) if m else raw


def show_spec() -> bool:
    """Origin / size are not used for now (set show_spec = true to bring them back)."""
    return bool(get("show_spec", False))


def edit_cutoff_days() -> int:
    """Days after the DELIVERY date on which editing closes (0 = on the delivery date)."""
    try:
        return int(get("edit_cutoff_days", 0))
    except (TypeError, ValueError):
        return 0


def edit_cutoff_hour() -> int:
    try:
        return min(23, max(0, int(get("edit_cutoff_hour", 23))))
    except (TypeError, ValueError):
        return 23


def next_day_from_hour() -> int:
    """26 Dec (user): from this hour (IST, default 8 PM) a new indent opens on tomorrow's date; today can still be
    picked until its cutoff (11 PM). Secret `next_day_from_hour`; 24 = never."""
    try:
        return min(24, max(0, int(get("next_day_from_hour", 20))))
    except (TypeError, ValueError):
        return 20


def customer_cutoff_hours() -> dict[str, int]:
    """Per-customer edit cutoff hour on the delivery day (IST), overriding
    `edit_cutoff_hour`. Default: none (every customer, Zepto too, closes at
    `edit_cutoff_hour`; Zepto was 1 AM until 18 Nov). Secret `customer_cutoff_hours`,
    e.g. {Zepto = 1}."""
    v = get("customer_cutoff_hours", {})
    try:
        return {str(k).strip().casefold(): min(23, max(0, int(h))) for k, h in dict(v).items()}
    except (TypeError, ValueError):
        return {}


def multi_po_customers() -> set[str]:
    """Customers that may send several POs for one indent (e.g. one per SKU); the
    indent stays open for more POs until someone presses End of POs.
    Secret `multi_po_customers`, default ["Swiggy", "Zepto", "Zomato"] (30 Nov, user: Zepto and Zomato
    also send their POs in parts)."""
    v = get("multi_po_customers", ["Swiggy", "Zepto", "Zomato"])
    v = [v] if isinstance(v, str) else list(v or [])
    return {str(x).strip().casefold() for x in v if str(x).strip()}


def po_window(city: str) -> bool:
    """Cities whose Upload PO window is the common one for EVERY customer: upload a file or type the
    quantities, then **Add PO** (the indent stays open for more POs) or **Add and freeze**; no Freeze /
    End of POs choice in the window. 7 Dec: Mumbai first; **10 Dec (user): every city**. Secret
    `po_window_cities` (words of the city; "*" = every city), default ["*"]."""
    v = get("po_window_cities", ["*"])
    v = [v] if isinstance(v, str) else list(v or [])
    c = " ".join(str(city or "").split()).casefold()
    return bool(c) and any(str(w).strip() == "*" or " ".join(str(w).split()).casefold() in c
                           for w in v if str(w).strip())


def po_window_from(city: str = "") -> str:
    """Delivery date (YYYY-MM-DD) from which `po_window` applies in a city; older indents keep the old
    rules, so no earlier figure changes. Mumbai: secret `po_window_from`, default 2026-12-07. Every other
    city (10 Dec): secret `po_window_from_all`, default 2026-12-10."""
    first = str(get("po_window_from", "2026-12-07") or "")[:10]
    if "mumbai" in str(city or "").casefold():
        return first
    return str(get("po_window_from_all", "2026-12-10") or "")[:10]


PO_NUMBER_CUSTOMERS = ["Swiggy", "Zepto", "Zomato", "Amazon", "Flipkart"]


def po_number_needed(city: str, customer: str) -> bool:
    """PO window: customers whose PO number must be typed (the others may leave it blank; a number they
    type is still saved). Secret `po_number_required` {word of the city or "*": [customers]}; a city's own
    entry wins over "*". Default (user 10 Dec): every city: Swiggy, Zepto, Zomato, Amazon, Flipkart."""
    v = get("po_number_required", {"*": PO_NUMBER_CUSTOMERS}) or {}
    c = " ".join(str(city or "").split()).casefold()
    try:
        items = list(dict(v).items())
    except (TypeError, ValueError):
        return False
    items.sort(key=lambda kv: str(kv[0]).strip() == "*")          # a named city before "*"
    for word, names in items:
        w = " ".join(str(word).split()).casefold()
        if c and (w == "*" or w in c):
            names = [names] if isinstance(names, str) else list(names or [])
            return _first_word_in(customer, {str(n).strip().casefold() for n in names if str(n).strip()})
    return False


def typed_store_cities() -> set[str]:
    """Cities where Create indent shows only the customers and the store is typed by
    the user (25 Nov: Mumbai start). A typed store is saved to the Customer List on
    Submit and offered next time. Secret `typed_store_cities`, default ["PTP Mumbai"]."""
    v = get("typed_store_cities", ["PTP Mumbai"])
    v = [v] if isinstance(v, str) else list(v or [])
    return {" ".join(str(x).split()).casefold() for x in v if str(x).strip()}


def typed_store_customers(city: str) -> list[str]:
    """Customers offered on Create indent in a typed-store city (25 Nov, user: Mumbai =
    Zepto, Swiggy, Zomato). Empty = every customer of the city. Secret
    `typed_store_customers` {city: [customers]}."""
    v = get("typed_store_customers", {"PTP Mumbai": ["Zepto", "Swiggy", "Zomato", "Flipkart", "Amazon",
                                                     "Bigbasket", "Reliance", "Trent", "KPN"]}) or {}   # 6 Dec: + Trent, 7 Dec: + KPN (user)
    key = " ".join(str(city or "").split()).casefold()
    for c, names in dict(v).items():
        if " ".join(str(c).split()).casefold() == key:
            names = [names] if isinstance(names, str) else list(names or [])
            return [" ".join(str(x).split()) for x in names if str(x).strip()]
    return []


def no_po_customers() -> set[str]:
    """Customers that send no PO / PO number (19 Nov: More; orders come in WhatsApp
    groups). Their 'PO' can be a screenshot (PNG/JPG) and the PO qty starts from the
    indent qty. 24 Nov: Metro and Bigbasket too; **Freeze** with no file = the PO.
    Secret `no_po_customers`, default (user 24 Nov 1:46 PM) Amazon, Bigbasket, Reliance, Trent, More,
    Metro: their PO dialog offers **Freeze** (no file) or **Upload PO**. Others: Upload PO only."""
    v = get("no_po_customers", ["Amazon", "Bigbasket", "Reliance", "Trent", "More", "Metro", "Namdhari", "Firstclub"])
    v = [v] if isinstance(v, str) else list(v or [])
    return {str(x).strip().casefold() for x in v if str(x).strip()}


def _first_word_in(customer: str, names: set[str]) -> bool:
    c = " ".join(str(customer or "").casefold().replace("_", " ").replace("-", " ").split())
    return any(c == n or c.startswith(n + " ") for n in names)


def can_freeze(customer: str) -> bool:
    """Freeze without a PO is offered ("Trent Hypermarket" counts as Trent)."""
    return _first_word_in(customer, no_po_customers())


def po_first(customer: str) -> bool:
    """Freeze customers whose dialog starts on Upload PO (secret `po_first_customers`,
    default Amazon: upload their PO when they send one, else type the qty and Freeze)."""
    v = get("po_first_customers", ["Amazon", "Firstclub"])   # 27 Nov (user): Namdhari starts on Freeze
    v = [v] if isinstance(v, str) else list(v or [])
    return _first_word_in(customer, {str(x).strip().casefold() for x in v if str(x).strip()})


def customer_aliases() -> dict[str, list[str]]:
    """Other names a customer's files carry, to check an attached order belongs to
    the chosen customer (19 Nov). Secret `customer_aliases` adds to / replaces these."""
    base = {"Zepto": ["zepto", "kiranakart", "kwpl"],
            "Swiggy": ["swiggy", "instamart", "scootsy", "moksh", "cloudkart", "cloudstore", "jupiterkart"],
            "Zomato": ["zomato"], "Flipkart": ["flipkart"], "Firstclub": ["firstclub", "first club"],
            "Namdhari": ["namdhari"], "More": ["more retail", "more_blr", "more supermarket", "more hyper"],
            "Bigbasket": ["bigbasket", "big basket", "bbnow", "innovative retail"],
            "Reliance": ["reliance retail", "jiomart"], "Amazon": ["amazon"], "Metro": ["metro cash"]}
    try:
        extra = dict(get("customer_aliases", {}) or {})
    except (TypeError, ValueError):
        extra = {}
    for k, v in extra.items():
        base[str(k)] = [str(x).casefold() for x in ([v] if isinstance(v, str) else v)]
    return base


def po_store_prefixes() -> dict[str, str]:
    """Store a PO belongs to by its PO number's first letter (Swiggy: M = WH1, B = WH2).
    Secret `po_store_prefixes`."""
    v = get("po_store_prefixes", {"Swiggy WH1": "M", "Swiggy WH2": "B"})
    try:
        return {str(k): str(p) for k, p in dict(v).items()}
    except (TypeError, ValueError):
        return {}


def show_amounts() -> bool:
    """Line total / order value on the Create indent item list. Off while every price
    is 1 (18 Nov); turn on (secret `show_amounts = true`) once real prices are used."""
    return str(get("show_amounts", "false")).strip().lower() in ("1", "true", "yes", "y")


def read_pictures() -> bool:
    """Attach on Create indent also takes pictures (built-in OCR). Off: the user dropped
    picture reading on 20 Nov (Excel / PDF / Bulk indents instead). Secret `read_pictures`."""
    return str(get("read_pictures", "false")).strip().lower() in ("1", "true", "yes", "y")


def tray_parents() -> list[str]:
    """Parent SKUs packed in trays (shown as 'Tray', not 'Box') on the make-ready
    list. Secret `tray_parents`, default ["Avocado", "Blueberry"]."""
    v = get("tray_parents", ["Avocado", "Blueberry"])
    return [str(x).strip() for x in ([v] if isinstance(v, str) else (v or [])) if str(x).strip()]


def tray_customers() -> list[str]:
    """Customers whose 'Box' is a 'Tray' (1 Box = 1 Tray). Secret `tray_customers`, default ["GT Sale"]."""
    v = get("tray_customers", ["GT Sale"])
    return [str(x) for x in (v if isinstance(v, (list, tuple)) else [v]) if str(x).strip()]


def punnets_per_tray() -> dict[str, int]:
    """Parents sold as punnets whatever the gram size in the name, and how many
    punnets go in one tray. Secret `punnets_per_tray`, default {Blueberry = 12}."""
    v = get("punnets_per_tray", {"Blueberry": 12})
    try:
        return {str(k).strip().casefold(): max(1, int(n)) for k, n in dict(v).items()}
    except (TypeError, ValueError):
        return {"blueberry": 12}


def next_day_customers() -> dict[str, list[str]]:
    """Customers processed the day before delivery (D+1), per city: shown in their own
    section on the Production page (today's order + the next day's order) and left
    out of the main production tables. Secret `next_day_customers`, e.g.
    {Zepto = ["Bangalore"]} (a word of the city name; [] = every city).
    24 Nov (user): OFF — Zepto is shown like every customer (today's orders under today, tomorrow's under
    tomorrow). Only used again when secret `next_day_on = true`."""
    if not get("next_day_on", False):
        return {}
    v = get("next_day_customers", {"Zepto": ["Bangalore"]})
    if isinstance(v, str):
        v = {v: []}
    elif not isinstance(v, dict):
        v = {str(x): [] for x in (v or [])}
    return {str(k).strip(): [str(c).strip() for c in (cs or []) if str(c).strip()]
            for k, cs in dict(v).items() if str(k).strip()}


def owner_email() -> str:
    return str(get("owner_email", "") or "").strip().lower()


def owner_initial_pin() -> str:
    return str(get("owner_initial_pin", "") or "").strip()


def pin_pepper() -> str:
    # Secret mixed into every PIN hash, so a copy of the Access tab alone is
    # not enough to guess PINs offline. Keep it stable once users exist.
    return str(get("pin_pepper", "") or "dev-only-pepper-change-me")


def master_cache_seconds() -> int:
    """How long Google Sheet master data (SKUs, stores, varieties, access) is
    kept before it is read again: `master_refresh_minutes` (default 5)."""
    try:
        return max(60, int(float(get("master_refresh_minutes", 5)) * 60))
    except (TypeError, ValueError):
        return 300


def session_hours() -> int:
    """How long a sign-in lasts (refresh / closing the tab keeps you in); after
    that the PIN is asked again. `session_hours` (default 24); an old
    `session_days` setting still works."""
    try:
        if get("session_hours", None) not in (None, ""):
            return max(1, int(float(get("session_hours"))))
        if get("session_days", None) not in (None, ""):
            return max(1, int(float(get("session_days")))) * 24
    except (TypeError, ValueError):
        pass
    return 24


def now_ist() -> datetime:
    return datetime.now(IST).replace(microsecond=0)


def now_iso() -> str:
    return now_ist().isoformat()


def _ckey(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def city_customers(city: str) -> list[str]:
    """25 Dec (user): the customers offered on Create indent in a city that has none in the sheet yet (Pune:
    Swiggy, Zomato, Zepto, Reliance; no Namdhari / Firstclub; VH WAYKAR added 26 Dec). Secret `city_customers` {word of the city: [..]}."""
    got = _by_city_word("city_customers", {"Pune": ["Swiggy", "Zomato", "Zepto", "Reliance", "VH WAYKAR"]}, city)
    return [str(c).strip() for c in (got or []) if str(c).strip()]


def company_file_customer(customer: str) -> bool:
    """26 Dec (user): a customer whose order file has a COMPANY NAME column (VH WAYKAR, Pune): every company is a
    delivery point with its own indent. Secret `company_file_customers`."""
    v = get("company_file_customers", ["VH WAYKAR"])
    v = [v] if isinstance(v, str) else list(v or [])
    return bool(_ckey(customer)) and _ckey(customer) in {_ckey(x) for x in v}


def facility_customers(facility: str) -> list[str]:
    """25 Dec (user): a facility that serves only its own customers (SL Veggies, Hyderabad: only the customer
    SL Veggies). Secret `facility_customers` {facility: [customers]}; a facility not listed shows every customer."""
    v = get("facility_customers", {"SL Veggies": ["SL Veggies"]})
    try:
        items = dict(v).items()
    except (TypeError, ValueError):
        return []
    f = _ckey(facility)
    for name, cust in items:
        if f and _ckey(name) == f:
            cust = [cust] if isinstance(cust, str) else list(cust or [])
            return [str(c).strip() for c in cust if str(c).strip()]
    return []


def facility_stores(facility: str) -> list[str]:
    """25 Dec (user): delivery points offered at a facility before the Customer List has them (SL Veggies ->
    SL Veggies, Ratnadeep); the first is picked by default, more can be added with + Add store location.
    Secret `facility_stores` {facility: [stores]}."""
    v = get("facility_stores", {"SL Veggies": ["SL Veggies", "Ratnadeep"]})
    try:
        items = dict(v).items()
    except (TypeError, ValueError):
        return []
    f = _ckey(facility)
    for name, xs in items:
        if f and _ckey(name) == f:
            xs = [xs] if isinstance(xs, str) else list(xs or [])
            return [str(x).strip() for x in xs if str(x).strip()]
    return []


def facilities(city: str) -> list[str]:
    """27 Nov (user): facilities of a city, picked on Create indent after the city. Secret
    `facilities` {word of the city: [names]}; the first one is the default (old indents)."""
    v = get("facilities", {"Bangalore": ["PTP_Cheemchandra", "PTP_Spar", "PTP_Fusion_Huskur"],
                         "Mumbai": ["PTP_Nishigandha", "PTP_Satyaraj", "PTP_Hiravathi"],   # Mumbai: user 5 Dec
                         "Chennai": ["PTP_Kern", "PTP_Packhouse"],   # Chennai dispatch facilities: user 12 Dec
                         "Delhi": ["DS Cold Packhouse", "DS Cold Primary"],   # Delhi: user 14 Dec (Primary added 14 Dec night)
                         "Hyderabad": ["Packhouse", "DP World", "Bulk Facility", "SL Veggies"],   # Hyderabad: user 15 Dec
                         "Pune": ["Waykar", "Pune Virtual"],   # Pune: user 25 Dec; Pune Virtual 26 Dec
                         "Coimbatore": ["Sulur", "CBE Bulk"]})   # Coimbatore: user 25 Dec; CBE Bulk 26 Dec
    try:
        items = dict(v).items()
    except (TypeError, ValueError):
        return []
    c = _ckey(city)
    for word, names in items:
        if c and _ckey(word) in c:
            names = [names] if isinstance(names, str) else list(names or [])
            return [str(n).strip() for n in names if str(n).strip()]
    return []


def default_facility(city: str) -> str:
    """26 Dec (user): the facility picked first on Create indent. Secret `default_facility`
    {word of the city: name}, default Chennai = PTP_Packhouse; else the city's first one. The
    order of `facilities` is unchanged, so old rows with a blank facility still count as before."""
    facs = facilities(city)
    if not facs:
        return ""
    v = get("default_facility", {"Chennai": "PTP_Packhouse"})
    try:
        items = dict(v).items()
    except (TypeError, ValueError):
        items = []
    c = _ckey(city)
    for word, name in items:
        if c and _ckey(word) in c:
            for f in facs:
                if _ckey(f) == _ckey(name):
                    return f
    return facs[0]


def direct_facilities() -> set[str]:
    """Facilities with no store step: facility -> customer -> items (the facility is the delivery
    point). Secret `direct_facilities`, default Spar and Fusion Huskur."""
    v = get("direct_facilities", ["PTP_Spar", "PTP_Fusion_Huskur"])   # 5 Dec: Mumbai, no store step yet (user)
    v = [v] if isinstance(v, str) else list(v or [])
    return {_ckey(x) for x in v if str(x).strip()}


def is_direct_facility(name: str) -> bool:
    return bool(_ckey(name)) and _ckey(name) in direct_facilities()


def facility_of(city: str, value="") -> str:
    """The facility of an indent row: its own value, else the city's first facility ('' if none)."""
    s = "" if value is None or (isinstance(value, float) and value != value) else str(value).strip()
    if s:
        return s
    f = facilities(city)
    return f[0] if f else ""


def facility_split(city: str) -> bool:
    """11 Dec (user, Bangalore): the same store can get one indent per facility on a day (Zepto
    Yalachanayakanapura from Cheemasandra and from Fusion). Secret `facility_split_cities`."""
    v = get("facility_split_cities", ["Bangalore", "Chennai"])   # 16 Dec (user): Chennai too (Kern + Packhouse)
    v = [v] if isinstance(v, str) else list(v or [])
    c = _ckey(city)
    return bool(c) and bool(facilities(city)) and any(_ckey(w) and _ckey(w) in c for w in v)


def _by_city_word(key: str, default: dict, city: str) -> list[str]:
    """A secret {word of the city: [names]} -> the names for this city ([] when none)."""
    v = get(key, default)
    try:
        items = dict(v).items()
    except (TypeError, ValueError):
        return []
    c = _ckey(city)
    for word, names in items:
        if c and _ckey(word) in c:
            names = [names] if isinstance(names, str) else list(names or [])
            return [" ".join(str(n).split()) for n in names if str(n).strip()]
    return []


def stock_facilities(city: str) -> list[str]:
    """5 Dec (user): the warehouses stock is taken from, picked by the warehouse per batching line
    ('Take from') and on Pre-Production Actual ('Taken from'). Sales never pick these. Secret
    `stock_facilities` {word of the city: [names]}; the first is the transfer hub."""
    return _by_city_word("stock_facilities", {"Mumbai": ["R Cold", "Unit 5", "Hiravati"]}, city)


def customer_cities(city: str) -> list[str]:
    """5 Dec (user): on Create indent, the city the customer's delivery point is in (Zepto Ahmedabad is
    supplied from Mumbai). The indent's own city first. Secret `customer_cities` {word of the city: [cities]}."""
    got = _by_city_word("customer_cities", {"Mumbai": ["PTP Mumbai", "PTP Ahmedabad", "PTP Pune"],
                                                 "Hyderabad": ["PTP Hyderabad", "PTP Vijayawada"],   # 25 Dec (user)
                                                 "Coimbatore": ["PTP Coimbatore", "PTP Kochi", "PTP Trichy"]}, city)   # 26 Dec (user)
    if not got:
        return []
    own = " ".join(str(city or "").split())
    return [own] + [c for c in got if _ckey(c) != _ckey(own)]


def customer_city_of(city: str, value="") -> str:
    """The customer city of an indent row: its own value, else the indent's city."""
    s = "" if value is None or (isinstance(value, float) and value != value) else " ".join(str(value).split())
    return s or " ".join(str(city or "").split())
