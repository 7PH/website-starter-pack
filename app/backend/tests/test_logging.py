# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""Log lines name the request they belong to, so an error with no route in its traceback can still be traced."""

import contextvars
import json
import logging

from src.helpers.logging import JSONFormatter, StandardFormatter, set_request_id, set_request_route


def _format_in_request(formatter: logging.Formatter) -> str:
    def run():
        set_request_id("abc")
        set_request_route("GET", "/things/7")
        return formatter.format(logging.LogRecord("x", logging.ERROR, "", 0, "boom", None, None))

    return contextvars.copy_context().run(run)


def test_text_logs_carry_request_id_and_route():
    assert _format_in_request(StandardFormatter("%(message)s")) == "[abc GET /things/7] boom"


def test_json_logs_carry_the_route():
    assert json.loads(_format_in_request(JSONFormatter()))["route"] == "GET /things/7"
