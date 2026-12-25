# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Tokens are checked against the DB: a bumped token_version signs the user out everywhere."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from fastapi import HTTPException

from src.constants import (
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_ALGORITHM,
    JWT_IMPERSONATION_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
)
from src.controllers import admin as admin_controller
from src.controllers import auth as auth_controller
from src.controllers import users as users_controller
from src.crud import users as crud_users
from src.helpers.auth import create_access_token, decode_access_token, get_current_user
from src.helpers.auth_tokens import create_email_change_token, create_password_reset_token
from src.models.user import UserBase
from src.schemas.admin import AdminUserUpdate
from src.schemas.user import EmailChangeConfirm, PasswordResetConfirmJWT, UserChangePassword, UserRead


def _row(user_id=1, *, token_version=0, is_admin=False, **kwargs) -> UserBase:
    return UserBase(
        id=user_id,
        email=f"u{user_id}@example.com",
        auth_method="password",
        is_admin=is_admin,
        is_premium=False,
        has_personal_subscription=False,
        email_confirmed=True,
        token_version=token_version,
        custom_data={},
        **kwargs,
    )


def _token(row: UserBase, *, claims_admin: bool = False, **kwargs) -> str:
    read = UserRead.model_validate(row)
    read.is_admin = claims_admin
    return create_access_token(read, token_version=row.token_version, **kwargs).access_token


def _rows(*rows):
    by_id = {r.id: r for r in rows}
    return patch.object(crud_users, "get_user_by_id", side_effect=lambda _s, uid, **_: by_id.get(uid))


def test_current_user_reads_admin_and_email_confirmed_from_db():
    row = _row()
    token = _token(row, claims_admin=True)
    row.email_confirmed = False
    with _rows(row):
        user = get_current_user(token, MagicMock())
    assert user.is_admin is False
    assert user.email_confirmed is False


def test_bumped_token_version_rejects_old_token():
    row = _row()
    token = _token(row)
    row.token_version = 1
    with _rows(row), pytest.raises(HTTPException) as exc:
        get_current_user(token, MagicMock())
    assert exc.value.status_code == 401


def test_token_without_version_claim_matches_default():
    """Sessions issued before the upgrade stay valid."""
    row = _row()
    payload = decode_access_token(_token(row))
    del payload["data"]["token_version"]
    legacy = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    with _rows(row):
        assert get_current_user(legacy, MagicMock()).id == row.id


def test_deleted_user_token_is_rejected():
    token = _token(_row())
    with _rows(), pytest.raises(HTTPException) as exc:
        get_current_user(token, MagicMock())
    assert exc.value.status_code == 401


def test_impersonation_token_dies_when_admin_is_demoted():
    admin, target = _row(1, is_admin=True), _row(2)
    token = _impersonation_token(admin, target)
    with _rows(admin, target):
        assert get_current_user(token, MagicMock()).id == target.id
    admin.is_admin = False
    with _rows(admin, target), pytest.raises(HTTPException):
        get_current_user(token, MagicMock())


def _impersonation_token(admin: UserBase, target: UserBase) -> str:
    return create_access_token(
        UserRead.model_validate(admin),
        token_version=target.token_version,
        impersonating_as=UserRead.model_validate(target),
        actor_token_version=admin.token_version,
    ).access_token


def test_impersonation_token_dies_when_admin_sessions_are_revoked():
    admin, target = _row(1, is_admin=True), _row(2)
    token = _impersonation_token(admin, target)
    admin.token_version = 1  # eg the admin changed their password
    with _rows(admin, target), pytest.raises(HTTPException) as exc:
        get_current_user(token, MagicMock())
    assert exc.value.status_code == 401


def test_stop_impersonation_needs_a_live_impersonation_token():
    """Stopping hands back an admin token, so it must check the impersonation token like any request."""
    from fastapi.routing import APIRoute

    from src.helpers.auth import get_current_user as dependency

    route = next(
        r
        for r in admin_controller.router.routes
        if isinstance(r, APIRoute) and r.endpoint is admin_controller.stop_impersonation
    )
    assert dependency in [d.call for d in route.dependant.dependencies]


def test_open_as_token_dies_when_owner_sessions_are_revoked():
    owner, account = _row(1), _row(3)
    token = create_access_token(
        UserRead.model_validate(owner),
        token_version=account.token_version,
        open_as_managed_account=UserRead.model_validate(account),
        actor_token_version=owner.token_version,
    ).access_token
    with _rows(owner, account):
        assert get_current_user(token, MagicMock()).id == account.id
    owner.token_version = 1
    with _rows(owner, account), pytest.raises(HTTPException):
        get_current_user(token, MagicMock())


