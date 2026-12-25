

def test_hidden_cities_12_dec():
    """12 Dec (user): PTP Nashik and PTP Trichy are not offered anywhere (sheet rows kept)."""
    import pandas as pd
    from core import masters
    m = masters.Masters.__new__(masters.Masters)
    m.stores = pd.DataFrame({"City": ["PTP Bangalore", "PTP Nashik"], "Customer": ["A", "B"]})
    m.sku = pd.DataFrame({"City": ["PTP Trichy", "PTP Mumbai", "ptp  nashik"]})
    assert m.cities() == ["PTP Bangalore", "PTP Mumbai", "PTP Pune"]   # Pune after Mumbai (25 Dec)
