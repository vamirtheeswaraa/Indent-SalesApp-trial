"""26 Dec: uploaded indent files in the Create indent look (pages_src/file_rows.py)."""
from core.new_skus import Item
from pages_src import file_rows as fr

QTY = {"Swiggy": [5, 0, 0], "Zepto": [0, 7, 9], "Empty": [0, 0, 0]}


def test_one_group_per_company_only_items_with_a_qty():
    assert fr.groups_of(QTY, ["Swiggy", "Zepto"], True) == [("Swiggy", ["Swiggy"], [0]), ("Zepto", ["Zepto"], [1, 2])]


def test_stores_share_one_table():
    q = {"MH-1": [1, 0, 0], "MH-2": [0, 2, 0]}
    assert fr.groups_of(q, ["MH-1", "MH-2"], False) == [("", ["MH-1", "MH-2"], [0, 1])]


def test_items_are_named_as_on_the_page():
    items = [Item("a"), Item("b"), Item("c")]
    fr.number(items, QTY, ["Swiggy", "Zepto"], True)
    assert [i.no for i in items] == ["Swiggy #1", "Zepto #1", "Zepto #2"]
    fr.number(items, {"MH-1": [1, 1, 1]}, ["MH-1"], False)
    assert [i.no for i in items] == ["#1", "#2", "#3"]


def test_part_numbers_are_not_cut():
    assert fr._whole(12.0) == 12 and isinstance(fr._whole(12.0), int) and fr._whole(12.5) == 12.5
