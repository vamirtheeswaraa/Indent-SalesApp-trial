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
    assert avo.cities(ch) == ["PTP Hyderabad"]
    assert avo.facilities("PTP Hyderabad", ch) == ["Hyderabad Facility 1"]
    assert "Ripening Chamber 1" in avo.chamber_names("PTP Hyderabad", "Hyderabad Facility 1", ch)


def test_slots_and_day():
    assert avo.nearest_slot(datetime(2026, 12, 10, 8, 10)) == "8:30 AM"
    assert avo.nearest_slot(datetime(2026, 12, 10, 16, 50)) == "4:30 PM"
    assert avo.nearest_slot(datetime(2026, 12, 11, 0, 40)) == "12:30 AM"
    assert avo.monitoring_day(datetime(2026, 12, 11, 0, 40)) == date(2026, 12, 10)
    assert avo.monitoring_day(datetime(2026, 12, 11, 9, 0)) == date(2026, 12, 11)
    assert avo.last_sunday(datetime(2026, 12, 10, 9)) == date(2026, 12, 6)


def test_reading_needs_every_photo(local):
    vals = {k: "16" for k, *_ in avo.FIELDS}
    with pytest.raises(avo.AvoError, match="add the photo"):
        avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Hyderabad",
                         facility="Hyderabad Facility 1", chamber="Cold Store 1", values=vals,
                         files={"set": b"x"}, by="a@x.com", department="PTP")


def test_save_reading_and_grid(local):
    pic = _jpg((800, 600))
    vals = {"set": "4", "air": "4.3", "p1": "5.1", "p2": "5.0", "p3": "4.9"}
    files = {k: pic for k, *_ in avo.FIELDS}
    rid = avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Hyderabad",
                           facility="Hyderabad Facility 1", chamber="Cold Store 1", values=vals, files=files,
                           by="a@x.com", department="PTP")
    df = avo.readings(date(2026, 12, 10), "PTP Hyderabad")
    assert len(df) == 1 and df.iloc[0]["Reading ID"] == rid
    g = avo.grid(df, "Hyderabad Facility 1", "Cold Store 1")
    assert g["8:30 AM"].tolist() == ["4.0", "4.3", "5.1", "5.0", "4.9"]
    assert g["12:30 PM"].tolist() == ["—"] * 5
    ids = [df.iloc[0][p] for *_, p in avo.FIELDS]
    got = avo.photos(ids)
    assert len(got) == 5 and all(v["Data"] for v in got.values())
    assert avo.filled(df, "PTP Hyderabad") == (1, 4 * len(avo.SLOTS))
    # a re-log of the same slot replaces it
    avo.save_reading(day=date(2026, 12, 10), slot="8:30 AM", city="PTP Hyderabad",
                     facility="Hyderabad Facility 1", chamber="Cold Store 1",
                     values={**vals, "set": "5"}, files=files, by="b@x.com", department="PTP")
    df = avo.readings(date(2026, 12, 10), "PTP Hyderabad")
    assert len(df) == 1 and df.iloc[0]["Set Temp"] == "5.0"


def test_input_and_response(local):
    d = date(2026, 12, 10)
    avo.save_input(d, "PTP Hyderabad", "Set RC1 to 16C", "x@x.com")
    avo.save_input(d, "PTP Hyderabad", "Set RC1 to 15C", "x@x.com")
    assert avo.day_input(d, "PTP Hyderabad")["Input"] == "Set RC1 to 15C"
    with pytest.raises(avo.AvoError):
        avo.save_response(d, "PTP Hyderabad", "Not followed", "", "o@x.com", "PTP")
    avo.save_response(d, "PTP Hyderabad", "Followed", "done 11:30", "o@x.com", "PTP")
    assert avo.day_response(d, "PTP Hyderabad")["Response"] == "Followed"


def test_access_and_roles(local, monkeypatch):
    class U:
        def __init__(self, email, role):
            self.email, self.role = email, role
    creator, ops = U("c@x.com", "owner_full"), U("o@x.com", "warehouse")
    avo.save_access([{"Email": "O@x.com", "Avo Role": "ops", "Department": "pht", "Cities": "PTP Hyderabad"}],
                    "c@x.com")
    assert avo.can_open(creator)
    assert not avo.can_open(ops)                     # Creators only for now
    monkeypatch.setattr(avo, "creators_only", lambda: False)
    assert avo.can_open(ops)
    assert avo.role_of(ops) == "Ops" and avo.department_of(ops) == "PHT"
    assert avo.user_cities(ops, ["PTP Hyderabad", "PTP Mumbai"]) == ["PTP Hyderabad"]


def test_sunday(local):
    avo.save_sunday(day=date(2026, 12, 13), city="PTP Hyderabad", facility="Hyderabad Facility 1",
                    chamber="Cold Store 1", photo=_jpg((400, 300)), by="o@x.com", department="PTP")
    st_ = avo.sunday_status(date(2026, 12, 13), "PTP Hyderabad", "Hyderabad Facility 1")
    assert "cold store 1" in st_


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
    assert avo.cities() == ["PTP Hyderabad"]                 # pages still show the placeholders
    assert avo.readings(date(2026, 12, 10), "PTP Hyderabad").empty
    with pytest.raises(avo.AvoError, match="not shared"):
        avo.save_input(date(2026, 12, 10), "PTP Hyderabad", "x", "c@x.com")
    avo._CHECK.clear()
