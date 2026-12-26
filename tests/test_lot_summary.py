import pandas as pd

from core import lot_summary as ls


def _line(customer, parent, name, qty, remark="", variety="", lot="Pcs", city="PTP Chennai"):
    return {"city": city, "customer": customer, "parent_sku": parent, "customer_sku_name": name, "qty": qty,
            "remarks": remark, "variety": variety, "lot": lot, "status": "Submitted"}


def test_chennai_lots_by_variety_lot_and_spec():
    df = pd.DataFrame([
        _line("Zepto", "Apple", "2Pc - Apple Royal Gala Imported", 81, "125C POLAND GALA PACKED", "Gala"),
        _line("Zomato", "Apple", "2Pc - Royal Gala Apple Italy/Poland (300-400 g)", 66, "125c poland gala", "Gala"),
        _line("Swiggy", "Apple", "1Pc - Bulk Apple Red Delicious", 204, "Trky", "RD"),
        _line("Flipkart", "Kiwi", "Kiwi Green (Pack of 3) - FK - Grade A", 87, "36C I KIWI PACKED", lot="Pack"),
        _line("Flipkart", "Mandarin", "1Kg - Mandrain Orange (KG)-FK", 50, "55C CHINA MANDRIN", lot="Kg"),
        _line("Zomato", "Mandarin", "200-250gm - BH-Mini Orange (Imported)", 30, "55c china", lot="Pack"),
        _line("Zepto", "Apple", "2Pc - Apple Royal Gala Imported", 999, "125C", "Gala", city="PTP Bangalore"),
    ])
    out = dict(ls.build(df))
    assert sorted(out) == ["PTP Bangalore", "PTP Chennai"]      # 24 Dec: every city
    t = out["PTP Chennai"]
    gala = t[(t["Variety"] == "Gala") & (t["Customer lot"] == "2PC")].iloc[0]
    assert (gala["Spec"], gala["Zepto"], gala["Zomato"], gala["Total packs"], gala["Need"]) == \
        ("125C", "81", "66", "147", "294 pcs")
    rd = t[t["Variety"] == "RD"].iloc[0]
    assert (rd["Customer lot"], rd["Spec"]) == ("1PC", "not typed")
    kiwi = t[t["Parent SKU"] == "Kiwi"].iloc[0]
    assert (kiwi["Customer lot"], kiwi["Spec"], kiwi["Need"]) == ("3PC", "36mm", "261 pcs")
    man = t[t["Parent SKU"] == "Mandarin"]
    assert sorted(man["Customer lot"]) == ["1Kg", "200-250gm"]
    tot = t[t["Parent SKU"] == "Total Mandarin"].iloc[0]
    assert tot["Total packs"] == "80" and "50 kg" in tot["Need"] and "90 pcs" in tot["Need"]
    assert t[t["Parent SKU"] == "Total Apple"].iloc[0]["Total packs"] == "351"


def test_city_list_can_narrow(monkeypatch):
    monkeypatch.setattr(ls, "cities", lambda: ["Chennai"])
    df = pd.DataFrame([_line("Zepto", "Apple", "2Pc - Apple", 5, "125C", "Gala", city="PTP Bangalore")])
    assert ls.build(df) == []


