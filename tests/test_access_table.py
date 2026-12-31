"""31 Dec (user): the table of users on Access is for Creators only; Owners can still add and manage users.
The User box starts blank, and is blank again after every save."""
import pytest
from streamlit.testing.v1 import AppTest


CALLS: list = []


@pytest.fixture(autouse=True)
def _no_sheet(monkeypatch):
    from core import auth, masters, who
    CALLS.clear()
    monkeypatch.setattr(auth, "upsert_access", lambda *a, **k: CALLS.append((a, k)))
    monkeypatch.setattr(masters, "clear_cache", lambda: None)
    monkeypatch.setattr(who, "_access_names", lambda: {})


def _page(role):
    from types import SimpleNamespace as N

    import pandas as pd

    from core.auth import User
    from pages_src import access
    cols = ["Email", "Name", "Role", "Status", "PIN_Hash", "Updated_At", "Updated_By", "City", "Stores", "Admin_Page"]
    acc = pd.DataFrame([["me@x.com", "Me", role, "active", "h", "", "", "", "", "yes"],
                        ["c@x.com", "C", "owner_full", "active", "h", "", "", "", "", ""],
                        ["s@x.com", "S", "sales", "active", "h", "", "", "PTP Mumbai", "", ""]], columns=cols)
    access._users(N(access=acc, cities=lambda: ["PTP Mumbai"]), User(email="me@x.com", name="Me", role=role, admin_page=True))


def _run(role):
    t = AppTest.from_function(_page, args=(role,), default_timeout=60).run()
    assert not t.exception
    return t


def _table(t):
    return [x.value for x in t.markdown if "acu-w'" in x.value]


def _box(t):
    return next(b for b in t.selectbox if b.label == "User")


def test_creator_sees_the_table_and_can_search_it():
    t = _run("owner_full")
    assert len(_table(t)) == 1 and _table(t)[0].count("data-role=") == 3
    t.text_input(key="acc_find").input("mumbai").run()
    assert _table(t)[0].count("data-role=") == 1 and "s@x.com" in _table(t)[0]
    t.text_input(key="acc_find").input("nobody").run()
    assert not _table(t) and t.info


def test_owner_sees_no_table_and_only_his_people():
    t = _run("owner")
    assert not _table(t) and not t.dataframe and not any(x.key == "acc_find" for x in t.text_input)
    assert any(b.label == "Add user" for b in t.button) and _box(t).options == ["S · s@x.com"]


@pytest.mark.parametrize("role", ["owner_full", "owner"])
def test_the_user_box_starts_blank_and_is_blank_after_a_save(role):
    t = _run(role)
    assert _box(t).value is None and not any(b.label == "Save changes" for b in t.button)
    _box(t).select("s@x.com").run()
    assert not t.exception and any(b.label == "Stop access" for b in t.button)
    next(b for b in t.button if b.label == "Save changes").click().run()
    assert not t.exception and CALLS[0][0] == ("s@x.com",) and CALLS[0][1]["role"] == "sales" and CALLS[0][1]["cities"] == ["PTP Mumbai"]
    assert _box(t).value is None


def test_reset_pin_needs_4_to_6_digits():
    t = _run("owner")
    _box(t).select("s@x.com").run()
    next(b for b in t.button if b.label == "Reset PIN").click().run()
    assert not CALLS and "4 to 6" in t.error[0].value
