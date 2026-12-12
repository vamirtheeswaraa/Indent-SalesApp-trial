"""Avo Monitoring (10 Dec): its own store, never the main sheet."""
import io
from datetime import date, datetime

import pytest
from PIL import Image

from core import avo


@pytest.fixture()
def local(tmp_path, monkeypatch):
    s = avo._LocalStore(tmp_path)
    monkeypatch.setattr(avo, "store", lambda: s)
    avo._CACHE.clear()
    return s


def _jpg(size=(3000, 2000), colour=(60, 90, 40)) -> bytes:
    buf = io.BytesIO()
    Image.effect_noise(size, 80).convert("RGB").save(buf, "JPEG", quality=95)
    return buf.getvalue()


def test_only_avo_tabs(local):
    with pytest.raises(avo.AvoError):
        local.append("Sheet1", [{"a": 1}])
    with pytest.raises(avo.AvoError):
        local.read("Indent_Lines")


def test_shrink_fits_one_cell():
    b64, kb, taken = avo.shrink(_jpg())
    assert len(b64) <= avo.MAX_B64
    assert kb < 40
    assert taken is None


def test_seed_chambers_and_dropdowns(local):
    ch = avo.chambers()
    assert avo.cities(ch) == ["PTP Bangalore", "PTP Mumbai"]
    assert avo.facilities("PTP Bangalore", ch) == ["PTP Cheemachandra", "PTP Spar", "PTP Huskur"]
    assert "Avocado Chamber 2" in avo.chamber_names("PTP Bangalore", "PTP Cheemachandra", ch)


def test_slots_and_day():
    assert avo.nearest_slot(datetime(2026, 12, 10, 8, 10)) == "8:30 AM"
    assert avo.nearest_slot(datetime(2026, 12, 10, 16, 50)) == "4:30 PM"
    assert avo.nearest_slot(datetime(2026, 12, 11, 0, 40)) == "12:30 AM"
    for hm, slot in (((10, 29), "8:30 AM"), ((10, 30), "12:30 PM"), ((14, 30), "4:30 PM"), ((18, 30), "8:30 PM"),
                     ((22, 30), "12:30 AM"), ((4, 29), "12:30 AM"), ((4, 30), "8:30 AM")):
        assert avo.nearest_slot(datetime(2026, 12, 12, *hm)) == slot, hm
    assert avo.monitoring_day(datetime(2026, 12, 11, 0, 40)) == date(2026, 12, 10)
    assert avo.monitoring_day(datetime(2026, 12, 11, 9, 0)) == date(2026, 12, 11)
    assert avo.last_sunday(datetime(2026, 12, 10, 9)) == date(2026, 12, 6)


def test_reading_needs_every_photo(local):
    vals = {k: "16" for k, *_ in avo.FIELDS}
    with pytest.raises(avo.AvoError, match="add the photo"):
        avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Bangalore",
                         facility="PTP Cheemachandra", chamber="Avocado Chamber 1", values=vals,
                         files={"set": b"x"}, by="a@x.com", department="PTP")


def test_save_reading_and_grid(local):
    pic = _jpg((800, 600))
    vals = {"set": "4", "air": "4.3", "p1": "5.1", "p2": "5.0", "p3": "4.9", "p4": "5.2"}
    files = {k: pic for k, *_ in avo.FIELDS}
    rid = avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Bangalore",
                           facility="PTP Cheemachandra", chamber="Avocado Chamber 1", values=vals, files=files,
                           by="a@x.com", department="PTP",
                           taken_at={k: datetime(2026, 12, 10, 8, 31) for k, *_ in avo.FIELDS})
    df = avo.readings(date(2026, 12, 10), "PTP Bangalore")
    assert len(df) == 1 and df.iloc[0]["Reading ID"] == rid
    g = avo.grid(df, "PTP Cheemachandra", "Avocado Chamber 1")
    assert g["8:30 AM"].tolist() == ["4.0", "4.3", "5.1", "5.0", "4.9", "5.2"]
    assert g["12:30 PM"].tolist() == ["—"] * 6
    ids = [df.iloc[0][p] for *_, p in avo.FIELDS]
    got = avo.photos(ids)
    assert len(got) == 6 and all(v["Data"] and v["Taken At"] for v in got.values())
    assert avo.filled(df, "PTP Bangalore") == (1, 4 * len(avo.SLOTS))
    # a re-log of the same slot replaces it
    avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Bangalore",
                     facility="PTP Cheemachandra", chamber="Avocado Chamber 1",
                     values={**vals, "set": "5"}, files=files, by="b@x.com", department="PTP")
    df = avo.readings(date(2026, 12, 10), "PTP Bangalore")
    assert len(df) == 1 and df.iloc[0]["Set Temp"] == "5.0"


