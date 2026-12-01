# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Wrong passwords are capped per account, not just per IP, and IPv6 rate limits key on the /64."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src.helpers import auth
from src.helpers.ratelimit import get_client_ip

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
