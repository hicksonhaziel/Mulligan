"""Three tests, each fine alone. The second leaves something behind."""

prices = {"tea": 3}


def test_price():
    assert prices["tea"] == 3


def test_sale():
    prices["tea"] -= 1
    assert prices["tea"] == 2


def test_receipt():
    assert sum(prices.values()) == 3
