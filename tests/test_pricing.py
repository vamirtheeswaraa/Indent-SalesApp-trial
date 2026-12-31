"""23 Dec: Pricing (Creators, trial): prices kept per PO line, demand per day."""
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from core import config, po_reader, pricing
from core.auth import User
from core.schema import INDENT_LINES, PO_FREEZE, PO_PRICES, TABS
from core.sheets import LocalBackend

PDF = Path(__file__).parent / "data" / "zomato_hyperpure_po.pdf"


@pytest.fixture
def switched_on(monkeypatch):
    real = config.get
    monkeypatch.setattr(config, "get", lambda k, d=None: True if k == "pricing_on" else real(k, d))


def test_only_creators_see_it(switched_on):
    who = {r: pricing.can_see(User("a@b.c", "A", r, admin_page=True)) for r in ("sales", "warehouse", "owner", "owner_full")}
    assert who == {"sales": False, "warehouse": False, "owner": False, "owner_full": True}


def test_off_unless_trial_or_switched_on():
    assert not pricing.can_see(User("a@b.c", "A", "owner_full"))


def test_tracked_customers():
    assert [pricing.tracked(x) for x in ("Zepto (KWPL)", "swiggy", "Zomato", "Flipkart", "More", "")] == \
        ["Zepto", "Swiggy", "Zomato", "Flipkart", "", ""]


def test_po_key_ignores_how_the_number_was_typed():
    assert pricing.po_key("PO-5691766") == pricing.po_key(" 5691766") == "5691766"
    assert pricing.po_key("", "a B.pdf") == "a b.pdf"
    assert pricing.po_key("CPCTG27-PO-4892024") == "cpctg27po4892024"


@pytest.mark.parametrize("sku,lot,want", [
    ("2PC - Kiwi Sungold", "Pcs", ("pc", 2)), ("250gm - Grapes", "Pack", ("kg", .25)), ("1Kg - Mandarin", "Kg", ("kg", 1)),
    ("200-250gm - Orange", "Pack", ("kg", .225)), ("1Box - Apple", "Box", ("box", 1)), ("Kiwi loose", "", ("pack", 1)),
    ("1Pack - Kiwi", "Pack", ("pack", 1)), ("1Punnet - Blueberry", "Pack", ("pack", 1))])
def test_base_unit(sku, lot, want):
    u, n = pricing.base_unit(sku, lot)
    assert u == want[0] and n == pytest.approx(want[1])


def L(name, qty, cost=None, code="", value=None):
    return po_reader.POLine(name, qty, code, cost, value)


def test_assign_uses_what_the_team_confirmed():
    lines = [L("Avocado Hass Imported - 1 pc (160 - 200 g)", 152, 53.9, "110975"), L("Kiwi Green - 3 pcs", 40, 60),
             L("Nothing alike", 7, 5)]
    qty = {"1PC - Hass Avocado Imported": 152, "3PC - Green Kiwi": 40, "1PC - Snacky Avocado Imported": 90}
    assert pricing.assign(lines, qty) == ["1PC - Hass Avocado Imported", "3PC - Green Kiwi", ""]
    # a saved link wins over alike words
    assert pricing.assign(lines[:1], {"1PC - Snacky Avocado Imported": 90, "1PC - Hass Avocado Imported": 80},
                          {"110975": "1PC - Snacky Avocado Imported"}) == ["1PC - Snacky Avocado Imported"]


def test_two_po_lines_of_one_item():
    lines = [L("Kiwi Green - 3 pcs", 40, 60), L("Kiwi Green - 3 pcs", 10, 62)]
    assert pricing.assign(lines, {"3PC - Kiwi Green": 50}) == ["3PC - Kiwi Green"] * 2


def test_price_from_value_and_lines_without_price_left_out():
    assert pricing.line_price(L("x", 10, None, value=550)) == 55
    got = pricing.rows_for([L("Kiwi", 5), L("Kiwi 2", 5, 9)], ["", ""], head={}, info={}, parents=["Kiwi"], by="", at="", source="")
    assert [(r["price"], r["value"], r["parent_sku"]) for r in got] == [(9, 45, "Kiwi")]


def _raw(*rows):
    d = {"captured_at": "2026-12-20T10:00", "delivery_date": "2026-12-20", "city": "PTP Bangalore", "customer": "Zepto",
         "po_number": "P1", "customer_sku_name": "2PC - Kiwi", "parent_sku": "Kiwi", "qty": 10, "price": 50}
    return pd.DataFrame([{**d, **r} for r in rows], columns=TABS[PO_PRICES])


