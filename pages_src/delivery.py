"""Delivery choices at the top of the Indent page: day, city, customer, store, time."""
from __future__ import annotations

from html import escape

from datetime import date, time

import streamlit as st

from core import config, indents
from core.masters import Masters
from core.sheets import SheetError
from pages_src import common, state


def _rev() -> int:
    return st.session_state.get("w_rev", 0)


def _bump() -> None:
    st.session_state["w_rev"] = _rev() + 1


def _k(name: str) -> str:
    return f"w_{name}_{_rev()}"


def _clear_items(reason: str) -> None:
    if state.get()["lines"]:
        state.set_lines([], structural=True)
        common.flash("warning", f"{reason} changed, so the items added so far were cleared. "
                                "SKU names are mapped per city and customer.")


def _index(options: list[str], value: str) -> int | None:
    return options.index(value) if value in options else None


def _slots() -> list[str]:
    start, end = config.delivery_window()
    out = []
    for h in range(24):
        for mm in (0, 30):
            t = f"{h:02d}:{mm:02d}"
            if start <= t <= end:
                out.append(t)
    return out


TIME_SLOTS = _slots()  # 12:00 AM ... 11:30 PM in 30-minute steps (15 Dec: whole day)


def parse_time(text: str) -> str | None:
    """'6:45 pm', '18:45', '6.45PM', '645 pm', '7 am', '0730' -> 'HH:MM'; None if not a time."""
    import re

    t = str(text or "").strip().lower().replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", t)
    if not m:
        return None
    h, mins, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if mins > 59:
        return None
    if ampm:
        if not 1 <= h <= 12:
            return None
        h = (h % 12) + (12 if ampm == "pm" else 0)
    elif h > 23:
        return None
    return f"{h:02d}:{mins:02d}"


def _on_time(key: str) -> None:
    raw = st.session_state.get(key)
    if raw in (None, ""):
        state.set_header_field("expected_time", "")
        return
    parsed = raw if raw in TIME_SLOTS else parse_time(raw)
    start, end = config.delivery_window()
    if parsed is None:
        common.flash("error", f"'{raw}' is not a time. Type it like 6:45 PM or 18:45, "
                              "or pick a slot from the list.")
    elif not start <= parsed <= end:
        common.flash("error", f"{fmt_slot(parsed)} is outside delivery hours "
                              f"({fmt_slot(start)} to {fmt_slot(end)}).")
    else:
        state.set_header_field("expected_time", parsed)
    _bump()


def fmt_slot(hhmm: str) -> str:
    """'06:30' -> '06:30 AM'."""
    try:
        return time.fromisoformat(hhmm).strftime("%I:%M %p")
    except ValueError:
        return hhmm


def _my_cities(m: Masters) -> list[str]:
    """Cities this user may place indents in (sales users with cities set)."""
    u = st.session_state.get("user") or {}
    cities = m.cities()
    allowed = {c.casefold() for c in (u.get("cities") or [])}
    if u.get("role") != "owner_full" and allowed:     # Creator: all; Owner / sales: their cities
        cities = [c for c in cities if c.casefold() in allowed]
    return cities


def _drop_stale(m: Masters) -> None:
    """A restored draft may hold a city / customer / store / time that is no
    longer in the sheet. For new indents, clear those so the lists match."""
    ind = state.get()
    if ind["mode"] == "edit":
        return
    h = ind["header"]
    dropped = []
    if h.get("city") and h["city"] not in _my_cities(m):
        dropped.append(h["city"])
        h.update(city="", customer="", store="")
    if h.get("customer") and h["customer"] not in _my_customers(m, h.get("city", "")):
        dropped.append(h["customer"])
        h.update(customer="", store="")
    if h.get("store") and h["store"] not in _my_stores(m, h.get("city", ""), h.get("customer", "")):
        dropped.append(h["store"])
        h["store"] = ""
    start, end = config.delivery_window()
    t = h.get("expected_time")
    if t and (parse_time(t) != t or not start <= t <= end):
        h["expected_time"] = ""  # invalid or outside delivery hours (typed in-range times are kept)
    if dropped:
        if ind["lines"]:
            state.set_lines([], structural=True)
        state.mark_dirty(force=True)
        _bump()
        st.info("Your saved draft used " + ", ".join(dropped)
                + ", which is no longer in the Google Sheet, so it was cleared. Please choose again.")


