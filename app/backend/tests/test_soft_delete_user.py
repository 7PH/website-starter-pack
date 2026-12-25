# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Deleting an account must stop its Stripe billing and take the groups it owns along."""

from contextlib import nullcontext
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.controllers import auth as auth_controller
from src.crud import users as crud_users
from src.models.user import UserBase
from src.schemas.user import AccountDeletionConfirm


def _user(stripe_id: str | None) -> UserBase:
    return UserBase(
        id=1,
        email="a@b.c",
        auth_method="password",
        stripe_id=stripe_id,
        is_premium=True,
        has_personal_subscription=True,
        token_version=0,
    )


def test_deletes_stripe_customer_and_clears_billing():
    user = _user("cus_123")
    with patch.object(crud_users, "delete_customer") as delete_customer:
        crud_users.soft_delete_user(MagicMock(), user)
    delete_customer.assert_called_once_with("cus_123")
    assert user.stripe_id is None
    assert user.is_premium is False
    assert user.has_personal_subscription is False
    assert user.deleted_at is not None


def test_skips_stripe_without_customer():
    user = _user(None)
    with patch.object(crud_users, "delete_customer") as delete_customer:
        crud_users.soft_delete_user(MagicMock(), user)
    delete_customer.assert_not_called()
    assert user.deleted_at is not None


def test_revokes_sessions_and_drops_memberships():
    user = _user(None)
    session = MagicMock()
    with patch.object(crud_users, "delete_customer"):
        crud_users.soft_delete_user(session, user)
    assert user.token_version == 1
    statement = session.execute.call_args.args[0]
    assert statement.table.name == "user_organizations"


def test_deletes_owned_groups_of_that_user_only():
    session = MagicMock()
    crud_users.soft_delete_user(session, _user(None))
    statement = session.execute.call_args_list[1].args[0]
    assert statement.table.name == "managed_account_groups"
    assert str(statement.whereclause) == "managed_account_groups.owner_id = :owner_id_1"
    assert statement.compile().params == {"owner_id_1": 1}


def test_blocked_group_deletion_stops_before_stripe():
    """An app table without a cascade blocks it: the account must stay whole, billing included."""
    user = _user("cus_123")
    session = MagicMock()
    session.execute.side_effect = [None, RuntimeError("blocked")]
    with patch.object(crud_users, "delete_customer") as delete_customer, pytest.raises(RuntimeError):
        crud_users.soft_delete_user(session, user)
    delete_customer.assert_not_called()
    session.commit.assert_not_called()
    assert user.deleted_at is None


@pytest.mark.parametrize(
    ("shown", "current", "accepted"),
    [
        ({"managed_account_count": 3}, 3, True),
        ({}, 0, True),
        # Accounts were added after the page loaded
        ({"managed_account_count": 2}, 3, False),
        # An old page sends no count at all
        ({}, 3, False),
    ],
)
def test_deletes_only_when_the_user_was_shown_the_current_account_count(shown, current, accepted):
    with (
        patch.object(auth_controller, "resolve_deletion_token", return_value=(_user(None), {})),
        patch.object(auth_controller, "password_matches", return_value=True),
        patch.object(auth_controller, "count_accounts_for_owner", return_value=current),
        patch.object(auth_controller, "log_event"),
        patch.object(auth_controller, "soft_delete_user") as soft_delete_user,
        nullcontext() if accepted else pytest.raises(HTTPException, match="409"),
    ):
        auth_controller.confirm_account_deletion(
            request=MagicMock(), session=MagicMock(), body=AccountDeletionConfirm(token="t", password="p", **shown)
        )
    assert soft_delete_user.called is accepted
