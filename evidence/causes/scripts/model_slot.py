"""Opt in one model's public connection label. Leave all project files intact."""

import pytest
from mulligan.slots import watch


@pytest.fixture(scope="session", autouse=True)
def observe_model_connection():
    from tests.testmodels import Tournament

    with watch(
        Tournament._meta,
        "default_connection",
        owner="tests.testmodels.Tournament._meta",
        labels=("models", "default"),
    ):
        yield
