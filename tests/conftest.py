from collections.abc import Generator
from typing import Any

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        marker = item.get_closest_marker("test_id")
        if marker is not None:
            item.user_properties.append(("test_id", marker.args[0]))


@pytest.hookimpl(wrapper=True)
def pytest_report_teststatus(report: pytest.TestReport) -> Generator[None, Any, Any]:
    """Zeigt die Test-ID neben dem Ergebnis, z. B. `PASSED [TC-001]`."""
    result = yield
    test_id = dict(getattr(report, "user_properties", [])).get("test_id")
    if test_id is None or not result or not isinstance(result[2], str) or not result[2]:
        return result
    return result[0], result[1], f"{result[2]} [{test_id}]"