def test_input_and_response(local):
    d, c, f = date(2026, 12, 10), "PTP Bangalore", "PTP Cheemachandra"
    with pytest.raises(avo.AvoError):
        avo.save_input(d, c, f, "Avocado Chamber 1", "  ", "x@x.com")
    avo.save_input(d, c, f, "Avocado Chamber 1", "Keep as is", "x@x.com")
    avo.save_input(d, c, f, "Avocado Chamber 1", "lower set temp to 15,  pulp rising", "x@x.com")
    assert avo.chamber_input(d, c, f, "Avocado Chamber 1")["Input"] == "lower set temp to 15, pulp rising"
    assert avo.chamber_input(d, c, f, "Avocado Chamber 2") is None
    avo.save_input(d, c, f, "Avocado Chamber 1", "agree", "dh@x.com", "dhanush")
    assert avo.chamber_input(d, c, f, "Avocado Chamber 1", "dhanush")["Input"] == "agree"
    assert avo.chamber_input(d, c, f, "Avocado Chamber 1")["Input"].startswith("lower")   # Xavier's not replaced
    with pytest.raises(avo.AvoError):
        avo.save_response(d, c, f, "Avocado Chamber 1", " ", "o@x.com", "PTP")
    avo.save_response(d, c, f, "Avocado Chamber 1", "gassing initiated", "o@x.com", "PTP")
    assert avo.chamber_response(d, c, f, "Avocado Chamber 1")["Note"] == "gassing initiated"
    avo.save_input(d, c, "PTP Spar", "Avocado Chamber 1", "Move to ripening", "x@x.com", "dhanush")
    sm = avo.summary(d, c).set_index(["Facility", "Chamber"])
    row = sm.loc[(f, "Avocado Chamber 1")]
    assert row["Ops input"] == "gassing initiated" and row["Ops at"].endswith(" · o") and " · " in row["Xavier at"]
    assert row["Dhanush's input"] == "agree" and "@" not in row["Dhanush at"] and row["Action output"] == ""
    assert sm.loc[("PTP Spar", "Avocado Chamber 1"), "Ops input"] == ""
    assert list(sm.reset_index().columns)[:6] == avo.SUMMARY_COLS
    # action output after the reply; a changed reply keeps it
    with pytest.raises(avo.AvoError, match="ops input first"):
        avo.save_action(d, c, "PTP Spar", "Avocado Chamber 1", "done", "o@x.com")
    avo.save_action(d, c, f, "Avocado Chamber 1", "dosed 2 h, pulp 18.5", "o@x.com")
    avo.save_response(d, c, f, "Avocado Chamber 1", "gassing done", "o@x.com", "PTP")
    r = avo.chamber_response(d, c, f, "Avocado Chamber 1")
    assert r["Note"] == "gassing done" and r["Action"] == "dosed 2 h, pulp 18.5"
    assert avo.summary(d, c).set_index(["Facility", "Chamber"]).loc[(f, "Avocado Chamber 1"), "Action output"] \
        == "dosed 2 h, pulp 18.5"


