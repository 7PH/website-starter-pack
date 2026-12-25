# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Tests for the POST /auth/code sign-in-by-code endpoint."""

import os

# helpers.db reads APP_DB_* at module load; auth.py reads TOKEN_HASH_SECRET.
os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.controllers.auth import sign_in_with_code
from src.crud.access_codes import generate_code, normalize_code, resolve_code
from src.helpers.hooks import AccessCodeResolution, UserReadAssembled, _reset_hooks_for_tests, on
from src.models.user import UserBase
from src.schemas.user import SignInWithCodeRequest


@pytest.fixture
def reset_hooks():
    """Clear all hook handlers before and after each test."""
    _reset_hooks_for_tests()
    yield
    _reset_hooks_for_tests()


@pytest.fixture(autouse=True)
def no_lockout():
    """No Redis in unit tests: the failure lockout starts clear unless a test says otherwise."""
    with patch("src.controllers.auth.rate_limit_wait", return_value=0) as limited:
        yield limited


def _resolve_with(fn):
    """Register an AccessCodeResolution handler that delegates to ``fn``.

    ``fn`` matches the legacy ``(account_id, code, request) -> UserBase | None``
    shape so the per-test bodies stay short.
    """

    @on(AccessCodeResolution)
    def _handler(_session, event):
        if event.user is None:
            event.user = fn(event.managed_account_id, event.code, event.request)


def _stub_user(user_id: int = 42) -> UserBase:
    """Build a UserBase that looks like a managed account user."""
    user = UserBase()
    user.id = user_id
    user.email = None
    user.first_name = None
    user.last_name = None
    user.display_name = "Étoile"
    user.is_admin = False
    user.is_premium = False
    user.has_personal_subscription = False
    user.auth_method = "access_code"
    user.managed_account_group_id = 7
    user.custom_data = {}
    return user


def _stub_request() -> MagicMock:
    request = MagicMock()
    request.client = SimpleNamespace(host="127.0.0.1")
    request.headers = {}
    return request


def _body(account_id: int = 42, code: str = "OK") -> SignInWithCodeRequest:
    return SignInWithCodeRequest(managed_account_id=account_id, code=code)


class TestSignInWithCode:
    def test_unconfigured_endpoint_returns_404(self, reset_hooks):
        """No validator registered → endpoint behaves as if it doesn't exist."""
        with patch("src.controllers.auth.ensure_rate_limit"), pytest.raises(HTTPException) as exc:
            sign_in_with_code(
                request=_stub_request(),
                session=MagicMock(),
                body=_body(),
            )
        assert exc.value.status_code == 404

    def test_valid_id_and_code_issues_jwt(self, reset_hooks):
        """Validator accepts (account_id, code); we get a Bearer token back."""
        _resolve_with(lambda account_id, code, _req: _stub_user(account_id) if code == "OK" else None)

        with (
            patch("src.controllers.auth.log_event"),
            patch("src.controllers.auth.ensure_rate_limit"),
            # Stub the manager-lookup so the test doesn't depend on a real DB.
            patch("src.helpers.auth.is_premium_effective", return_value=False),
        ):
            result = sign_in_with_code(
                request=_stub_request(),
                session=MagicMock(),
                body=_body(account_id=42, code="OK"),
            )

        assert result.access_token
        assert result.token_type == "bearer"
        assert result.user.id == 42
        assert result.user.auth_method == "access_code"
        assert result.user.email is None
        assert result.user.managed_account_group_id == 7

    def test_sign_in_carries_the_fields_an_app_adds(self, reset_hooks):
        _resolve_with(lambda account_id, _code, _req: _stub_user(account_id))

        @on(UserReadAssembled)
        def _add_tier(_session, event):
            event.extra["tier"] = "gold"

        with (
            patch("src.controllers.auth.log_event"),
            patch("src.controllers.auth.ensure_rate_limit"),
            patch("src.helpers.auth.is_premium_effective", return_value=False),
        ):
            result = sign_in_with_code(request=_stub_request(), session=MagicMock(), body=_body())

        assert result.user.extra == {"tier": "gold"}

    def test_invalid_code_returns_401(self, reset_hooks):
        """Validator returning None surfaces as 401."""
        _resolve_with(lambda _id, _code, _req: None)

        with (
            patch("src.controllers.auth.log_event") as mock_log,
            patch("src.controllers.auth.ensure_rate_limit"),
            pytest.raises(HTTPException) as exc,
        ):
            sign_in_with_code(
                request=_stub_request(),
                session=MagicMock(),
                body=_body(account_id=42, code="NOPE"),
            )

        assert exc.value.status_code == 401
        # The log names the account and holds nothing about the code, not even a hash.
        mock_log.assert_called_once()
        assert mock_log.call_args.kwargs["details"] == {"managed_account_id": 42}

    def test_id_mismatch_returns_401(self, reset_hooks):
        """A correct code paired with the wrong account_id is still rejected."""
        _resolve_with(
            lambda account_id, code, _req: _stub_user(account_id) if (account_id == 42 and code == "OK") else None
        )

        with (
            patch("src.controllers.auth.log_event"),
            patch("src.controllers.auth.ensure_rate_limit"),
            pytest.raises(HTTPException) as exc,
        ):
            sign_in_with_code(
                request=_stub_request(),
                session=MagicMock(),
                body=_body(account_id=99, code="OK"),
            )
        assert exc.value.status_code == 401

    def test_locked_out_pair_rejects_the_right_code(self, reset_hooks, no_lockout):
        """During the failure cooldown even the right code is refused, so guessing gains nothing."""
        no_lockout.return_value = 600
        resolver = MagicMock(return_value=_stub_user())
        _resolve_with(resolver)

        with patch("src.controllers.auth.ensure_rate_limit"), pytest.raises(HTTPException) as exc:
            sign_in_with_code(request=_stub_request(), session=MagicMock(), body=_body(code="OK"))

        assert exc.value.status_code == 429
        assert exc.value.headers == {"Retry-After": "600"}
        resolver.assert_not_called()


@pytest.mark.parametrize(
    ("typed", "expected"),
    [("289zz", "289ZZ"), ("289ZZ", "289ZZ"), (" 28 9-zz ", "289ZZ"), ("z0o1l", "Z0011"), ("ZOIL1", "Z0111")],
)
def test_normalize_code_accepts_how_students_type(typed, expected):
    assert normalize_code(typed) == expected


def test_new_codes_are_7_characters_and_read_back_unchanged():
    code = generate_code()
    assert len(code) == 7
    assert normalize_code(code) == code


def test_codes_issued_with_5_characters_still_resolve():
    session = MagicMock()
    resolve_code(session, 42, "k7m4p")
    params = session.execute.call_args.args[0].compile().params
    assert params["code_1"] == "K7M4P"
