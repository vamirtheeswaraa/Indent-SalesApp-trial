"""14 Dec: PO lines laid against the indent's items (Upload PO window, trial)."""
from core.models import IndentLine
from core.po_reader import POLine
from pages_src.indent_actions import match_lines


def L(parent, name, qty, lot="Pcs", variety=""):
    return IndentLine(parent_sku=parent, customer_sku_name=name, variety=variety, lot=lot, qty=qty, price=1)


IND = [L("Apple", "1Kg - Nectr Royal Gala", 754, "Kg", "Gala"), L("Avocado", "1Pc - Imported Avocado", 144),
       L("Avocado", "1PC - Nectar Avocado", 150), L("Mandarin", "1Kg - Nectar Mandarin", 320, "Kg"),
       L("Apple", "1Box - Envy Apple", 840, "Box", "Envy")]
NAMES = [x.customer_sku_name for x in IND]


def at(lines):
    return {e["name"]: e["at"] for e in lines}


def test_same_name_is_sure_and_keeps_the_indent_name():
    got = match_lines(IND, [POLine("Nectar Mandarin 1 kg", 320)], NAMES)
    assert got[0]["how"] == "sure" and got[0]["at"] == 3


def test_saved_link_is_sure():
    got = match_lines(IND, [POLine("1Pc semiripe Avocado Imported", 136)], NAMES, {"1Pc semiripe Avocado Imported": "1Pc - Imported Avocado"})
    assert got[0]["at"] == 1 and got[0]["how"] == "sure" and got[0]["saved"]


def test_odd_name_is_offered_on_its_fruit_only():
    got = match_lines(IND, [POLine("1Pc semiripe Avocado Imported", 136)], NAMES)
    e = got[0]
    assert set(e["cand"]) == {1, 2}          # the two avocado lines, never apple or mandarin
    assert e["at"] in (1, 2) and e["how"] in ("guess", "auto")


def test_one_po_line_sits_on_one_indent_item_only():
    po = [POLine("Avocado Imported 1 Pc", 144), POLine("Nectar Avocado Semiripe 1 Pc", 150)]
    got = at(match_lines(IND, po, NAMES))
    assert sorted(got.values()) == [1, 2]
    assert got["Nectar Avocado Semiripe 1 Pc"] == 2


def test_other_lot_is_not_put_on_the_item_but_stays_offered():
    got = match_lines(IND, [POLine("Bulk PP Royal Gala Apple large", 654)], NAMES)
    e = got[0]
    assert e["at"] is None                   # pieces against a Kg / Box line: left as a new line item
    assert set(e["cand"]) == {0, 4}          # still offered on the apple lines


def test_no_fruit_of_the_indent_is_a_new_line():
    got = match_lines(IND, [POLine("Dragon Fruit 250 G", 24)], NAMES)
    assert got[0]["at"] is None and got[0]["cand"] == []


def test_same_item_twice_is_added_up():
    got = match_lines(IND, [POLine("Nectar Mandarin 1 kg", 200), POLine("Nectar Mandarin 1 kg", 120)], NAMES)
    assert len(got) == 1 and got[0]["qty"] == 320 and got[0]["parts"] == [200, 120]


def test_an_item_complete_from_earlier_pos_gets_no_guess():
    got = match_lines(IND, [POLine("Avocado Hass Jumbo 1 Pc", 60)], NAMES, done={1, 2})
    assert got[0]["at"] is None and set(got[0]["cand"]) == {1, 2}
    got = match_lines(IND, [POLine("Avocado Hass Jumbo 1 Pc", 60)], NAMES, done={1})
    assert got[0]["at"] == 2
