import pandas as pd

from core import prod_actual as pa


def test_clean_size_and_count():
    assert pa.clean_size("30 C") == "30C"
    assert pa.clean_size("24c") == "24C"
    assert pa.clean_size("16 mm") == "16mm"
    assert pa.clean_size("22 mm+ dia") == "22mm+"
    assert pa.count_of("88 C") == 88
    assert pa.count_of("16mm") is None


def test_options_seed_parent_tab_and_saved_brand():
    parent_tab = pd.DataFrame([{"parent": "Apple", "grade": "Gala", "country": "NZ", "spec": "90, 100",
                                "lot": "18 Kg", "box_kg": 18.0}])
    saved = pd.DataFrame([{"parent_sku": "Apple", "origin": "NZ", "variety": "Gala", "brand": "Kiwi Crunch",
                           "size": "100C", "box_kg": "18", "pcs_per_box": "100"}])
    brand_tab = pd.DataFrame(pa.brand_rows_from_seed())
    df = pa.option_rows("Apple", parent_tab, saved, brand_tab)
    assert "NZ" in pa.choices(df, "origin")
    # 12 Dec (user): a brand belongs to its fruit + origin, at any variety / size
    assert sorted(pa.brands(df, "NZ", "Gala", "30C")) == ["Envy", "Kiwi Crunch"]
    assert sorted(pa.brands(df, "NZ", "Gala", "100C")) == ["Envy", "Kiwi Crunch"]
    assert pa.brands(df, "Italy", "Gala", "90C") == []
    assert "90C" in pa.choices(df, "size", origin="NZ", variety="Gala")
    kg, pcs = pa.defaults(df, origin="NZ", variety="Gala", size="90C")
    assert (kg, pcs) == (18.0, 90)
    mand = pa.option_rows("mandrin", None, None, brand_tab)
    assert pa.brands(mand, "Australia", "", "80C") == ["Gold Fresh"]
    kiwi = pa.option_rows("Kiwi", None, None, brand_tab)
    assert pa.brands(kiwi, "NZ", "Gold", "") == ["Zespri"]      # blank origin / size in the row = any


def test_options_only_for_picked_country_and_variety():
    parent_tab = pd.DataFrame([
        {"parent": "Apple", "grade": "Gala", "country": "NZ", "spec": "90, 100", "lot": "", "box_kg": 18.0},
        {"parent": "Apple", "grade": "Gala", "country": "Italy", "spec": "80", "lot": "", "box_kg": 13.0},
        {"parent": "Apple", "grade": "Fuji", "country": "Italy", "spec": "110", "lot": "", "box_kg": 13.0}])
    df = pa.option_rows("Apple", parent_tab, None)
    assert pa.choices(df, "variety", origin="Italy") == ["Gala", "Fuji"]
    assert pa.choices(df, "size", origin="Italy", variety="Fuji") == ["110C"]
    assert pa.choices(df, "size", origin="NZ", variety="Gala") == ["30C", "90C", "100C"]
    assert pa.defaults(df, origin="Italy", variety="Gala", size="80C") == (13.0, 80)
    assert "Granny Smith" not in pa.choices(df, "variety", origin="NZ")


def test_entry_errors():
    ok = {"parent_sku": "Avocado", "size": "24C", "box_kg": 4, "table_no": "2", "boxes_moved": 3,
          "stock_type": "Returns", "executive": "Ravi"}
    assert pa.entry_errors(ok) == []
    assert pa.entry_errors({**ok, "boxes_moved": 0, "table_no": ""}) == ["Table number", "Number of boxes"]
    assert pa.entry_errors({**ok, "executive": " "}) == ["Executive name"]


def test_executives_per_city():
    tab = pd.DataFrame([{"City": "PTP Bangalore", "Name": "Ravi"}, {"City": "PTP Mumbai", "Name": "Asha"},
                        {"City": "ptp bangalore", "Name": "ravi"}])
    assert pa.executives(tab, "PTP Bangalore") == ["Ravi"] and pa.executives(tab, "PTP Mumbai") == ["Asha"]
    new = pa.new_executive_rows([{"city": "PTP Mumbai", "executive": "Ravi"}, {"city": "PTP Mumbai", "executive": "Asha"}],
                                tab, "u", "t")
    assert [(r["City"], r["Name"]) for r in new] == [("PTP Mumbai", "Ravi")]