def test_boxes_and_trays_estimate():
    """24 Dec (user): ≈ boxes / trays per row and per fruit, no spec in the cell; weights are not counts."""
    df = pd.DataFrame([
        _line("Zepto", "Apple", "2Pc - Apple Royal Gala Imported", 104, "125C / 280-330 g · Foam", "Gala"),
        _line("Zepto", "Avocado", "1Pc - Avocado", 428, "20C"),
        _line("Zepto", "Blueberry", "1Punnet - Imported Blueberry", 49, "14mm", lot="Pack"),
        _line("Reliance", "Apple", "1Kg - Apple Royal Gala", 100, "125C", "Gala", lot="Kg"),
        _line("Zepto", "Litchi", "200gm - Litchi", 10, "", lot="Pack"),
    ])
    opts = lambda r: {"A": {"spec": ["125"], "box_kg": 20.0}} if r["parent_sku"] == "Apple" else {}  # noqa: E731
    t = dict(ls.build(df, opts))["PTP Chennai"]
    row = lambda parent, lot: t[(t["Parent SKU"] == parent) & (t["Customer lot"] == lot)].iloc[0]  # noqa: E731
    assert row("Apple", "2PC")["Spec"] == "125C"                     # not "125C, 280C"
    assert row("Apple", "2PC")["≈ Boxes / Trays"] == "≈ 2 Box"       # 208 pcs / 125
    assert row("Apple", "1Kg")["≈ Boxes / Trays"] == "≈ 5 Box"       # 100 kg / 20 kg
    assert row("Avocado", "1PC")["≈ Boxes / Trays"] == "≈ 22 Tray"   # 428 / 20
    assert row("Blueberry", "Punnet")["≈ Boxes / Trays"] == "≈ 5 Tray"   # 49 / 12
    assert t[t["Parent SKU"] == "Total Apple"].iloc[0]["≈ Boxes / Trays"] == "≈ 7 Box"
    assert t[t["Parent SKU"] == "Total Litchi"].iloc[0]["≈ Boxes / Trays"] == "1 no spec"
    assert ls.spec_of("2PCS 280-330 GRMS", "Apple") == ""


def test_gram_pack_counted_as_pieces():
    """24 Dec (user): Zomato 'BH-Mini Orange' 200-250gm is 3 pcs a pack: label kept, Need and boxes in pieces."""
    df = pd.DataFrame([_line("Zomato", "Mandarin", "200-250gm - BH-Mini Orange (Imported)", 520, "55C, 60C", lot="Pack")])
    opts = lambda r: {"China": {"spec": ["55", "60"], "box_kg": 10.0}}  # noqa: E731
    row = dict(ls.build(df, opts))["PTP Chennai"].iloc[0]
    assert (row["Customer lot"], row["Need"], row["≈ Boxes / Trays"]) == ("200-250gm", "1,560 pcs", "≈ 28 Box")


def test_facility_and_country_columns():
    """24 Dec (user): No., Facility, ...; a country named in the remark wins, else the mapped countries."""
    df = pd.DataFrame([
        {**_line("Zepto", "Apple", "2Pc - Apple Royal Gala", 50, "125C POLAND GALA", "Gala"), "facility": "PTP_Kern"},
        {**_line("Swiggy", "Apple", "2Pc - Apple Royal Gala", 20, "125C", "Gala"), "facility": "PTP_Packhouse"},
    ])
    opts = lambda r: {"Italy · Gala": {"spec": ["125"], "box_kg": 18.0, "country": "Italy"}}  # noqa: E731
    t = dict(ls.build(df, opts))["PTP Chennai"]
    assert list(t.columns[:3]) == ["No.", "Facility", "Parent SKU"]
    rows = t[t["Parent SKU"] == "Apple"]
    assert list(rows["Facility"]) == ["PTP_Kern", "PTP_Packhouse"]
    assert list(rows["Country"]) == ["Poland", "Italy"]
    assert ls.named_country("Trky 120C") == "Turkey" and ls.named_country("1PC - Avocado Hass Small Tnz") == "Tanzania"


def test_point_column_and_note_27_dec():
    """27 Dec (user): one column per customer + delivery point ('Swiggy' over 'WH1'); Remarks = the words typed
    after the spec, each once."""
    from core.lot_summary import note_of, point_col
    assert point_col("Swiggy", "Swiggy WH1") == "Swiggy\nWH1"
    assert point_col("Zepto", "Zepto - Yalachanayakanapura") == "Zepto\nYalachanayakanapura"
    assert point_col("Trent", "") == "Trent"
    assert note_of("20C / green, firm") == "green, firm"
    assert note_of("60C") == ""
    assert note_of("Apple 150 Counts") == "Apple 150 Counts"


def test_longan_110gm_pack_27_dec():
    from core import prod_v3
    assert prod_v3.CUSTOMER_LOTS["Longan"][:2] == ["100gm", "110gm"]
