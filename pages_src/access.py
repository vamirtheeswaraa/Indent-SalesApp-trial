"""Owner only: who can sign in, PINs, sheet setup and master-data checks."""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from core import auth, config, importer, masters, who
from core.auth import User
from core.schema import (ACCESS_ACTIVE, ACCESS_REVOKED, OWNER_ROLES, ROLE_OWNER_FULL, ROLE_SALES,
                         ROLES, TABS, role_name)
from core.sheets import SheetError, get_backend
from pages_src import common


def render(user: User) -> None:
    common.show_flash()
    if not user.opens_access:
        st.error("You don't have access to this page.")
        return
    st.markdown("### Access")
    try:
        m = masters.load_masters()
    except SheetError as e:
        common.sheet_error(e)
        m = None

    from pages_src import mail_admin
    full = user.is_full_owner
    names = ["Users & PINs"] + (["E-mails"] if full else []) + ["Add SKUs"] + (["Import indents"] if full else []) \
        + ["Duplicate names", "Sheet setup & checks"]
    tabs = dict(zip(names, st.tabs(names)))
    t_users, t_setup = tabs["Users & PINs"], tabs["Sheet setup & checks"]
    with t_users:
        if m is not None:
            _users(m, user)
    if "E-mails" in tabs:              # Creator only (21 Nov)
        with tabs["E-mails"]:
            if m is not None:
                mail_admin.emails_tab(m, user)
    with tabs["Add SKUs"]:
        from pages_src import add_skus
        add_skus.render(m, user)
    if "Import indents" in tabs:
        with tabs["Import indents"]:
            from pages_src import import_indents
            import_indents.render(m, user)
    with tabs["Duplicate names"]:
        _duplicates(m)
        _variety_check(m)
    with t_setup:
        _setup(m, user)