def _open_existing(indent_id: str) -> None:
    df = indents.read_lines(fresh=True)
    cur = indents.snapshot(df, indent_id)
    if cur is None:
        return
    state.open_for_edit(cur, None, created_at=indents.created_at(df, indent_id))
    common.flash("info", f"{indent_id} opened for editing. Change what you need, then press Update indent.")


def _duplicate_notice(hdr) -> bool:
    """Warn (and return True) when this store already has an indent that day."""
    if not (hdr.delivery_date and hdr.store):
        return False
    try:
        df = indents.read_lines()
    except SheetError:
        return False
    ind = state.get()
    dup = indents.find_duplicate(df, hdr, exclude_id=ind["indent_id"] if ind["mode"] == "edit" else "")
    if not dup:
        return False
    cur = indents.snapshot(df, dup)
    st.warning(indents.duplicate_message(dup, hdr))
    if cur is not None and cur.status == "Submitted" and indents.can_edit(cur.header.delivery_date,
                                                                          customer=cur.header.customer):
        st.button(f"Edit {dup}", icon=":material/edit:", on_click=_open_existing, args=(dup,),
                  type="primary",
                  help="Opens the existing indent; anything entered here for a new indent is replaced.")
    else:
        st.caption(f"{dup} can no longer be edited (locked, frozen with a PO or past its cutoff).")
    return True


def _my_stores(m: Masters, city: str, customer: str) -> list[str]:
    """Stores of this city + customer the user may use (store-limited sales users)."""
    stores = m.stores_for(city, customer) if city and customer else []
    names = {" ".join(x.split()).casefold() for x in config.facilities(city)}
    stores = [x for x in stores if " ".join(x.split()).casefold() not in names]
    if typed_store(city):       # Mumbai: the stand-in "Zepto - Mumbai" names are never delivery points
        stores = [x for x in stores if not _placeholder(x, customer, city)]
    u = st.session_state.get("user") or {}
    allowed = {x.casefold() for x in (u.get("stores") or [])}
    if u.get("role") not in ("owner", "owner_full") and allowed:
        stores = [x for x in stores if " ".join(x.split()).casefold() in allowed]
    # 11 Dec (user): a facility name is never a Cux delivery point, at Spar / Fusion Huskur too
    new = new_party()
    if new and _same(new["city"], city) and _same(new["customer"], customer) and \
            not any(_same(x, new["store"]) for x in stores):
        stores = stores + [new["store"]]
    return stores


NEW_PARTY = "mt_new_party"


def _facility(city: str) -> str:
    """The facility chosen on Create indent ('' when the city has none)."""
    facs = config.facilities(city)
    if not facs:
        return ""
    cur = state.header().facility
    return cur if cur in facs else config.default_facility(city)


def _same(a, b) -> bool:
    return " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()


def new_party() -> dict | None:
    """A customer / store typed on Create indent (20 Nov), not in the sheet yet: it is
    added to the Customer List when the indent is submitted."""
    return st.session_state.get(NEW_PARTY)


def _my_customers(m: Masters, city: str) -> list[str]:
    """Customers that have at least one store this user may use (all, if unrestricted)."""
    customers = m.customers(city) if city else []
    only = config.typed_store_customers(city) if typed_store(city) else []
    if only:   # Mumbai: just these customers, in this order
        customers = [next((c for c in customers if _same(c, x)), x) for x in only]
    u = st.session_state.get("user") or {}
    if u.get("role") not in ("owner", "owner_full") and u.get("stores"):
        customers = [c for c in customers if _my_stores(m, city, c)]
    new = new_party()
    if new and _same(new["city"], city) and not any(_same(c, new["customer"]) for c in customers):
        customers = customers + [new["customer"]]
    return customers


