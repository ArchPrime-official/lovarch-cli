"""Shared test fixtures."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolated_units(monkeypatch):
    """The measurement unit is process state (--units / cli-user-context memo):
    every test starts metric, without the developer's $LOVARCH_UNITS."""
    from lovarch_cli import units

    monkeypatch.delenv("LOVARCH_UNITS", raising=False)
    units.reset()
    yield
    units.reset()
