import json
import logging
import sys

import pytest

from app.core.logging import JsonFormatter


@pytest.mark.test_id("TC-004")
def test_formats_message_and_extra_fields_as_json() -> None:
    record = logging.makeLogRecord(
        {"name": "test", "levelname": "INFO", "msg": "Hallo %s", "args": ("Welt",), "gateway": "g1"}
    )
    entry = json.loads(JsonFormatter().format(record))
    assert entry.pop("timestamp").endswith("+00:00")
    assert entry == {"level": "INFO", "logger": "test", "message": "Hallo Welt", "gateway": "g1"}


@pytest.mark.test_id("TC-005")
def test_includes_exception_on_a_single_line() -> None:
    try:
        raise ValueError("kaputt")
    except ValueError:
        record = logging.makeLogRecord({"msg": "Fehler", "exc_info": sys.exc_info()})
    output = JsonFormatter().format(record)
    assert "\n" not in output
    assert "ValueError: kaputt" in json.loads(output)["exception"]
