# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""Log lines name the request they belong to, so an error with no route in its traceback can still be traced."""

import contextvars
import json
import logging
from types import SimpleNamespace

from src.helpers.logging import JSONFormatter, StandardFormatter, set_request_id, set_request_scope


def _format_in_request(formatter: logging.Formatter) -> str:
    def run():
        set_request_id("abc")
        # Matched: the template, not the path, which can carry a token
        set_request_scope({"method": "GET", "path": "/things/secret", "route": SimpleNamespace(path="/things/{token}")})
        return formatter.format(logging.LogRecord("x", logging.ERROR, "", 0, "boom", None, None))

    return contextvars.copy_context().run(run)


def test_text_logs_carry_request_id_and_route():
    assert _format_in_request(StandardFormatter("%(message)s")) == "[abc GET /things/{token}] boom"


def test_json_logs_carry_the_route():
    assert json.loads(_format_in_request(JSONFormatter()))["route"] == "GET /things/{token}"
