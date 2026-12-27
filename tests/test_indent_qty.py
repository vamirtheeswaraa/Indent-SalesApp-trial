"""27 Dec (user): Create indent. Every item gets a quantity or is deleted; an Excel's 0 never comes in; old boxes never
put an old number back; a name waiting at 0 can be added."""
import pytest
import streamlit as st

from core.models import IndentLine
from core.order_reader import OrderRead, sheet_lines
from pages_src import attach, items, state


class M:
    names = ["1PC - Avocado Medium", "1PC - Avocado Large"]

    def sku_names(self, *a):
        return self.names

    def parent_of(self, *a):
        return "Avocado"

    def lot_for(self, *a):
        return "Pcs"

    def needs_variety(self, p):
        return False

    def varieties_for(self, p):
        return []

    def variety_from_name(self, *a):
        return ""


def line(name, qty, **k):
    return IndentLine(parent_sku="Avocado", customer_sku_name=name, variety="", lot="Pcs", qty=qty, price=1.0, **k)


@pytest.fixture(autouse=True)
def form(monkeypatch):
    st.session_state.clear()
    st.session_state[state.KEY] = state.blank()
    monkeypatch.setattr(items, "remark_required", lambda: False)
    yield
    st.session_state.clear()


def test_a_zero_must_be_typed_or_deleted_on_a_new_indent(monkeypatch):
    monkeypatch.setattr(items, "_fill_fixed_varieties", lambda m: None)
    state.set_lines([line("A", 10), line("B", 0)], structural=True)
    assert items.qty_missing() == ["B"]
    assert items._check(M()) == ["Type the quantity or delete: B."]
    state.get()["mode"] = "edit"                     # a saved item deleted on an edit stays at 0 (history)
    assert items.qty_missing() == []


def test_boxes_are_new_after_any_change_not_typed_in_them():
    rev = st.session_state.get("it_rev", 0)
    state.set_lines([line("A", 10)], structural=False)
    assert st.session_state.get("it_rev", 0) == rev
    state.set_lines([line("A", 10)], structural=True)
    assert st.session_state["it_rev"] == rev + 1
    state.reset_widgets()
    assert st.session_state["it_rev"] == rev + 2      # never back to an old number


def test_adding_a_name_that_waits_at_zero_fills_that_line():
    state.set_lines([line("1PC - Avocado Medium", 0), line("1PC - Avocado Large", 5)], structural=True)
    k, s = items._ak, st.session_state
    s[k("parent")], s[k("sku")], s[k("qty")], s[k("price")] = "Avocado", "1PC - Avocado Medium", 200, None
    items._add_line(M())
    assert [(x.customer_sku_name, x.qty, x.price) for x in state.lines()] == [
        ("1PC - Avocado Medium", 200.0, 1.0), ("1PC - Avocado Large", 5.0, 1.0)]
    s[items._ak("parent")], s[items._ak("sku")], s[items._ak("qty")] = "Avocado", "1PC - Avocado Large", 7
    items._add_line(M())
    assert "already in this indent" in s["add_errors"][0]


def test_excel_zero_is_not_ordered(monkeypatch):
    read = sheet_lines([["Product Name", "Qty"], ["Avocado Medium", 40], ["Avocado Large", 0]])
    assert [(x.name, x.qty) for x in read.lines] == [("Avocado Medium", 40)]
    from pages_src import indent_actions
    monkeypatch.setattr(indent_actions, "_item_map", lambda c: {"Avocado Medium": "1PC - Avocado Medium"})
    monkeypatch.setattr(attach, "_all_names", lambda *a: M.names)
    monkeypatch.setattr(attach, "_all_parents", lambda *a: ["Avocado"])
    state.set_lines([line(n, 0) for n in M.names], structural=True)      # the last order's items
    assert isinstance(read, OrderRead)
    attach._apply(M(), read, 1.0)
    assert [(x.customer_sku_name, x.qty) for x in state.lines()] == [("1PC - Avocado Medium", 40.0)]
