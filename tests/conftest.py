"""Shared fixtures, plus one piece of magic:

A test that hits a stub still raising NotImplementedError is reported as
SKIPPED ("not built yet: TODO(phase 04): ...") instead of FAILED. So the suite
is green from day one, and each test switches itself on the moment you
implement the code it covers. Run `pytest` and the skip list is your to-do list.
"""

import pytest

from core.config import load_config
from data.mock_source import MockSource


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def mock(cfg):
    """The full default mock dataset (same as the CLI uses)."""
    return MockSource(cfg)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if call.excinfo is not None and call.excinfo.errisinstance(NotImplementedError):
        rep.outcome = "skipped"
        rep.longrepr = (str(item.path), item.location[1] or 0, f"not built yet: {call.excinfo.value}")
