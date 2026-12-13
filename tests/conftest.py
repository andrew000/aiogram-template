from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Integration tests need PostgreSQL and Redis of the dev stack: `just test-integration`."""
    if os.getenv("RUN_INTEGRATION") == "1":
        return

    skip = pytest.mark.skip(reason="set RUN_INTEGRATION=1 to run PostgreSQL/Redis tests")
    for item in items:
        if item.get_closest_marker("integration"):
            item.add_marker(skip)