def test_defaults_with_missing_numbers():
    parent_tab = pd.DataFrame([{"parent": "Blueberry", "grade": "Blueberry", "country": "Peru", "spec": "18mm",
                                "lot": "", "box_kg": float("nan")}])
    df = pa.option_rows("Blueberry", parent_tab, None)
    kg, pcs = pa.defaults(df, origin="Peru", variety="Blueberry", size="18mm")
    assert (kg, pcs) == (1.5, 12)        # 27 Nov: a blueberry tray is always 12 punnets = 1.5 kg
    e = {"parent_sku": "Blueberry", "size": "18mm", "box_kg": 1.5, "executive": "A", "table_no": "1",
         "boxes_moved": 2, "stock_type": "Unused Vendor Lot"}
    assert pa.entry_errors(e) == ["Brand name"] and pa.entry_errors({**e, "brand": "Beta"}) == []
    assert pa.entry_errors({**e, "parent_sku": "Apple"}) == []
    assert pa.defaults(pa.option_rows("Garlic", None, None), size="X") == (None, None)


def test_blueberry_box_only():
    assert pa.box_only("Blueberry") and pa.box_only("BB") and not pa.box_only("Apple")


def test_view_filters_and_kg():
    saved = pd.DataFrame([
        {"production_date": "2026-11-25", "city": "PTP Bangalore", "parent_sku": "Apple", "box_kg": "17.5",
         "boxes_moved": "10", "stock_type": "MT Ready Leftover"},
        {"production_date": "2026-11-24", "city": "PTP Bangalore", "parent_sku": "Avocado", "box_kg": "4",
         "boxes_moved": "50", "stock_type": "Returns"}])
    v = pa.view(saved, "2026-11-25", "PTP Bangalore")
    assert list(v["Fruit"]) == ["Apple"] and v["Kg on table"].iloc[0] == 175
    assert len(pa.view(saved)) == 2 and pa.view(None).empty


def test_new_brand_rows_only_once_per_sku():
    tab = pd.DataFrame(pa.brand_rows_from_seed())
    e = {"parent_sku": "Apple", "origin": "NZ", "variety": "Gala", "size": "30C", "brand": "Envy"}
    assert pa.new_brand_rows([e], tab, "me", "t") == []
    e2 = {**e, "size": "90C", "brand": "Jazz"}
    rows = pa.new_brand_rows([e2, e2], tab, "me", "t")
    assert len(rows) == 1 and rows[0]["Brand"] == "Jazz" and rows[0]["Size"] == "90C"


def test_newzealand_is_nz():
    parent_tab = pd.DataFrame([{"parent": "Apple", "grade": "Gala", "country": "NewZealand", "spec": "100",
                                "lot": "", "box_kg": 18.0}])
    df = pa.option_rows("Apple", parent_tab, None, pd.DataFrame(pa.brand_rows_from_seed()))
    origins = pa.choices(df, "origin")
    assert "NZ" in origins and "NewZealand" not in origins
    assert pa.choices(df, "size", origin="NZ", variety="Gala") == ["30C", "100C"]


def test_nz_has_only_graded_gala():
    tab = pd.DataFrame([{"parent": "Apple", "grade": "Gala HG", "country": "NewZealand", "spec": "80c", "box_kg": 17.5},
                        {"parent": "Apple", "grade": "Gala", "country": "Poland", "spec": "100c", "box_kg": 18}])
    df = pa.option_rows("Apple", tab, None)
    assert "Gala" not in pa.choices(df, "variety", origin="NZ") and "Gala HG" in pa.choices(df, "variety", origin="NZ")
    assert pa.choices(df, "variety", origin="Poland") == ["Gala"]


