"""A module fixture initializes a connection name only once."""

import pytest

from mulligan.slots import watch


class Options:
    __slots__ = ("connection",)

    def __init__(self):
        self.connection = None


options = Options()


@pytest.fixture(scope="session", autouse=True)
def visible():
    with watch(options, "connection", owner="options", labels=["models"]):
        yield


@pytest.fixture(scope="module")
def database():
    options.connection = "models"
    yield
    options.connection = None


def test_open(database):
    assert options.connection == "models"


def test_reset():
    options.connection = None


def test_reuse(database):
    assert options.connection == "models"


def test_not_available():
    pytest.skip("no setup")
