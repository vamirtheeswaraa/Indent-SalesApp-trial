"""31 Dec (user): the bottom of the side menu is two rows, Refresh data and the mail id; the rest is under it."""
import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    from types import SimpleNamespace as N

    from pages_src import common, push_ui
    monkeypatch.setattr(common, "get_backend", lambda: N(mode="gsheets", sheet_url=lambda: "https://example.com"))
    monkeypatch.setattr(push_ui, "button", lambda *a, **k: None)
    monkeypatch.setattr(push_ui, "check", lambda *a, **k: None)


def _page(role, name, must):
    import streamlit as st

    from core.auth import User
    from pages_src import common
    if must:
        st.session_state["must_change_pin"] = True
    common.sidebar(User(email="asha.rao@x.com", name=name, role=role))


def _run(role, name="Asha Rao", must=False):
    t = AppTest.from_function(_page, args=(role, name, must), default_timeout=60).run()
    assert not t.exception
    return t


@pytest.mark.parametrize("role,alerts,sheet", [("owner_full", True, True), ("owner", True, True),
                                               ("warehouse", True, False), ("sales", False, False)])
def test_who_sees_what(role, alerts, sheet):
    t = _run(role)
    labels = [e.label for e in t.sidebar.expander]
    assert labels[0].replace("\u200b", "").endswith("asha.rao@x.com") and labels[-1] == "Change my PIN"
    assert ("PO alerts" in labels) == alerts
    assert bool(t.sidebar.get("link_button")) == sheet
    assert {"Refresh data", "Sign out", "Save PIN"} <= {b.label for b in t.sidebar.button}


@pytest.mark.parametrize("must", [True, False])
def test_first_sign_in_opens_the_pin_box(must):
    t = _run("sales", must=must)
    assert [e.proto.expanded for e in t.sidebar.expander] == [must, must]
    assert bool(t.sidebar.warning) == must


def test_sign_out_clears_the_session():
    t = _run("sales")
    t.sidebar.button(key="sb_out").click().run()
    assert t.session_state["_clear_cookie"]
