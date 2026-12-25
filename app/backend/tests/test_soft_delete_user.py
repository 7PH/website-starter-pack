# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Deleting an account must stop its Stripe billing and take the groups it owns along."""

from unittest.mock import MagicMock, patch

import pytest

from src.crud import users as crud_users
from src.models.user import UserBase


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
    statement = session.execute.call_args_list[0].args[0]
    assert statement.table.name == "managed_account_groups"
    assert str(statement.whereclause) == "managed_account_groups.owner_id = :owner_id_1"
    assert statement.compile().params == {"owner_id_1": 1}


def test_blocked_group_deletion_stops_before_stripe():
    """An app table without a cascade blocks it: the account must stay whole, billing included."""
    user = _user("cus_123")
    session = MagicMock()
    session.execute.side_effect = RuntimeError("blocked")
    with patch.object(crud_users, "delete_customer") as delete_customer, pytest.raises(RuntimeError):
        crud_users.soft_delete_user(session, user)
    delete_customer.assert_not_called()
    session.commit.assert_not_called()
    assert user.deleted_at is None
