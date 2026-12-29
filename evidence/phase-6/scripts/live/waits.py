"""Planted items which only wait. They show when more forks can pay."""

import time

import pytest


@pytest.mark.parametrize("n", range(64))
def test_wait(n):
    time.sleep(1)
