from collections.abc import Generator

import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[object]
) -> Generator[None, pytest.TestReport]:
    """Stellt die vergebene `test_id` im Testbericht voran, sodass sie in der Ausgabe erscheint."""
    outcome = yield
    report = outcome.get_result()
    marker = item.get_closest_marker("test_id")
    if marker is not None and marker.args:
        test_id = str(marker.args[0])
        report.nodeid = f"[{test_id}] {report.nodeid}"