def test_refresh_refuses_stale_token_even_inside_cooldown():
    row = _row()
    token = _token(row)
    row.token_version = 1
    with _rows(row), pytest.raises(HTTPException) as exc:
        users_controller.refresh_token(session=MagicMock(), token=token)
    assert exc.value.status_code == 401


def test_refresh_issues_token_with_current_version():
    row = _row(token_version=3)
    payload = decode_access_token(_token(row))
    del payload["iat"]  # minted before iat existed: refreshes right away
    old = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    with (
        _rows(row),
        patch.object(users_controller, "build_user_read_with_orgs", return_value=UserRead.model_validate(row)),
    ):
        fresh = users_controller.refresh_token(session=MagicMock(), token=old)
    assert fresh.access_token != old
    assert decode_access_token(fresh.access_token)["data"]["token_version"] == 3


def _refresh(token: str, *rows: UserBase, past_cooldown: bool):
    if past_cooldown:
        payload = decode_access_token(token)
        del payload["iat"]  # minted before iat existed: refreshes right away
        token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    with (
        _rows(*rows),
        patch.object(users_controller, "build_user_read_with_orgs", return_value=UserRead.model_validate(rows[-1])),
    ):
        return users_controller.refresh_token(session=MagicMock(), token=token)


@pytest.mark.parametrize("past_cooldown", [False, True])
def test_refresh_keeps_impersonation(past_cooldown):
    """Losing it hides the "viewing as" banner and leaves the admin stuck as the target."""
    # Different versions, so swapping the target's and the admin's would fail
    admin, target = _row(1, is_admin=True, token_version=2), _row(2, token_version=5)
    refreshed = _refresh(_impersonation_token(admin, target), admin, target, past_cooldown=past_cooldown)
    assert refreshed.token_parsed.user.id == target.id
    assert refreshed.token_parsed.real_admin_id == admin.id
    data = decode_access_token(refreshed.access_token)["data"]
    assert (data["token_version"], data["actor_token_version"]) == (5, 2)
    real_admin_id = data["real_admin_id"]
    with (
        patch.object(admin_controller, "get_user_by_id", return_value=admin),
        patch.object(admin_controller, "log_event"),
    ):
        stopped = admin_controller.stop_impersonation(
            session=MagicMock(), request=MagicMock(), real_admin_id=real_admin_id, _current_user=None
        )
    assert stopped.user.id == admin.id
    # Still tied to the admin's sessions after the refresh
    admin.token_version = 1
    with _rows(admin, target), pytest.raises(HTTPException):
        get_current_user(refreshed.access_token, MagicMock())


def _open_as_token(owner: UserBase, account: UserBase) -> str:
    return create_access_token(
        UserRead.model_validate(owner),
        token_version=account.token_version,
        open_as_managed_account=UserRead.model_validate(account),
        actor_token_version=owner.token_version,
    ).access_token


@pytest.mark.parametrize("past_cooldown", [False, True])
def test_refresh_keeps_open_as(past_cooldown):
    owner, account = _row(1, token_version=2), _row(3, token_version=5)
    token = _open_as_token(owner, account)
    refreshed = _refresh(token, owner, account, past_cooldown=past_cooldown)
    assert refreshed.token_parsed.parent_user_id == owner.id
    data = decode_access_token(refreshed.access_token)["data"]
    assert (refreshed.token_parsed.user.id, data["parent_user_id"], data["real_admin_id"]) == (3, 1, None)
    assert (data["token_version"], data["actor_token_version"]) == (5, 2)
    owner.token_version = 3
    with _rows(owner, account), pytest.raises(HTTPException):
        get_current_user(refreshed.access_token, MagicMock())


def test_password_change_revokes_and_returns_fresh_token():
    row = _row(hashed_password="hash")
    with (
        patch.object(users_controller, "get_user_or_404", return_value=row),
        patch.object(users_controller, "password_matches", return_value=True),
        patch.object(users_controller, "update_user"),
        patch.object(users_controller, "log_event"),
        patch("src.helpers.auth.build_user_read_with_orgs", return_value=UserRead.model_validate(row)),
    ):
        result = users_controller.update_my_password(
            request=MagicMock(),
            session=MagicMock(),
            user_change_pwd=UserChangePassword(old_password="old-password", new_password="new-password"),
            current_user=MagicMock(id=row.id),
        )
    assert row.token_version == 1
    assert decode_access_token(result.access_token)["data"]["token_version"] == 1


