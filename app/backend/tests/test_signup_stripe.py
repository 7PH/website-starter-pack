# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""A Stripe failure must not fail a sign-up: the account is already saved by then."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import stripe

from src.helpers import stripe as stripe_helper
from src.helpers.auth import setup_new_user_stripe


@pytest.mark.parametrize(
    "error",
    [stripe.InvalidRequestError("Invalid email address: a@b", "email"), stripe.APIConnectionError("down")],
)
def test_signup_survives_a_stripe_failure(error):
    user = SimpleNamespace(
        id=1, email="a@b", username=None, first_name="Ada", last_name="Love", display_name=None, stripe_id=None
    )
    with (
        patch.object(stripe_helper, "STRIPE_ENABLED", True),
        patch("src.helpers.stripe.stripe.Customer.list", return_value=SimpleNamespace(data=[])),
        patch("src.helpers.stripe.stripe.Customer.create", side_effect=error) as create,
    ):
        setup_new_user_stripe(MagicMock(), user)
    create.assert_called_once()
    assert user.stripe_id is None
