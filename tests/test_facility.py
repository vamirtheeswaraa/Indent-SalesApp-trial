from core import config
from core.models import IndentHeader


def test_facilities_and_defaults():
    assert config.facilities("PTP Bangalore") == ["PTP_Cheemchandra", "PTP_Spar", "PTP_Fusion_Huskur"]
    assert config.facilities("PTP Mumbai") == ["PTP_Nishigandha", "PTP_Satyaraj", "PTP_Hiravathi"]   # 5-6 Dec (user)
    assert config.facilities("PTP Chennai") == ["PTP_Kern", "PTP_Packhouse"]   # 12 Dec (user): dispatch facilities
    assert not config.is_direct_facility("PTP_Kern") and config.facility_of("PTP Chennai") == "PTP_Kern"
    assert config.facilities("PTP Delhi") == ["DS Cold Packhouse", "DS Cold Primary"]   # 14 Dec (user): Delhi facilities
    assert config.facilities("PTP Hyderabad") == ["Packhouse", "DP World", "Bulk Facility", "SL Veggies"]   # 15 Dec (user)
    assert config.is_direct_facility("PTP_Spar") and config.is_direct_facility("ptp_fusion_huskur")
    assert not config.is_direct_facility("PTP_Cheemchandra") and not config.is_direct_facility("")
    assert config.facility_of("PTP Bangalore", "") == "PTP_Cheemchandra"
    assert config.facility_of("PTP Bangalore", float("nan")) == "PTP_Cheemchandra"
    assert config.facility_of("PTP Bangalore", "PTP_Spar") == "PTP_Spar" and config.facility_of("PTP Pune") == "Waykar"


def test_header_keeps_facility_but_does_not_require_it():
    h = IndentHeader("2026-11-27", "PTP Bangalore", "Reliance", "PTP_Fusion_Huskur", "10:00", "PTP_Fusion_Huskur")
    assert h.to_dict()["facility"] == "PTP_Fusion_Huskur" and h.missing() == []
    assert IndentHeader.from_dict({"city": "x"}).facility == ""


def test_chennai_one_indent_per_facility():
    """16 Dec (user): the same Chennai customer / store can have a Kern and a Packhouse indent on a day."""
    from core import config
    assert config.facility_split("PTP Chennai")
    assert config.facility_split("PTP Bangalore")
    assert not config.facility_split("PTP Hyderabad")


def test_cux_city_lists_25_dec():
    from core import config
    assert config.customer_cities("PTP Hyderabad") == ["PTP Hyderabad", "PTP Vijayawada"]
    assert config.customer_cities("PTP Mumbai")[0] == "PTP Mumbai"
    assert config.customer_cities("PTP Coimbatore") == ["PTP Coimbatore", "PTP Kochi", "PTP Trichy"]     # 26 Dec (user)
    assert config.customer_cities("PTP Bangalore") == []      # the page shows only the dispatch city itself


def test_pune_facility_25_dec():
    from core import config
    assert config.facilities("PTP Pune") == ["Waykar", "Pune Virtual"]     # 26 Dec (user): Pune Virtual added
    assert config.facilities("PTP Coimbatore") == ["Sulur", "CBE Bulk"]     # 26 Dec (user): CBE Bulk added


def test_sl_veggies_only_its_customer_25_dec():
    from core import config
    assert config.facility_customers("SL Veggies") == ["SL Veggies"]
    assert config.facility_stores("SL Veggies") == ["SL Veggies", "Ratnadeep"]
    assert config.facility_customers("Packhouse") == [] and config.facility_stores("Packhouse") == []


def test_pune_customers_25_dec():
    from core import config
    assert config.city_customers("PTP Pune") == ["Swiggy", "Zomato", "Zepto", "Reliance", "VH WAYKAR"]
    assert config.city_customers("PTP Bangalore") == []


def test_chennai_starts_on_packhouse():
    # 26 Dec (user): Packhouse is picked first on Create indent in Chennai; the list order and
    # what an old blank-facility row counts as stay as they were
    assert config.default_facility("PTP Chennai") == "PTP_Packhouse"
    assert config.facilities("PTP Chennai")[0] == "PTP_Kern" and config.facility_of("PTP Chennai") == "PTP_Kern"
    assert config.default_facility("PTP Pune") == "Waykar" and config.default_facility("PTP Nowhere") == ""