def test_newest_save_wins_and_removed_pos_do_not_count():
    raw = _raw({}, {"captured_at": "2026-12-21T10:00", "price": 55}, {"po_number": "P2"}, {"po_number": "P3"})
    po = pd.DataFrame([{"po_customer": "Zepto", "po_number": "P2", "kind": "removed"},
                       {"po_customer": "Zepto", "po_number": "P3", "kind": "removed"},     # removed, then added again
                       {"po_customer": "Zepto", "po_number": "P3", "kind": "po"}], columns=TABS[PO_FREEZE]).fillna("")
    got = pricing.latest(raw, po)
    assert sorted(zip(got["po_number"], got["price"])) == [("P1", 55), ("P3", 50)]
    assert got["unit_price"].iloc[0] == 27.5


def test_average_is_weighted_and_change_is_against_the_day_before():
    raw = _raw({}, {"po_number": "P2", "qty": 30, "price": 54}, {"po_number": "P4", "delivery_date": "2026-12-22", "price": 50})
    m, = pricing.moves(pricing.daily(pricing.latest(raw), pricing.KEYS), pricing.KEYS)
    assert m["prev"]["avg"] == 53 and (m["prev"]["lo"], m["prev"]["hi"]) == (50, 54)
    assert m["change"] == -3 and m["qty"] == 50 and m["value"] == 2620


def _indents():
    b = {"indent_id": "IN-1", "delivery_date": "2026-12-20", "city": "PTP Bangalore", "customer": "Zepto", "store": "S",
         "parent_sku": "Kiwi", "lot": "Pcs", "variety": ""}
    return pd.DataFrame([{**b, "customer_sku_name": "2PC - Kiwi", "qty": 100}, {**b, "customer_sku_name": "3PC - Kiwi", "qty": 20},
                         {**b, "indent_id": "IN-2", "customer": "More", "customer_sku_name": "2PC - Kiwi", "qty": 9}],
                        columns=TABS[INDENT_LINES]).fillna("")


def _po(**kw):
    return pd.DataFrame([{"indent_id": "IN-1", "po_customer": "Zepto", "po_number": "P1", "po_file_name": "a.pdf", "kind": "po",
                          "confirmed_at": "t", "po_qty_json": '{"2PC - Kiwi": 80, "1Kg - Kiwi": 5}', **kw}],
                        columns=TABS[PO_FREEZE]).fillna("")


def test_demand_asked_and_po():
    pos = pricing.po_table(_po(), _indents(), pricing.latest(_raw({})))
    assert pos["status"].tolist() == ["Prices in"] and pos["value"].tolist() == [500]
    d = pricing.demand(_indents(), pos)
    assert d[["item", "unit", "per", "asked", "po"]].values.tolist() == [
        ["2PC - Kiwi", "pc", 2, 100, 80], ["3PC - Kiwi", "pc", 3, 20, 0], ["1Kg - Kiwi", "kg", 1, 0, 5]]


def test_po_status_without_prices():
    none = pricing.latest(_raw({"po_number": "other"}))
    assert pricing.po_table(_po(), _indents(), none)["status"].tolist() == ["Add file"]
    assert pricing.po_table(_po(po_file_name="No PO file (typed in the app)"), _indents(), none)["status"].tolist() == ["Type prices"]


def test_upload_po_keeps_the_prices(switched_on, monkeypatch, tmp_path):
    from core import indents, sheets
    be = LocalBackend(tmp_path)
    monkeypatch.setattr(sheets, "get_backend", lambda: be)
    monkeypatch.setattr(indents, "read_lines", lambda fresh=False: pd.DataFrame({"parent_sku": ["Avocado", "Kiwi", "Apple"]}))
    read = po_reader.read_pdf(PDF.read_bytes())
    head = NS(customer="Zomato", city="PTP Hyderabad", store="CPC", delivery_date="2026-12-15")
    qty = {"1PC - BH-Avocado Hass - Tanzania": 50}
    pricing.after_po(NS(header=head, lines=[], indent_id="IN-9"), read, read.po_number, qty, "a@b.c", "po.pdf")
    got = be.read(PO_PRICES)
    assert got["price"].tolist() == ["75", "55", "57"] and got["parent_sku"].iloc[0] == "Avocado"
    assert got["customer_sku_name"].iloc[0] == "1PC - BH-Avocado Hass - Tanzania"
    # a customer that is not tracked writes nothing
    head.customer = "More"
    pricing.after_po(NS(header=head, lines=[], indent_id="IN-9"), read, "X", qty, "a@b.c", "po.pdf")
    assert len(be.read(PO_PRICES)) == 3


def test_a_failing_save_never_raises(switched_on, monkeypatch):
    from core import sheets
    monkeypatch.setattr(sheets, "get_backend", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    pricing.after_po(NS(header=NS(customer="Zepto"), lines=[]), NS(lines=[L("a", 1, 1)]), "1", {}, "u", "f")