NEW_DONE = "mt_new_party_done"


def _preview_html(hdr, point: str) -> str:
    """City / facility / customer / delivery point, as one bordered card."""
    rows = [("City", hdr.city)] + ([("Dispatch facility", hdr.facility)] if hdr.facility else []) + \
           [("Customer", hdr.customer), ("Delivery point", point or "—")]
    body = "".join(f"<div style='display:flex;gap:10px;padding:3px 0'><span style='width:140px;color:#667'>"
                   f"{escape(a)}</span><b>{escape(str(b or ''))}</b></div>" for a, b in rows)
    return f"<div style='border:1px solid #d8dde6;border-radius:8px;padding:8px 12px;margin-bottom:8px'>{body}</div>"


@st.dialog("Add store location")
def _new_party_dialog(m: Masters) -> None:
    """15 Dec (user): the customer is the one picked (shown, not typed); type the delivery point, see what
    will be made, Create closes the window and the new point is picked for this indent."""
    hdr = state.header()
    st.markdown(f"**Customer**  \n{escape(hdr.customer)}")
    store = " ".join(str(st.text_input("Delivery point name", key=_k("new_store"),
                                       placeholder=f"e.g. {hdr.customer} - {hdr.city.replace('PTP', '').strip()}")
                         or "").split())
    known = list(m.stores_for(hdr.city, hdr.customer))
    same = next((x for x in known if _same(x, store)), "") if store else ""
    st.markdown("**Preview**")
    st.markdown(_preview_html(hdr, same or store), unsafe_allow_html=True)
    if not store:
        st.caption("Type the name and press Enter to see it here.")
    elif same:
        st.info(f"'{same}' is already a delivery point of {hdr.customer}: it will just be picked.")
    else:
        st.caption("New: it is added to the Customer List when this indent is submitted.")
    c = st.columns(2)
    if c[0].button("Create", type="primary", width="stretch", key=_k("new_use"), disabled=not store):
        if same:
            st.session_state.pop(NEW_PARTY, None)
        else:
            st.session_state[NEW_PARTY] = {"city": hdr.city, "customer": hdr.customer, "store": store}
        state.set_header_field("store", same or store)
        st.session_state[NEW_DONE] = (same or store, hdr.customer, bool(same))
        _bump()
        st.rerun()
    if c[1].button("Cancel", width="stretch", key=_k("new_cancel")):
        st.rerun()


def _new_party_box(hdr, m: Masters) -> None:
    """＋ Add store location: opens the window above (a customer must be picked first)."""
    if st.button("＋ Add store location", key=_k("new_open"), disabled=not hdr.customer,
                 help=None if hdr.customer else "Pick the customer first"):
        _new_party_dialog(m)
    done = st.session_state.pop(NEW_DONE, None)
    if done:
        name, cust, existed = done
        st.success(f"Delivery point **{name}** {'picked' if existed else 'created'} for {cust}. "
                   "Add the items below and submit the indent.", icon=":material/check_circle:")
        st.markdown(_preview_html(hdr, name), unsafe_allow_html=True)


DAY_PICKED = "delivery_day_picked"     # the delivery day the user clicked


def typed_store(city: str) -> bool:
    """Mumbai (25 Nov): the store is typed, not picked from the Customer List."""
    return " ".join(str(city or "").split()).casefold() in config.typed_store_cities()


def _placeholder(store: str, customer: str, city: str) -> bool:
    """'Zepto - Mumbai': the stand-in stores added on 18 Nov, never offered."""
    word = str(city or "").replace("PTP", "").strip()
    return _same(store, f"{customer} - {word}") or _same(store, f"{customer} - {city}")


