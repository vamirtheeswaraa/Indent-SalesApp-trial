"""31 Dec (user): the table of users on Access is for Creators only; Owners can still add and manage users."""
from streamlit.testing.v1 import AppTest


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


def test_creator_sees_the_table():
    t = _run("owner_full")
    assert len(t.dataframe) == 1 and "Access page" in t.dataframe[0].value.columns and len(t.dataframe[0].value) == 3


def test_owner_sees_no_table_but_can_add_and_manage():
    t = _run("owner")
    assert not t.dataframe and not t.info
    assert any(b.label == "Add user" for b in t.button) and "s@x.com" in t.selectbox(key="acc_target").options
