from api import quote

def test_quote():
    assert quote(2) == {"price": 4}