def _on_typed_store(key: str, stores: list[str]) -> None:
    hdr = state.header()
    val = " ".join(str(st.session_state.get(key) or "").split())
    if not val or _same(val, hdr.store):
        return
    new = new_party()
    typed_before = new and _same(new["city"], hdr.city) and _same(new["customer"], hdr.customer) \
        and _same(new["store"], val)
    known = next((x for x in stores if _same(x, val)), None)
    if known and not typed_before:
        st.session_state.pop(NEW_PARTY, None)     # a store already in the Customer List
        state.set_header_field("store", known)
    else:   # new name: saved to the Customer List on Submit (items._add_new_party)
        st.session_state[NEW_PARTY] = {"city": hdr.city, "customer": hdr.customer, "store": val}
        state.set_header_field("store", val)
    _bump()


def _typed_store_box(m: Masters, hdr, stores: list[str], label) -> None:
    """Store typed by the user; names saved before are offered."""
    opts = [x for x in stores if not _placeholder(x, hdr.customer, hdr.city)]
    if hdr.store and hdr.store not in opts:
        opts = opts + [hdr.store]
    k = _k("store_typed")
    st.selectbox("Cux Delivery Point", opts, index=_index(opts, hdr.store), key=k,
                 format_func=label, accept_new_options=True,
                 placeholder="Type the store name, or pick one used before",
                 on_change=_on_typed_store, args=(k, opts))
    if not opts:
        st.caption("Type the store name and press Enter. It is saved when you submit, "
                   "and offered here next time.")


def _date_options() -> list[str]:
    """Delivery days offered: today (until its 11 PM cutoff) and tomorrow; a
    correction keeps its own date in the list."""
    lo, hi = indents.delivery_bounds()
    days = []
    d = lo
    while d <= hi:
        if d < config.now_ist().date() or indents.can_edit(d.isoformat()):
            days.append(d.isoformat())
        d = date.fromordinal(d.toordinal() + 1)
    keep = state.keep_date()
    if keep and keep not in days:
        days = [keep] + days
    return days


def _fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d:%a %d %b}"       # 6 Dec (user): the date with its weekday, no Today / Tomorrow


def _on_pick(key: str, field: str) -> None:
    """Pill / segmented control changed."""
    new = st.session_state.get(key) or ""
    hdr = state.header()
    old = getattr(hdr, field)
    if new == old:
        return
    state.set_header_field(field, new)
    if field == "delivery_date":
        st.session_state[DAY_PICKED] = new        # picked by the user: it stays
    if field == "city":
        state.set_header_field("facility", "")
        state.set_header_field("customer_city", "")
        state.set_header_field("customer", "")
        state.set_header_field("store", "")
        _clear_items("City")
    elif field == "facility":
        state.set_header_field("customer", "")
        state.set_header_field("store", "")
        _clear_items("Facility")
    elif field == "customer":
        state.set_header_field("store", "")
        _clear_items("Customer")
    _bump()


def _placed_map(day: str, city: str, customer: str) -> dict[str, tuple[str, str]]:
    """store -> (indent_id, status) for indents already placed that day."""
    if not (day and city and customer):
        return {}
    try:
        cur = indents.current_rows(indents.read_lines())
    except SheetError:
        return {}
    if cur.empty:
        return {}
    norm = lambda v: " ".join(str(v).split()).casefold()  # noqa: E731
    sub = cur[(cur["delivery_date"].astype(str) == day) & (cur["city"].map(norm) == norm(city))
              & (cur["customer"].map(norm) == norm(customer))]
    if config.facility_split(city) and "facility" in sub.columns:   # 11 Dec: only this facility's indents
        mine = norm(_facility(city))
        sub = sub[[norm(config.facility_of(city, x)) == mine for x in sub["facility"]]]
    out = {}
    for r in sub.drop_duplicates("indent_id").itertuples():
        out[norm(r.store)] = (r.indent_id, r.status)
    return out