def test_who_gives_which_input(local):
    class U:
        def __init__(self, email, role):
            self.email, self.role = email, role
    creator, dh, xa = U("c@x.com", "owner_full"), U("Dh@X.com", "avo"), U("xavier@ninjacart.com", "avo")
    owner = U("boss@x.com", "owner")
    assert avo.can_give(creator, "xavier") and avo.can_give(creator, "dhanush")     # Creators: both
    assert avo.can_give(xa, "xavier") and not avo.can_give(xa, "dhanush")
    assert not avo.can_give(owner, "xavier") and not avo.can_give(owner, "dhanush")  # Owners: neither
    assert not avo.can_give(dh, "dhanush")
    avo.set_setting("dhanush_emails", "dh@x.com", "c@x.com")
    avo._CACHE.clear()
    assert avo.can_give(dh, "dhanush") and not avo.can_give(dh, "xavier")
    assert not avo.can_give(dh, "ops") and not avo.can_give(xa, "ops")             # never the ops input
    assert avo.can_give(owner, "ops") and avo.can_give(creator, "ops")
    assert avo.can_give(owner, "ops", "PTP Mumbai")                                # Owners: every city


def test_ops_only_in_their_city(local, monkeypatch):
    from core import config
    monkeypatch.setattr(config, "pin_pepper", lambda: "pep")
    class U:
        def __init__(self, email, role):
            self.email, self.role = email, role
    avo.save_person(email="blr@x.com", name="B", role="Operations", department="PTP", cities=["PTP Bangalore"],
                    status="active", pin="4321", by="c@x.com")
    avo.save_person(email="any@x.com", name="A", role="Operations", department="PTP", cities=[],
                    status="active", pin="4321", by="c@x.com")
    avo._CACHE.clear()
    blr, anyc = U("blr@x.com", "avo"), U("any@x.com", "avo")
    assert avo.can_give(blr, "ops", "PTP Bangalore") and avo.can_give(blr, "act", "PTP Bangalore")
    assert not avo.can_give(blr, "ops", "PTP Mumbai") and not avo.can_give(blr, "xavier", "PTP Bangalore")
    assert avo.can_give(anyc, "ops", "PTP Mumbai")                                 # no city set = every city


def test_access_and_roles(local, monkeypatch):
    from core import config
    monkeypatch.setattr(config, "pin_pepper", lambda: "pep")
    class U:
        def __init__(self, email, role):
            self.email, self.role = email, role
    creator, ops = U("c@x.com", "owner_full"), U("o@x.com", "warehouse")
    with pytest.raises(avo.AvoError, match="PIN"):
        avo.save_person(email="O@x.com", name="Ops", role="Ops", department="PHD", cities=[], status="active",
                        pin=None, by="c@x.com")
    assert avo.save_person(email="O@x.com", name="Ops", role="Ops", department="pht",
                           cities=["PTP Bangalore"], status="active", pin="2468", by="c@x.com") == "added"
    assert avo.can_open(creator)
    monkeypatch.setattr(avo, "creators_only", lambda: True)
    assert not avo.can_open(ops)                     # main-app user while shut to Creators
    monkeypatch.setattr(avo, "creators_only", lambda: False)
    assert avo.can_open(ops)
    assert avo.role_of(ops) == "Operations" and avo.department_of(ops) == "PHD"
    assert avo.user_cities(ops, ["PTP Bangalore", "PTP Mumbai"]) == ["PTP Bangalore"]
    # Avo-only sign-in with its own PIN; editing keeps the PIN; revoked = no sign-in
    u, why = avo.authenticate("o@x.com", "1111")
    assert u is None and "Incorrect" in why
    u, _ = avo.authenticate("o@x.com", "2468")
    assert u.role == avo.AVO_ROLE and avo.can_open(u)
    tok = avo.make_token("o@x.com")
    assert avo.user_from_token(tok).email == "o@x.com"
    assert avo.save_person(email="o@x.com", name="Ops 2", role="Owner", department="PTP", cities=[],
                           status="active", pin=None, by="c@x.com") == "updated"
    assert avo.authenticate("o@x.com", "2468")[0] is not None
    assert avo.role_of(u) == "Owner" and len(avo.people()) == 1
    avo.save_person(email="o@x.com", name="Ops 2", role="Ops", department="PTP", cities=[], status="revoked",
                    pin=None, by="c@x.com")
    assert avo.authenticate("o@x.com", "2468")[0] is None
    assert avo.user_from_token(tok) is None