def _duplicates(m) -> None:
    """The same fruit under several SKU names (or the same name on several rows) per
    customer, to clean up once in All Cux City / New (20 Nov)."""
    from core import bulk_tabs
    if m is None:
        return
    rows = bulk_tabs.duplicate_names(m.sku)
    if not rows:
        st.success("No duplicate SKU names.")
        return
    st.caption(f"{len(rows)} group(s): the same item under several names, or one name on several rows. "
               "Keep one name (the one mapped in the New tab), fix the others in All Cux City.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _variety_check(m) -> None:
    """Apple rows whose variety column disagrees with the variety written in the name
    (New, All Cux City, Mapping Whole); one button writes the name's variety (21 Nov)."""
    from core import variety_fix
    if m is None:
        return
    st.markdown("**Apple variety vs name**")
    if st.button("Check the sheet", key="vf_check"):
        try:
            st.session_state["vf_plan"] = variety_fix.plan(variety_fix.read(get_backend()),
                                                           m.varieties_for("Apple"))
        except SheetError as e:
            common.sheet_error(e)
    rows = st.session_state.get("vf_plan")
    if rows is None:
        return
    if not rows:
        st.success("Every Apple name and its variety agree.")
        return
    st.dataframe(pd.DataFrame(rows).drop(columns="_col"), hide_index=True, width="stretch")
    if st.button(f"Fix {len(rows)} row(s) in the sheet", type="primary", key="vf_fix"):
        try:
            n = variety_fix.apply(get_backend(), rows)
        except SheetError as e:
            common.sheet_error(e, "Not fixed.")
            return
        st.session_state.pop("vf_plan", None)
        masters.clear_cache()
        common.flash("success", f"{n} variety cell(s) set from the name.")
        st.rerun()


# ------------------------------------------------------------------ users

ROLE_HELP = {r: role_name(r) for r in ROLES}   # just the name in the role pickers


def _no_full_owner(acc: pd.DataFrame) -> bool:
    if acc.empty:
        return True
    active = acc[acc["Status"].str.lower() == ACCESS_ACTIVE]
    return not (active["Role"].str.strip().str.lower() == ROLE_OWNER_FULL).any()


def _roles_for(me: User, acc: pd.DataFrame) -> list[str]:
    """Creator: every role. Owner: only Warehouse and Sales (21 Nov). Before the first
    Creator exists, any owner may make one."""
    if me.is_full_owner or _no_full_owner(acc):
        return ROLES
    return [r for r in ROLES if r not in OWNER_ROLES]


ALL = "All cities"


def _city_text(role: str, cities: str) -> str:
    r = str(role or "").strip().lower()
    if r == ROLE_OWNER_FULL or (r in OWNER_ROLES and not str(cities or "").strip()):
        return ALL
    return cities or (ALL if r == "warehouse" else "— (own indents only)")


def _manageable(me: User, acc: pd.DataFrame) -> pd.DataFrame:
    """Users this person may see and edit: Creator all; an Owner only Sales and
    Warehouse users in his cities (and himself, read-only)."""
    if acc.empty or me.is_full_owner:
        return acc
    roles = acc["Role"].astype(str).str.strip().str.lower()
    mine = acc["Email"].map(auth.norm_email) == auth.norm_email(me.email)

    def in_scope(c: str) -> bool:
        cs = auth.parse_cities(c)
        return me.sees_all_cities or not cs or any(me.in_my_cities(x) for x in cs)
    return acc[mine | (~roles.isin(OWNER_ROLES) & acc["City"].map(in_scope))]


def _city_options(m: masters.Masters, me: User, current: list[str] | None = None) -> list[str]:
    allc = [c for c in m.cities() if me.sees_all_cities or me.in_my_cities(c)]
    return list(dict.fromkeys(allc + [c for c in (current or []) if me.sees_all_cities]))


def _pick_cities(key: str, options: list[str], current: list[str], all_now: bool) -> tuple[bool, list[str]]:
    """'All cities' tick + the city list (ignored when ticked)."""
    every = st.checkbox(ALL, value=all_now, key=f"{key}_all")
    picked = st.multiselect("City", options, default=[c for c in current if c in options], key=f"{key}_c",
                            placeholder="Choose one or more cities", disabled=every)
    return every, picked


def _cities_to_save(role: str, every: bool, picked: list[str], options: list[str]) -> list[str]:
    if role == ROLE_OWNER_FULL:
        return []
    if every:
        return [] if role in OWNER_ROLES else list(options)   # Owner: empty = all cities
    return picked


U_CSS = """<style>
[class*="st-key-acc_card_"]{border-radius:12px;padding:16px 18px !important}
.acu-h{font-size:1.1rem;font-weight:700;line-height:1.3;padding-bottom:1.3rem}.acu-s{color:#5F6B65;font-size:.86rem;line-height:1.4}
.acu-empty{border:1px dashed #BFD3C8;border-radius:10px;padding:66px 18px;margin-bottom:1.2rem;text-align:center;color:#5F6B65;font-size:.92rem;line-height:1.5}
.acu-p{background:#F1F7F3;border-radius:10px;padding:12px 14px;margin-bottom:1.2rem;line-height:1.45}.acu-p b{font-size:1.05rem}
.acu-c{display:inline-block;border-radius:99px;padding:1px 10px;font-size:.78rem;font-weight:600;white-space:nowrap}
.acu-c.owner_full{background:#E6DDF7;color:#4B2E8C}.acu-c.owner{background:#D9E8FB;color:#1B4F8F}.acu-c.sales{background:#DDF0D3;color:#2F6218}.acu-c.warehouse{background:#FFE9C7;color:#7A4B00}
.acu-c.ok{background:#DDF0D3;color:#2F6218}.acu-c.off{background:#FBDAD6;color:#96281B}
.acu-w{overflow:auto;max-height:560px;border:1px solid #C9DCC0;border-radius:10px}
.acu-w table{border-collapse:separate !important;border-spacing:0;width:100%;font-size:.9rem;margin:0}
.acu-w th{position:sticky;top:0;background:#EAF3DE;color:#2F6218;text-align:left;padding:9px 12px !important;border:0 !important;border-bottom:1px solid #C9DCC0 !important;white-space:nowrap;z-index:1}
.acu-w td{padding:8px 12px !important;border:0 !important;border-bottom:1px solid #EDF1EE !important;vertical-align:middle}.acu-w tr:last-child td{border-bottom:0 !important}
.acu-w td small{display:block;color:#5F6B65;font-size:.82rem;line-height:1.3}.acu-w .m{color:#5F6B65}
[class*="st-key-acc_pin_"],[class*="st-key-acc_stop_"]{border-top:1px solid #E3EAE6;padding-top:12px !important}
[class*="st-key-mu_stop_"] button{color:#B3261E !important;border-color:#E3B4B0 !important}
@media(max-width:640px){.acu-empty{padding:22px 14px}.acu-w{border:0;max-height:none;overflow:visible}.acu-w table,.acu-w tbody,.acu-w tr,.acu-w td{display:block;width:100%}.acu-w thead{display:none}
.acu-w tr{border:1px solid #C9DCC0;border-radius:10px;padding:10px 12px;margin-bottom:10px}.acu-w td{padding:2px 0 !important;border:0 !important}
.acu-w td[data-l]:before{content:attr(data-l) ": ";color:#5F6B65;font-size:.84rem}}
</style>"""


def _role(r) -> str:
    return str(r or "").strip().lower()


def _chip(cls: str, text: str) -> str:
    return f"<span class='acu-c {cls}'>{escape(text)}</span>"


def _person(row) -> str:
    return str(row.get("Name", "") or "").strip() or who.name_of(row.get("Email", ""))


def _stamp(v) -> str:
    t = pd.to_datetime(str(v or "")[:19], errors="coerce")
    return "" if pd.isna(t) else f"{t.day} {t:%b}, {t.hour % 12 or 12}:{t:%M %p}"


def _users(m: masters.Masters, me: User) -> None:
    """31 Dec (user): two cards, Add a user / Manage a user (starts blank, and blank again after every save); the table
    of all users is under them, for Creators only."""
    acc = _manageable(me, m.access)
    st.markdown(U_CSS, unsafe_allow_html=True)
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(border=True, key="acc_card_add"):
        _add_user(m, me)
    with c2, st.container(border=True, key="acc_card_manage"):
        _manage_user(m, me, acc)
    if me.is_full_owner:
        _user_table(acc)


def _user_table(acc: pd.DataFrame) -> None:
    if acc.empty:
        return
    roles = acc["Role"].map(_role)
    c = st.columns([2, 3], vertical_alignment="bottom", gap="medium")
    c[0].markdown(f"<div class='acu-h' style='margin-top:10px'>All users · {len(acc)}</div>", unsafe_allow_html=True)
    find = c[0].text_input("Find", placeholder="Name, e-mail or city", icon=":material/search:", key="acc_find", label_visibility="collapsed")
    opts = ["all"] + [r for r in ROLES if (roles == r).any()]
    pick = c[1].pills("Role", opts, default="all", key="acc_role", label_visibility="collapsed",
                      format_func=lambda r: f"All · {len(acc)}" if r == "all" else f"{role_name(r)} · {int((roles == r).sum())}") or "all"
    q, rows = " ".join(find.casefold().split()), []
    for r, role in zip(acc.to_dict("records"), roles):
        city = _city_text(role, r.get("City", ""))
        if (pick != "all" and role != pick) or (q and q not in f"{_person(r)} {r['Email']} {city}".casefold()):
            continue
        on = str(r.get("Status", "")).lower() == ACCESS_ACTIVE
        page = "Yes" if role == ROLE_OWNER_FULL or (role in OWNER_ROLES and auth.is_yes(r.get("Admin_Page", ""))) else "–"
        rows.append(f"<tr data-role='{escape(role)}'><td><b>{escape(_person(r))}</b><small>{escape(r['Email'])}</small></td><td>{_chip(role, role_name(role))}</td>"
                    f"<td data-l='City'>{escape(city)}</td><td data-l='Access page'>{page}</td><td>{_chip('ok' if on else 'off', 'Active' if on else 'Stopped')}"
                    f"{'' if r.get('PIN_Hash') else ' ' + _chip('off', 'No PIN')}</td>"
                    f"<td data-l='Last change'><span class='m'>{escape(_stamp(r.get('Updated_At')))} · {escape(who.name_of(r.get('Updated_By', '')) or '–')}</span></td></tr>")
    if not rows:
        st.info("Nobody matches.")
        return
    st.markdown("<div class='acu-w'><table><thead><tr><th>User</th><th>Role</th><th>City</th><th>Access page</th><th>Status</th><th>Last change</th></tr></thead><tbody>"
                + "".join(rows) + "</tbody></table></div>", unsafe_allow_html=True)


def _add_user(m: masters.Masters, me: User) -> None:
    st.markdown("<div class='acu-h'>Add a user</div>", unsafe_allow_html=True)
    rev = st.session_state.get("nu_rev", 0)     # 6 Dec: new boxes after each added user, so the form comes back empty
    c = st.columns(2)
    name = c[0].text_input("Name", key=f"nu_name_{rev}")
    email = c[1].text_input("Work email", placeholder="name@ninjacart.com", key=f"nu_email_{rev}")
    c = st.columns(2)
    role = c[0].selectbox("Role", _roles_for(me, m.access), format_func=ROLE_HELP.get, key=f"nu_role_{rev}")
    pin = c[1].text_input("Initial PIN (4–6 digits)", type="password", max_chars=6, key=f"nu_pin_{rev}")
    options = _city_options(m, me)
    every, cities = (False, []) if role == ROLE_OWNER_FULL else _pick_cities(f"nu{rev}", options, [], False)
    admin = (st.radio("Access page", ["No", "Yes"], horizontal=True, key=f"nu_admin_{rev}") == "Yes"
             if role == "owner" and me.is_full_owner else False)
    if st.button("Add user", icon=":material/person_add:", type="primary", key="nu_add", width="stretch"):
        email_n = auth.norm_email(email)
        if not auth.valid_email(email_n):
            st.error("Enter a valid email.")
        elif auth.access_row(m.access, email_n) is not None:
            st.error("This email is already in the list. Use 'Manage a user'.")
        elif not auth.valid_pin(pin):
            st.error("PIN must be 4 to 6 digits.")
        elif role not in _roles_for(me, m.access):
            st.error("You can't give this role.")
        elif role != ROLE_OWNER_FULL and not every and not cities and not me.sees_all_cities:
            st.error("Choose a city.")
        else:
            save = _cities_to_save(role, every, cities, options)
            st.session_state["nu_rev"] = rev + 1
            _save(lambda: auth.upsert_access(email_n, by=me.email, name=name, role=role,
                                             status=ACCESS_ACTIVE, pin=pin, cities=save, stores=[],
                                             admin_page=admin),
                  f"{email_n} added as {role_name(role)} ("
                  + (ALL if role == ROLE_OWNER_FULL or (every and role in OWNER_ROLES) else ", ".join(save) or "no city")
                  + "). Share the PIN with them privately.")


def _manage_user(m: masters.Masters, me: User, acc: pd.DataFrame) -> None:
    st.markdown("<div class='acu-h'>Manage a user</div>", unsafe_allow_html=True)
    people = {r["Email"]: f"{_person(r)} · {r['Email']}" for r in acc.to_dict("records")
              if auth.norm_email(r["Email"]) != auth.norm_email(me.email)} if not acc.empty else {}
    if not people:
        st.caption("Nobody to manage yet.")
        return
    target = st.selectbox("User", sorted(people, key=lambda e: people[e].casefold()), index=None, format_func=people.get,
                          placeholder="Type a name or e-mail", key=f"acc_target_{st.session_state.get('mu_rev', 0)}")
    if not target:
        st.markdown("<div class='acu-empty'>Pick a person to change their role or cities,<br>reset their PIN or stop their access.</div>", unsafe_allow_html=True)
        return
    row = auth.access_row(acc, target)
    is_secret_owner = auth.norm_email(target) == config.owner_email()
    role_now = _role(row.get("Role", ""))
    role_now = role_now if role_now in ROLES else ROLE_SALES
    active = str(row.get("Status", "")).lower() == ACCESS_ACTIVE
    st.markdown(f"<div class='acu-p'><b>{escape(_person(row))}</b> &nbsp;{_chip(role_now, role_name(role_now))} {_chip('ok' if active else 'off', 'Active' if active else 'Stopped')}"
                f"<div class='acu-s'>{escape(target)}<br>{escape(_city_text(role_now, row.get('City', '')))}</div></div>", unsafe_allow_html=True)
    locked = (is_secret_owner and not me.is_full_owner) or (role_now in OWNER_ROLES and not me.is_full_owner)
    locked = locked and not _no_full_owner(m.access)
    choices = ROLES if locked else _roles_for(me, m.access)
    current = auth.parse_cities(row.get("City", ""))
    options = _city_options(m, me, current)
    new_role = st.selectbox("Role", choices, index=choices.index(role_now), format_func=ROLE_HELP.get, disabled=locked, key=f"mu_role_{target}")
    all_now = (new_role in OWNER_ROLES and not current) or (bool(options) and set(options) <= set(current))
    every, new_cities = ((False, []) if new_role == ROLE_OWNER_FULL
                         else _pick_cities(f"mu_{target}", options, current, all_now))
    admin = None
    if new_role == "owner" and me.is_full_owner:
        admin = st.radio("Access page", ["No", "Yes"], horizontal=True, key=f"mu_admin_{target}",
                         index=1 if auth.is_yes(row.get("Admin_Page", "")) else 0) == "Yes"
    if st.button("Save changes", icon=":material/save:", type="primary", key=f"mu_save_{target}", width="stretch"):
        if not locked and new_role not in _roles_for(me, m.access):
            st.error("You can't give this role.")
        else:
            role_set = None if locked else new_role
            eff = role_set or role_now
            if not me.sees_all_cities:     # an Owner keeps the user's cities outside his own
                outside = [c for c in current if not me.in_my_cities(c)]
            else:
                outside = []
            save = _cities_to_save(eff, every, new_cities, options)
            save = list(dict.fromkeys(save + outside)) if eff not in OWNER_ROLES else save
            _save(lambda: auth.upsert_access(target, by=me.email, role=role_set, cities=save, stores=[],
                                             admin_page=admin if eff == "owner" else None),
                  f"{target}: {role_name(eff)} ("
                  + (ALL if eff == ROLE_OWNER_FULL or (every and eff in OWNER_ROLES) else ", ".join(save) or "no city")
                  + ").")
    with st.container(key=f"acc_pin_{target}"):
        c = st.columns([3, 2], vertical_alignment="bottom")
        new_pin = c[0].text_input("New PIN (4–6 digits)", type="password", max_chars=6, key=f"mu_pin_{target}")
        if c[1].button("Reset PIN", icon=":material/key:", key=f"mu_reset_{target}", width="stretch"):
            if not auth.valid_pin(new_pin):
                st.error("PIN must be 4 to 6 digits.")
            else:
                _save(lambda: auth.upsert_access(target, by=me.email, pin=new_pin), f"PIN reset for {target}.")
    with st.container(key=f"acc_stop_{target}"):
        if active:
            if st.button("Stop access", icon=":material/block:", disabled=is_secret_owner or locked, key=f"mu_stop_{target}"):
                _save(lambda: auth.upsert_access(target, by=me.email, status=ACCESS_REVOKED), f"{target} can no longer sign in.")
        elif st.button("Give access back", icon=":material/undo:", disabled=locked, key=f"mu_back_{target}"):
            _save(lambda: auth.upsert_access(target, by=me.email, status=ACCESS_ACTIVE), f"{target} can sign in again.")
    if is_secret_owner:
        st.caption("The Creator email from the app secrets; it can always sign in.")


def _save(fn, ok_msg: str) -> None:
    try:
        fn()
    except SheetError as e:
        common.sheet_error(e, "Not saved.")
        return
    masters.clear_cache()
    st.session_state["mu_rev"] = st.session_state.get("mu_rev", 0) + 1     # Manage a user starts blank again
    common.flash("success", ok_msg)
    st.rerun()


# ------------------------------------------------------------------ setup

def _start_fresh(me: User) -> None:
    """Owner: back up and clear every indent (Indent_Lines, Change_Log, PO_Freeze, Drafts)."""
    from core import indents
    with st.expander("🧹 Start fresh: clear all indents", expanded=False):
        try:
            df = indents.read_lines()        # 26 Dec: a count to show; the clearing itself reads the sheet afresh
            n = df["indent_id"].nunique() if not df.empty else 0
        except SheetError as e:
            common.sheet_error(e)
            return
        st.markdown(
            f"There are **{n} indents** in the sheet. This copies Indent_Lines, Change_Log, PO_Freeze and "
            "Drafts into new **Backup_…** tabs, then empties them (headers stay). Users, stores, SKU "
            "mapping, e-mail lists and the e-mail log are not touched. Numbering starts again at **IN-001**.")
        typed = st.text_input("Type CLEAR to confirm", key="fresh_confirm", placeholder="CLEAR")
        if st.button("Back up and clear all indents", icon=":material/delete_sweep:", type="primary",
                     disabled=typed.strip() != "CLEAR", key="fresh_btn"):
            try:
                with st.spinner("Backing up and clearing…"):
                    done = indents.backup_and_clear(me.email)
            except SheetError as e:
                st.error(f"Not cleared. {e}")
                return
            from pages_src import state
            state.start_new()
            st.session_state.pop("fresh_confirm", None)
            common.flash("success", "Cleared: " + ", ".join(f"{t} {r} rows" for t, r in done.items())
                         + ". Backups are in the Backup_… tabs of the Google Sheet.")
            st.rerun()


def _setup(m: masters.Masters | None, me: User) -> None:
    backend = get_backend()
    if backend.mode == "gsheets":
        st.markdown(f"Connected to [the Google Sheet]({backend.sheet_url()}) as service account "
                    f"`{backend.service_email}`.")
    else:
        st.markdown(f"**Local mode**: data lives in CSV files in `{backend.sheet_url()}`.")

    if me.is_full_owner:
        _start_fresh(me)

    try:
        tabs = backend.list_tabs()
    except SheetError as e:
        common.sheet_error(e)
        return
    missing = [t for t in TABS if t not in tabs]
    st.markdown("**App tabs**")
    st.dataframe(pd.DataFrame({"Tab": list(TABS), "Present": ["yes" if t in tabs else "missing" for t in TABS]}),
                 hide_index=True)
    if st.button("Create missing tabs", disabled=not missing, type="primary" if missing else "secondary"):
        try:
            created = backend.ensure_tabs()
        except SheetError as e:
            common.sheet_error(e)
            return
        common.refresh_data()
        common.flash("success", f"Created: {', '.join(created) or 'nothing (all present)'}.")
        st.rerun()

    if m is not None:
        st.markdown("**SKU mapping**")
        st.markdown(f"Source: **{m.sku_source}**. {m.sku['Customer SKU Name'].nunique()} SKU names, "
                    f"{len(m.varieties)} varieties. Changes in the sheet show within "
                    f"{config.master_cache_seconds() // 60} min, or at once with Refresh data in the side menu.")
        if m.sku_source.startswith("live"):
            st.caption(f"SKU names, parents and Apple varieties come from '{importer.ALL_CUX_CITY}'; "
                       f"origin and size from '{importer.MAPPING_WHOLE}'. Optional columns you can add: "
                       "'Lot' (or 'UOM') to fix the lot of a SKU, and 'Active' in "
                       f"'{importer.MAPPING_WHOLE}' (Y) to choose the origin being sourced.")
        no_lot = sorted({r["Customer SKU Name"] for _, r in m.sku.iterrows()
                         if not m.lot_for(r["City"], r["Customer"], r["Customer SKU Name"])})
        if no_lot:
            st.warning("No lot for these SKU names (no unit in the name and no Lot column). "
                       "They cannot be added until a Lot is set: " + ", ".join(no_lot))

    if m is not None:
        st.markdown("**Master data checks**")
        warn = m.active_warnings() if config.show_spec() else m.active_warnings().iloc[0:0]
        if warn.empty and not config.show_spec():
            st.caption("Spec (origin / size) is switched off, so Active-origin checks are skipped.")
        elif warn.empty:
            st.success("Every SKU name has exactly one Active origin (or a single row).")
        else:
            st.warning(f"{len(warn)} SKU name(s) need exactly one row with Active = Y in SKU_Map:")
            st.dataframe(warn, hide_index=True, width="stretch")
        pairs = m.sku[["City", "Customer"]].drop_duplicates()
        no_store = [f"{r.City} / {r.Customer}" for r in pairs.itertuples()
                    if r.City and r.Customer and not m.stores_for(r.City, r.Customer)]
        if no_store:
            st.warning("No stores in 'Customer List' for: " + ", ".join(no_store)
                       + ". Users cannot raise indents for these until stores are added.")