def test_spec_sizes_are_in_count_order():
    tab = pd.DataFrame([{"parent": "Apple", "grade": "Gala HG", "country": "NewZealand", "spec": "80c, 100c, 110c",
                         "box_kg": 17.5}])
    brand = pd.DataFrame([{"Parent SKU": "Apple", "Origin": "NZ", "Variety": "Gala HG", "Size": "110C", "Brand": "Enza"}])
    sw = pa.size_weights(pa.option_rows("Apple", tab, None, brand), origin="NZ", variety="Gala HG")
    assert list(sw) == ["80C", "100C", "110C"]


def test_add_later_saves_in_the_background_and_shows_at_once(tmp_path, monkeypatch):
    """7 Dec: Add queues the line; it shows straight away (waiting) and reaches the sheet without a click."""
    from core.schema import PREPROD_ENTRIES
    from core.sheets import LocalBackend
    b = LocalBackend(tmp_path)
    b.ensure_tabs()
    monkeypatch.setattr(pa, "_after_save", lambda *a, **k: None)     # brand / name lists, report tab: not here
    e = {"production_date": "2026-12-07", "city": "PTP Mumbai", "parent_sku": "Apple", "origin": "Poland",
         "variety": "Gala", "brand": "", "size": "100C", "box_kg": 18, "pcs_per_box": 100, "table_no": "3",
         "boxes_moved": 12, "stock_type": pa.STOCK_TYPES[0], "executive": "Ramesh"}
    eid = pa.add_later(b, e, "w@x.com")
    w = pa.waiting("PTP Mumbai", "2026-12-07", set())
    assert [x["entry"]["entry_id"] for x in w] == [eid] and w[0]["state"] in ("saving", "saved")
    assert pa.waiting("PTP Bangalore", "2026-12-07", set()) == []
    assert pa.flush([eid], 10)
    df = b.read(PREPROD_ENTRIES)
    assert list(df["entry_id"].astype(str)) == [eid] and str(df["saved_by"].iloc[0]) == "w@x.com"
    assert pa.waiting("PTP Mumbai", "2026-12-07", {eid}) == []        # the sheet shows it: forgotten


def test_add_later_keeps_a_failed_line_for_retry(monkeypatch):
    class Bad:
        ok = False

        def append_dicts(self, tab, rows):
            if not self.ok:
                raise RuntimeError("sheet is busy")
            self.rows = rows
    b = Bad()
    monkeypatch.setattr(pa, "_after_save", lambda *a, **k: None)
    eid = pa.add_later(b, {"production_date": "2026-12-07", "city": "X"}, "w@x.com")
    assert pa.flush([eid], 10) is False
    w = pa.waiting("X", "2026-12-07", set())
    assert w[0]["state"] == "failed" and "busy" in w[0]["error"]
    b.ok = True
    pa.retry(eid)
    assert pa.flush([eid], 10) and b.rows[0]["entry_id"] == eid


def test_origin_and_variety_only_from_the_mapping_12_dec():
    parent_tab = pd.DataFrame([{"parent": "Avocado", "grade": "Hass", "country": c, "spec": "18, 20, 22",
                                "lot": "4 kg", "box_kg": 4.0} for c in ("Kenya", "Tanzania")])
    saved = pd.DataFrame([{"parent_sku": "Avocado", "origin": "Peru", "variety": "Fuerte", "brand": "Odd",
                           "size": "20C", "box_kg": "4", "pcs_per_box": "20"},
                          {"parent_sku": "Avocado", "origin": "Kenya", "variety": "Hass", "brand": "Avolife",
                           "size": "18C", "box_kg": "4", "pcs_per_box": "18"}])
    brand_tab = pd.DataFrame([{"Parent SKU": "Avocado", "Origin": "Tanzania", "Variety": "", "Size": "22C",
                               "Brand": "Westfalia"},
                              {"Parent SKU": "Apple", "Origin": "Kenya", "Variety": "", "Size": "", "Brand": "Polka"}])
    df = pa.option_rows("Avocado", parent_tab, saved, brand_tab)
    assert sorted(pa.choices(df, "origin")) == ["Kenya", "Tanzania"]
    assert pa.choices(df, "variety", origin="Kenya") == ["Hass"]
    assert pa.brands(df, "Tanzania", "Hass", "18C") == ["Westfalia"]     # any size
    assert pa.brands(df, "Kenya", "Hass", "22C") == ["Avolife"]          # not Apple's Polka