def render(m: Masters) -> bool:
    """Delivery choices at the top of the Indent page, as pill buttons.
    Returns True when date, city, customer and store are chosen and the store
    has no other indent that day (then the items section is shown)."""
    _drop_stale(m)
    hdr = state.header()
    ind = state.get()

    with st.container(border=True, key="mt_delivery_card"):
        if ind["mode"] == "edit":
            # a saved indent keeps its day, city, customer and store; only the time can change
            st.markdown(
                "<div class='mt-strip'>"
                f"<span><b>Delivery</b>{escape(_fmt_day(hdr.delivery_date))}</span>"
                f"<span><b>City</b>{escape(hdr.city)}</span>"
                + (f"<span><b>Facility</b>{escape(config.facility_of(hdr.city, hdr.facility))}</span>"
                   if config.facilities(hdr.city) else "") +
                f"<span><b>Customer</b>{escape(hdr.customer)}</span>"
                f"<span><b>Store</b>{escape(hdr.store)}</span>"
                + (f"<span><b>Customer city</b>{escape(hdr.customer_city)}</span>"
                   if hdr.customer_city and _ckey(hdr.customer_city) != _ckey(hdr.city) else "")
                + "</div>", unsafe_allow_html=True)
            st.caption("🔒 Delivery day, city, customer and store of a saved indent cannot be changed.")
        else:
            # 1. Delivery day
            days = _date_options()
            if hdr.delivery_date and hdr.delivery_date not in days:
                state.set_header_field("delivery_date", "")
                hdr = state.header()
            # 26 Dec (user): from 8 PM a new indent opens on tomorrow. A day nobody clicked (also one of a saved draft)
            # moves on with the clock until a store is picked; a clicked day, or an indent being filled, stays.
            want = indents.default_day(days)
            auto = not hdr.store and st.session_state.get(DAY_PICKED) != hdr.delivery_date
            if want and (not hdr.delivery_date or (auto and hdr.delivery_date < want)):
                if hdr.delivery_date:
                    _bump()
                state.set_header_field("delivery_date", want)
                st.session_state.pop(DAY_PICKED, None)
                hdr = state.header()
            k = _k("day")
            st.segmented_control("Delivery date", days, default=hdr.delivery_date or None, key=k,
                                 format_func=_fmt_day, on_change=_on_pick, args=(k, "delivery_date"))
            today = config.now_ist().date()
            if today.isoformat() not in days:
                st.caption(f"Orders for today closed at {indents.deadline_text(today.isoformat())[-8:]}. "
                           "Next delivery day is shown.")
            elif config.now_ist().hour >= config.next_day_from_hour():
                h = config.next_day_from_hour()
                clock = f"{h % 12 or 12} {'PM' if h >= 12 else 'AM'}"
                if hdr.delivery_date == today.isoformat():
                    st.warning(f"This indent is for **today, {_fmt_day(hdr.delivery_date)}**. After {clock}, orders are "
                               "normally for the next day.")
                else:
                    st.caption(f"After {clock}, new indents open on the next day. For today, pick "
                               f"{_fmt_day(today.isoformat())} (open until {indents.deadline_text(today.isoformat())[-8:]}).")

            # 2. City (only asked when the user has more than one)
            cities = _my_cities(m)
            if hdr.city and hdr.city not in cities and ind["mode"] == "edit":
                cities = cities + [hdr.city]
            if not cities:
                st.warning("No city is available to you yet. Ask the indent owner to check your access.")
                return False
            if len(cities) == 1 and hdr.city != cities[0]:
                _on_pick_value("city", cities[0])
                hdr = state.header()
            if len(cities) > 1:
                k = _k("city")
                st.pills("Dispatch City", cities, default=hdr.city or None, key=k, on_change=_on_pick,
                         args=(k, "city"))
            else:
                st.markdown(f"<span class='mt-muted'>City</span>&nbsp; <b>{cities[0]}</b>",
                            unsafe_allow_html=True)

            # 2b. Facility (27 Nov; only cities that have facilities)
            facs = config.facilities(hdr.city)
            if facs:
                if hdr.facility not in facs:
                    state.set_header_field("facility", config.default_facility(hdr.city))
                    hdr = state.header()
                k = _k("facility")
                st.pills("Dispatch Facility", facs, default=hdr.facility, key=k, on_change=_on_pick,
                         args=(k, "facility"))
            elif hdr.facility:
                state.set_header_field("facility", "")
                hdr = state.header()
            direct = config.is_direct_facility(hdr.facility)

            # 3. Customer city (6 Dec order: city -> facility -> customer city -> customer -> delivery point)
            _customer_city_box(state.header(), m)
            hdr = state.header()

            # 4. Customer
            customers = _my_customers(m, hdr.city)
            only = config.facility_customers(hdr.facility)          # 25 Dec: SL Veggies -> only SL Veggies
            if only:
                customers = [next((c for c in customers if _same(c, x)), x) for x in only]
                if ind["mode"] != "edit" and not hdr.customer and len(customers) == 1:
                    state.set_header_field("customer", customers[0])
                    hdr = state.header()
            if hdr.customer and hdr.customer not in customers and ind["mode"] == "edit":
                customers = customers + [hdr.customer]
            k = _k("customer")
            st.pills("Customer", customers, default=hdr.customer or None, key=k, on_change=_on_pick,
                     args=(k, "customer"), disabled=not hdr.city)

            # 4. Delivery point (shows which ones already have an indent that day)
            # 8 Dec (user): a store name can be picked / added in every city and facility.
            # 11 Dec (user): the facility itself is never a delivery point (Spar / Fusion Huskur too).
            if direct and not typed_store(hdr.city) and ind["mode"] != "edit" and hdr.store != "" and not hdr.customer:
                state.set_header_field("store", "")
                hdr = state.header()
            if hdr.customer:
                stores = _my_stores(m, hdr.city, hdr.customer)
                fixed = config.facility_stores(hdr.facility) if ind["mode"] != "edit" else []
                if fixed:           # 25 Dec (user): SL Veggies, Ratnadeep at SL Veggies; the first is the default
                    sheet = m.stores_for(hdr.city, hdr.customer)
                    fixed = [next((x for x in sheet if _same(x, f)), f) for f in fixed]
                    stores = fixed + [x for x in stores if not any(_same(x, f) for f in fixed)]
                    if not hdr.store:
                        state.set_header_field("store", fixed[0])
                        hdr = state.header()
                    pick = next((f for f in fixed if _same(f, hdr.store)), "")
                    if pick and not any(_same(x, pick) for x in sheet):     # saved to the Customer List on Submit
                        st.session_state[NEW_PARTY] = {"city": hdr.city, "customer": hdr.customer, "store": pick}
                # 28 Dec (user): a customer with only one delivery point gets it by itself; several = picked by hand
                if (len(stores) == 1 and not hdr.store and ind["mode"] != "edit"
                        and not config.company_file_customer(hdr.customer)):
                    state.set_header_field("store", stores[0])
                    hdr = state.header()
                placed = _placed_map(hdr.delivery_date, hdr.city, hdr.customer)
                mine = ind["indent_id"] if ind["mode"] == "edit" else ""

                def store_label(x: str) -> str:
                    info = placed.get(" ".join(x.split()).casefold())
                    if not info or info[0] == mine:
                        return x
                    return f"{x}  ✓ {'PO done' if info[1] == 'Frozen' else 'placed'}"

                if stores:
                    k = _k("store")
                    st.pills("Cux Delivery Point", stores, default=hdr.store or None, key=k, format_func=store_label,
                             on_change=_on_pick, args=(k, "store"))
                elif config.company_file_customer(hdr.customer):      # 26 Dec: VH WAYKAR
                    st.info("Upload the indent file below: each company in it becomes a delivery point. "
                            "Or use ＋ Add store location.")
                else:
                    st.info(f"No delivery point for {hdr.customer} in {hdr.city} yet: use ＋ Add store location.")
            if hdr.city and ind["mode"] != "edit":
                _new_party_box(hdr, m)

        # 5. Expected delivery time: the store's usual time (Delivery times page) when none is set yet
        if hdr.store and not hdr.expected_time and ind["mode"] != "edit":
            from core import store_settings
            usual = store_settings.time_for(None, hdr.city, hdr.customer, hdr.store)
            if usual:
                state.set_header_field("expected_time", usual)
                hdr = state.header()
        c5, c6 = st.columns([1, 2])
        k = _k("time")
        slots = TIME_SLOTS if hdr.expected_time in TIME_SLOTS or not hdr.expected_time \
            else TIME_SLOTS + [hdr.expected_time]
        c5.selectbox("Expected delivery time", slots, index=_index(slots, hdr.expected_time), key=k,
                     format_func=fmt_slot, placeholder="Pick a slot or type e.g. 6:45 PM",
                     accept_new_options=True, on_change=_on_time, args=(k,),
                     help="Between 10:00 AM and 8:00 PM. Pick a 30-minute slot, or type a time "
                          "(6:45 PM, 18:45) and press Enter")
        if ind["mode"] == "edit" and ind.get("po_fix"):
            c6.caption("Correcting this indent to match the customer's PO (allowed after the cutoff).")
        elif hdr.delivery_date:
            c6.caption(f"Edits allowed until **{indents.deadline_text(hdr.delivery_date, hdr.customer)}**.")

    hdr = state.header()
    if not (hdr.delivery_date and hdr.city and hdr.customer and hdr.store):
        return False
    if _duplicate_notice(hdr):
        return False
    return True