def test_sunday(local):
    avo.save_sunday(day=date(2026, 12, 13), city="PTP Bangalore", facility="PTP Cheemachandra",
                    chamber="Avocado Chamber 1", photo=_jpg((400, 300)), by="o@x.com", department="PTP")
    st_ = avo.sunday_status(date(2026, 12, 13), "PTP Bangalore", "PTP Cheemachandra")
    assert "avocado chamber 1" in st_


def test_old_photo():
    assert avo.is_old("2026-12-10 11:58:00", "2026-12-10 16:33:00")
    assert not avo.is_old("2026-12-10 16:20:00", "2026-12-10 16:33:00")
    assert not avo.is_old("", "2026-12-10 16:33:00")


def test_preview_when_sheet_not_shared(monkeypatch):
    class NoAccess:
        def open_by_key(self, sid):
            raise PermissionError("403")
    g = avo._GoogleStore(NoAccess(), "x")
    monkeypatch.setattr(avo, "store", lambda: g)
    avo._CACHE.clear()
    avo._CHECK.clear()
    assert "Share it" in avo.connection_problem()
    assert avo.cities() == ["PTP Bangalore", "PTP Mumbai"]                 # pages still show the placeholders
    assert avo.readings(date(2026, 12, 10), "PTP Bangalore").empty
    with pytest.raises(avo.AvoError, match="not shared"):
        avo.save_input(date(2026, 12, 10), "PTP Bangalore", "PTP Spar", "Avocado Chamber 1", "Keep as is", "c@x.com")
    avo._CHECK.clear()


def test_avo_owner_has_everything(local, monkeypatch):
    from core import config
    monkeypatch.setattr(config, "pin_pepper", lambda: "pep")
    avo.save_person(email="x@x.com", name="X", role="Owner", department="Both", cities=[], status="active",
                    pin="1357", by="c@x.com", facilities=["PTP Spar"])
    u, _ = avo.authenticate("x@x.com", "1357")
    assert avo.role_of(u) == "Owner" and avo.is_admin(u)
    assert avo.departments_of(u) == ["PTP", "PHD"] and avo.people().iloc[0]["Department"] == "Both"
    assert avo.user_cities(u, ["PTP Bangalore", "PTP Mumbai"]) == ["PTP Bangalore", "PTP Mumbai"]
    assert avo.user_facilities(u, "PTP Bangalore", ["A", "B"]) == ["A", "B"]
    avo.save_person(email="y@x.com", name="Y", role="Operations", department="PTP", cities=[], status="active",
                    pin="1357", by="c@x.com")
    assert not avo.is_admin(avo.authenticate("y@x.com", "1357")[0])


def test_old_role_values_still_read():
    assert avo.dept_choice("PTP, PHD") == "Both" and avo.dept_choice("pht") == "PHD" and avo.dept_choice("") == "PTP"


def test_owners_have_avo_without_a_row():
    from types import SimpleNamespace
    owner = SimpleNamespace(role="owner", email="boss@x.com", cities=[])
    sales = SimpleNamespace(role="sales", email="s@x.com", cities=[])
    assert avo.can_open(owner) and avo.is_admin(owner) and avo.role_of(owner) == "Owner"
    assert avo.departments_of(owner) == list(avo.DEPARTMENTS)
    assert not avo.can_open(sales)


def test_xavier_and_dhanush_only_for_creators(local):
    from types import SimpleNamespace as U
    avo.set_setting("dhanush_emails", "dh@x.com", "c@x.com")
    avo._CACHE.clear()
    creator, owner = U(role="owner_full", email="c@x.com"), U(role="owner", email="b@x.com")
    for e in ("dh@x.com", "Xavier@Ninjacart.com"):
        assert avo.may_change(creator, e) and not avo.may_change(owner, e)
    assert avo.may_change(owner, "ops@x.com")