def test_reset_link_works_once():
    row = _row(hashed_password="hash")
    body = PasswordResetConfirmJWT(
        token=create_password_reset_token(row.id, row.token_version), password="new-password"
    )
    with (
        patch.object(auth_controller, "get_user_or_404", return_value=row),
        patch.object(auth_controller, "update_user"),
        patch.object(auth_controller, "log_event"),
    ):
        auth_controller.reset_password(request=MagicMock(), session=MagicMock(), body=body)
        assert row.token_version == 1
        with pytest.raises(HTTPException) as exc:
            auth_controller.reset_password(request=MagicMock(), session=MagicMock(), body=body)
    assert exc.value.status_code == 400


def test_password_reset_cancels_a_pending_email_change():
    row = _row(hashed_password="hash")
    pending = create_email_change_token(row.id, row.email, "new@example.com", row.token_version)
    reset = PasswordResetConfirmJWT(
        token=create_password_reset_token(row.id, row.token_version), password="new-password"
    )
    with (
        patch.object(auth_controller, "get_user_or_404", return_value=row),
        patch.object(auth_controller, "update_user"),
        patch.object(auth_controller, "log_event"),
        patch.object(auth_controller, "is_email_taken", return_value=False),
        patch.object(auth_controller, "sync_existing_user_to_stripe"),
    ):
        auth_controller.reset_password(request=MagicMock(), session=MagicMock(), body=reset)
        with pytest.raises(HTTPException) as exc:
            auth_controller.confirm_email_change(session=MagicMock(), body=EmailChangeConfirm(token=pending))
    assert exc.value.status_code == 400
    assert row.email == "u1@example.com"


def test_only_impersonation_tokens_are_short_lived():
    def minutes(token: str) -> float:
        payload = decode_access_token(token)
        return (payload["exp"] - payload["iat"]) / 60

    admin, target = _row(1, is_admin=True), _row(2)
    impersonation = _impersonation_token(admin, target)
    refreshed = _refresh(impersonation, admin, target, past_cooldown=True).access_token
    assert minutes(impersonation) == minutes(refreshed) == JWT_IMPERSONATION_EXPIRE_MINUTES
    assert minutes(_token(target)) == minutes(_open_as_token(admin, target)) == JWT_ACCESS_TOKEN_EXPIRE_MINUTES


def test_admin_demotion_revokes_sessions():
    row = _row(is_admin=True)
    with (
        patch.object(admin_controller, "get_user_or_404", return_value=row),
        patch.object(admin_controller, "update_user"),
        patch.object(admin_controller, "log_event"),
    ):
        admin_controller.update_user_by_admin(
            session=MagicMock(),
            request=MagicMock(),
            admin=MagicMock(),
            user_id=row.id,
            user_update=AdminUserUpdate(is_admin=False),
        )
    assert row.token_version == 1


def test_refresh_ends_open_as_once_the_owner_may_no_longer_manage_groups():
    owner, account = _row(1), _row(3)
    token = _open_as_token(owner, account)
    with (
        patch("src.helpers.policies.fire", return_value=SimpleNamespace(allow=False)),
        pytest.raises(HTTPException) as exc,
    ):
        _refresh(token, owner, account, past_cooldown=True)
    assert exc.value.status_code == 401


def test_impersonation_starts_with_the_target_built_like_a_refresh():
    """Otherwise premium inherited from a group only shows after the first refresh."""
    admin, target = _row(1, is_admin=True), _row(2)
    inherited = UserRead.model_validate(target).model_copy(update={"is_premium": True})
    with (
        patch.object(admin_controller, "get_user_or_404", side_effect=lambda _s, uid: {1: admin, 2: target}[uid]),
        patch.object(admin_controller, "build_user_read_with_orgs", return_value=inherited),
        patch.object(admin_controller, "log_event"),
    ):
        started = admin_controller.start_impersonation(
            session=MagicMock(),
            request=MagicMock(),
            admin=UserRead.model_validate(admin),
            body=SimpleNamespace(user_id=2),
        )
    assert decode_access_token(started.access_token)["data"]["is_premium"] is True
