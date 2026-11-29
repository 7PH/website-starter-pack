# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""A deletion email that fails to send doesn't use up the cooldown, so the user can retry."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.controllers import users


def _request(send):
    user = SimpleNamespace(id=3, email="a@example.com", first_name="Ada", display_name=None, username=None)
    with (
        patch.object(users, "get_user_or_404", return_value=user),
        patch.object(users, "send_account_deletion_email", side_effect=send),
        patch.object(users, "log_event"),
    ):
        return users.request_account_deletion(request=MagicMock(), session=MagicMock(), current_user=MagicMock(id=3))


def test_failed_send_can_be_retried_right_away():
    with pytest.raises(HTTPException) as exc:
        _request(RuntimeError("mail down"))
    assert exc.value.status_code == 502
    _request(None)  # no 429


def test_successful_send_starts_the_cooldown():
    _request(None)
    with pytest.raises(HTTPException) as exc:
        _request(None)
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) > 0
