# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Rate limits around passwords: wrong ones per account, reset requests, and IPv6 keyed on the /64."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.controllers import auth as auth_controller
from src.helpers import auth
from src.helpers.ratelimit import get_client_ip
from src.schemas.user import UserPasswordResetRequest

USER = SimpleNamespace(id=7, hashed_password=auth.hash_password("right-password"))


def test_failures_lock_the_account_whatever_the_ip():
    for _ in range(auth.PASSWORD_FAILURES_PER_ACCOUNT):
        assert auth.password_matches(USER, "wrong") is False
    with pytest.raises(HTTPException) as exc:
        auth.password_matches(USER, "right-password")
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) > 0


def test_right_password_passes_and_does_not_count():
    for _ in range(auth.PASSWORD_FAILURES_PER_ACCOUNT + 2):
        assert auth.password_matches(USER, "right-password") is True


def test_missing_password_is_a_failure():
    assert auth.password_matches(USER, None) is False


def _request(ip: str):
    return SimpleNamespace(state=SimpleNamespace(real_ip=ip), headers={}, client=None)


@pytest.mark.parametrize(
    ("ip", "key"),
    [
        ("203.0.113.9", "203.0.113.9"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff:ffff:ffff:ffff", "2001:db8:1:2::/64"),
        ("::ffff:203.0.113.9", "203.0.113.9"),
        ("unknown", "unknown"),
    ],
)
def test_rate_limit_key_groups_ipv6_by_64(ip, key):
    assert get_client_ip(_request(ip)) == key


def _request_reset(ip: str, email: str) -> int:
    """Ask for a reset link, return how many emails went out."""
    user = SimpleNamespace(id=7, email=email, auth_method="password", token_version=0)
    with (
        patch.object(auth_controller, "get_user_by_email", return_value=user),
        patch.object(auth_controller, "greeting_for", return_value="Ada"),
        patch.object(auth_controller, "log_event"),
        patch.object(auth_controller, "send_password_reset_email") as send,
    ):
        auth_controller.request_password_reset(
            request=_request(ip), session=MagicMock(), body=UserPasswordResetRequest(email=email)
        )
    return send.call_count


def test_repeated_reset_request_succeeds_without_a_second_email():
    assert _request_reset("203.0.113.1", "ada@example.com") == 1
    assert _request_reset("203.0.113.2", "ada@example.com") == 0


def test_reset_request_over_the_ip_cap_leaves_the_email_cooldown_alone():
    for i in range(auth_controller.PASSWORD_RESET_IP_DAILY_LIMIT):
        _request_reset("203.0.113.1", f"u{i}@example.com")
    with pytest.raises(HTTPException) as exc:
        _request_reset("203.0.113.1", "ada@example.com")
    assert exc.value.status_code == 429
    assert _request_reset("203.0.113.2", "ada@example.com") == 1
