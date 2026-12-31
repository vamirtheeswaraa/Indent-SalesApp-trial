"""17 Dec: the second service account for the ops trackers / production masters (core/accounts.py)."""
import json

import pytest

from core import accounts, config, sheet_registry
from core import sheets as sh

DEL = sheet_registry.SHEETS["ops_del"][0]
MAIN = sheet_registry.SHEETS["main"][0]
BLR_PROD = sheet_registry.SHEETS["prod_blr"][0]

KEY = {"type": "service_account", "project_id": "p", "private_key_id": "k1",
       "private_key": "-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n",
       "client_email": "feeds@p.iam.gserviceaccount.com", "token_uri": "https://oauth2.googleapis.com/token"}


class FakeHTTP:
    pass


class FakeClient:
    def __init__(self, n):
        self.n = n
        self.http_client = FakeHTTP()


@pytest.fixture
def secrets(monkeypatch):
    vals = {}
    monkeypatch.setattr(config, "get", lambda k, d=None: vals.get(k, d))
    accounts.reset()
    yield vals
    accounts.reset()


@pytest.fixture
def second(monkeypatch):
    c2 = FakeClient(2)
    monkeypatch.setattr(accounts, "_second_client",
                        lambda: c2 if accounts.second_info() else None)
    return c2


def test_nothing_listed_everything_on_account_1(secrets, second):
    secrets["gcp_service_account_json_2"] = json.dumps(KEY)
    c1 = FakeClient(1)
    assert accounts.client_for(DEL, c1) is c1
    assert accounts.summary() == "account2=-"


def test_listed_sheet_uses_account_2_others_stay(secrets, second):
    secrets["gcp_service_account_json_2"] = json.dumps(KEY)
    secrets["account_2_sheets"] = ["ops_del"]
    c1 = FakeClient(1)
    assert accounts.client_for(DEL, c1) is second
    assert accounts.client_for(BLR_PROD, c1) is c1
    assert accounts.client_for(MAIN, c1) is c1
    assert accounts.summary() == "account2=ops_del"


def test_main_and_others_can_never_move(secrets, second):
    secrets["gcp_service_account_json_2"] = json.dumps(KEY)
    secrets["account_2_sheets"] = ["main", "mapping", "avo", "ops_del"]
    assert accounts.listed() == {"ops_del"}
    assert accounts.client_for(MAIN, FakeClient(1)).n == 1


def test_no_key_falls_back_to_account_1(secrets, second):
    secrets["account_2_sheets"] = ["ops_del"]
    c1 = FakeClient(1)
    assert accounts.client_for(DEL, c1) is c1
    assert "NO KEY" in accounts.summary()


def test_broken_key_falls_back(secrets, second):
    secrets["account_2_sheets"] = ["ops_del"]
    secrets["gcp_service_account_json_2"] = "{not json"
    assert accounts.second_info() is None
    assert accounts.client_for(DEL, FakeClient(1)).n == 1
    secrets["gcp_service_account_json_2"] = json.dumps({**KEY, "private_key": "nope"})
    assert accounts.second_info() is None


def test_key_given_as_a_table_also_works(secrets):
    secrets["gcp_service_account_json_2"] = dict(KEY)
    assert accounts.second_email() == KEY["client_email"]


def test_no_google_connection_stays_none(secrets, second):
    secrets["gcp_service_account_json_2"] = json.dumps(KEY)
    secrets["account_2_sheets"] = ["ops_del"]
    assert accounts.client_for(DEL, None) is None


def test_traffic_counted_per_account(monkeypatch):
    sh.SHEET_STATS.clear()
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{DEL}/values/A1"
    sh._count_sheet("GET", url, 2)
    sh._count_sheet("POST", url, 2)
    sh._count_sheet("GET", url, 1)
    assert sh.SHEET_STATS["ops_del@2"] == [1, 1]
    assert sh.SHEET_STATS["ops_del"] == [1, 0]
    sh.SHEET_STATS.clear()


def test_the_counter_reads_the_account_mark(monkeypatch):
    """The gspread hook passes the client's mark on: 2 for the second account's client, 1 otherwise."""
    from gspread.http_client import HTTPClient

    class R:
        status_code = 200
    monkeypatch.setattr(HTTPClient, "request", lambda self, method, endpoint, *a, **k: R())
    seen = []
    monkeypatch.setattr(sh, "_count_sheet", lambda m, u, a=1: seen.append(a))
    monkeypatch.setattr(sh, "_log_traffic", lambda *a, **k: seen.append(("log", a[-1])))
    monkeypatch.setattr(sh, "_page_google", lambda *a: None)
    sh._install_sheet_counter()          # wraps the fake request the same way as the real one
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{DEL}/values/A1"
    one, two = HTTPClient.__new__(HTTPClient), HTTPClient.__new__(HTTPClient)
    two._mt_account = 2
    HTTPClient.request(one, "GET", url)
    HTTPClient.request(two, "GET", url)
    assert seen == [1, ("log", 1), 2, ("log", 2)]


def test_dispatch_sync_sends_the_listed_tracker_through_account_2(monkeypatch, secrets, second):
    import pandas as pd

    from core import dispatch_sync as ds
    secrets["gcp_service_account_json_2"] = json.dumps(KEY)
    secrets["account_2_sheets"] = ["ops_del"]
    c1 = FakeClient(1)

    class B:
        client = c1
    monkeypatch.setattr(config, "trial_copy", lambda: False)
    monkeypatch.setattr(ds, "targets", lambda: [{"id": DEL, "cities": ["PTP Delhi"]},
                                                {"id": sheet_registry.SHEETS["ops_blr"][0], "cities": ["PTP Bangalore"]}])
    used = {}
    monkeypatch.setattr(ds, "_sync_one", lambda client, tgt, lines, m, today: used.setdefault(tgt["cities"][0], client.n))
    ds.sync(B(), lines=pd.DataFrame(), m=object())
    assert used == {"PTP Delhi": 2, "PTP Bangalore": 1}