def _ckey(v) -> str:
    return " ".join(str(v or "").split()).casefold()


def _customer_city_box(hdr, m: Masters | None = None) -> None:
    """5 Dec (user): 'Customer city' after the store, only in cities set up for inter-city indents
    (secret `customer_cities`). Default = the indent's own city; another city makes it inter-city: the
    warehouse picks where each line's stock comes from (Batching sheet → Take from)."""
    opts = config.customer_cities(hdr.city)
    if not opts and hdr.city and m is not None:
        # 25 Dec (user): Cux City pills in every city; only the dispatch city itself unless other cities are
        # named for it in `customer_cities` (Mumbai: Ahmedabad, Pune; Hyderabad: Vijayawada)
        opts = [" ".join(str(hdr.city).split())]
    if not opts:        # 6 Dec: customer city is picked before the customer
        if hdr.customer_city:
            state.set_header_field("customer_city", "")
        return
    cur = hdr.customer_city if hdr.customer_city in opts else opts[0]
    if hdr.customer_city != cur:
        state.set_header_field("customer_city", cur)
    k = _k("customer_city")
    st.pills("Cux City", opts, default=cur, key=k, on_change=_on_pick, args=(k, "customer_city"))
    if _ckey(cur) != _ckey(hdr.city):
        st.markdown(f"<div class='mt-strip'><span><b>Inter-city</b>{escape(hdr.city)} → {escape(cur)}</span>"
                    "<span><b>Stock</b>the warehouse picks where each item is taken from</span>"
                    f"<span><b>Transfer</b>{escape(hdr.city)} sends it on the Inter-city transfer page</span></div>",
                    unsafe_allow_html=True)


def _on_pick_value(field: str, value: str) -> None:
    if getattr(state.header(), field) != value:
        state.set_header_field(field, value)
        _bump()
