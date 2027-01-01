import os
from collections.abc import Generator
from typing import Any

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        marker = item.get_closest_marker("test_id")
        if marker is not None:
            item.user_properties.append(("test_id", marker.args[0]))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Wertet übersprungene Tests als Fehler, wenn `REQUIRE_INTEGRATION=1` gesetzt ist (CI)."""
    report = yield
    if report.skipped and os.environ.get("REQUIRE_INTEGRATION") == "1":
        reason = call.excinfo.value if call.excinfo is not None else "ohne Angabe"
        report.outcome = "failed"
        report.longrepr = f"Übersprungen trotz REQUIRE_INTEGRATION=1: {reason}"
    return report


@pytest.hookimpl(wrapper=True)
def pytest_report_teststatus(report: pytest.TestReport) -> Generator[None, Any, Any]:
    """Zeigt die Test-ID neben dem Ergebnis, z. B. `PASSED [TC-001]`."""
    result = yield
    test_id = dict(getattr(report, "user_properties", [])).get("test_id")
    if test_id is None or not result or not isinstance(result[2], str) or not result[2]:
        return result
    return result[0], result[1], f"{result[2]} [{test_id}]"
