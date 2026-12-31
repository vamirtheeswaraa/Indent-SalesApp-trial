"""30 Dec (user): one box per PO; an uploaded PO can only be removed, a typed PO can be edited or removed."""
import json

import pytest
from streamlit.testing.v1 import AppTest

from core import indents

CALLS: list = []


def _page():
    from types import SimpleNamespace as N

    import pandas as pd
    import streamlit as st

    from pages_src import po_upload
    from tests.test_po_change_window import POS
    lines = pd.DataFrame([{"indent_id": "IN-1", "customer_sku_name": n, "qty": q} for n, q in (("1Kg - Gala", 100), ("1Kg - RD", 150))])
    st.session_state.setdefault("x", 1)
    po_upload._po_edit(N(indent_id="IN-1", customer="Zepto"), POS, lines, N(email="o@x.com", can_fix_po=True), on=True)


def _po(no, at, file, qty):
    return {"indent_id": "IN-1", "po_number": no, "confirmed_at": at, "confirmed_by": "a@x.com", "kind": "po", "po_file_name": file, "po_qty_json": json.dumps(qty)}


POS = [_po("P6780796", "2026-12-30T12:04:00", "a.pdf", {"1Kg - RD": 50}), _po("P6780807", "2026-12-30T12:05:00", "b.pdf", {"1Kg - RD": 60}),
       _po("T1", "2026-12-30T12:06:00", "No PO file (typed in the app)", {"1Kg - Gala": 100})]


@pytest.fixture
def at(monkeypatch):
    CALLS.clear()
    monkeypatch.setattr(indents, "po_window", lambda i: True)
    monkeypatch.setattr(indents, "is_multi_po", lambda *a, **k: True)
    monkeypatch.setattr(indents, "read_po_freeze", lambda *a, **k: __import__("pandas").DataFrame(POS))
    monkeypatch.setattr(indents, "remove_po", lambda *a: CALLS.append(("remove", *a)) or False)
    monkeypatch.setattr(indents, "edit_po", lambda *a: CALLS.append(("edit", *a)) or 1)
    t = AppTest.from_function(_page, default_timeout=60).run()
    assert not t.exception
    return t


def _keys(t):
    return {b.key for b in t.button}


def test_uploaded_only_remove_typed_edit_and_remove(at):
    assert _keys(at) == {"poe_r_IN-1_0", "poe_r_IN-1_1", "poe_e_IN-1_2", "poe_r_IN-1_2"}


def test_find_by_the_last_digits_and_remove_exactly_that_po(at):
    at.text_input(key="poe_find_IN-1").input("0796").run()
    assert _keys(at) == {"poe_r_IN-1_0"}
    at.button(key="poe_r_IN-1_0").click().run()
    at.button(key="poe_yes_IN-1_0").click().run()
    assert not CALLS and any("reason" in e.value for e in at.error)            # a reason is needed
    at.text_input(key="poe_rwhy_IN-1_0").input("wrong PO").run()
    at.button(key="poe_yes_IN-1_0").click().run()
    assert not at.exception and CALLS == [("remove", "IN-1", "2026-12-30T12:04:00", "o@x.com", "wrong PO")]


def test_an_unknown_number_says_which_pos_are_there(at):
    at.text_input(key="poe_find_IN-1").input("999").run()
    assert "P6780796, P6780807, T1" in at.warning[0].value and len(_keys(at)) == 4


def test_edit_a_typed_po(at):
    at.button(key="poe_e_IN-1_2").click().run()
    at.number_input(key="poe_q_IN-1_2_0").set_value(120).run()                  # Gala 100 -> 120; RD stays empty = not on this PO
    at.text_input(key="poe_no_IN-1_2").input("P6780807").run()                 # the number of another PO: refused
    at.button(key="poe_save_IN-1_2").click().run()
    assert not CALLS and at.error
    at.text_input(key="poe_no_IN-1_2").input("T1").run()
    at.button(key="poe_save_IN-1_2").click().run()
    assert not at.exception and CALLS == [("edit", "IN-1", "2026-12-30T12:06:00", {"1Kg - Gala": 120.0}, "T1", "o@x.com", "")]


def test_a_typed_po_cannot_be_emptied_by_edit(at):
    at.button(key="poe_e_IN-1_2").click().run()
    at.number_input(key="poe_q_IN-1_2_0").set_value(None).run()
    at.button(key="poe_save_IN-1_2").click().run()
    assert not CALLS and "Remove" in at.error[0].value
