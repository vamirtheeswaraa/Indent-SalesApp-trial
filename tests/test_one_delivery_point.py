"""28 Dec (user): Create indent takes a customer's only delivery point by itself; several are picked by hand."""


def _page():
    import streamlit as st

    from core import masters
    from pages_src import delivery, state
    m = masters.load_masters()
    m.stores_for = lambda city, customer: {"Swiggy": ["Swiggy WH1", "Swiggy WH2"], "Zomato": ["Zomato_BLR7"]}.get(customer, [])
    delivery.render(m)
    st.text("STORE=" + state.header().store)


def _store(at):
    return next(t.value for t in at.text if t.value.startswith("STORE="))[6:]


def _pick(at, label, value):
    g = next(x for x in at.button_group if x.label == label)
    g.set_value(value).run()
    assert not at.exception


def test_the_only_delivery_point_is_taken():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_page, default_timeout=60)
    at.session_state["user"] = {"email": "a@x.com", "name": "A", "role": "owner_full", "cities": [], "stores": []}
    at.run()
    assert not at.exception
    if any(x.label == "Dispatch City" for x in at.button_group):
        _pick(at, "Dispatch City", "PTP Bangalore")
    _pick(at, "Customer", "Zomato")
    assert _store(at) == "Zomato_BLR7"
    _pick(at, "Customer", "Swiggy")
    assert _store(at) == ""                    # two: the person picks
    _pick(at, "Cux Delivery Point", "Swiggy WH2")
    assert _store(at) == "Swiggy WH2"
    _pick(at, "Customer", "Zomato")
    assert _store(at) == "Zomato_BLR7"
