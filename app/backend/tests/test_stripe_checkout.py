# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""Checkout is refused while a paid subscription runs, and a failed renewal can reach the billing portal. Stripe is never called."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import stripe
from fastapi import HTTPException

from src.controllers import stripe as controller
from src.helpers import stripe as stripe_helper
from src.schemas.stripe import StripeCheckoutRequest


def _subscription(status: str, amount: int | None = 500) -> stripe.Subscription:
    return stripe.Subscription.construct_from(
        {"id": "sub_1", "status": status, "items": {"data": [{"price": {"unit_amount": amount}}]}}, "sk_test_none"
    )


def _checkout(listing: dict):
    """POST /stripe/checkout for a customer, with what Stripe answers about their subscriptions."""
    user = SimpleNamespace(id=1, email="a@b.c", stripe_id="cus_1")
    with (
        patch.object(stripe_helper, "STRIPE_ENABLED", True),
        patch.object(controller, "STRIPE_ENABLED", True),
        patch.object(controller, "PUBLIC_URL", "https://example.com"),
        patch.object(controller, "USER_STRIPE_PRICE_IDS", ["price_1"]),
        patch.object(controller, "get_user_or_404", return_value=user),
        patch("src.helpers.stripe.stripe.Subscription.list", **listing),
        patch(
            "src.helpers.stripe.stripe.checkout.Session.create", return_value=SimpleNamespace(url="https://pay")
        ) as create,
    ):
        try:
            result = controller.create_user_checkout(
                request=MagicMock(headers={}),
                user=user,
                session=MagicMock(),
                body=StripeCheckoutRequest(price_id="price_1"),
            )
        except HTTPException as e:
            create.assert_not_called()
            return e
        return result


@pytest.mark.parametrize("status", ["active", "trialing", "past_due", "unpaid"])
def test_refuses_a_second_subscription(status):
    error = _checkout({"return_value": SimpleNamespace(data=[_subscription(status)])})
    assert error.status_code == 409
    assert error.headers == {"X-Error-Code": "already_subscribed"}


def test_a_price_without_a_fixed_amount_counts_as_paid():
    assert _checkout({"return_value": SimpleNamespace(data=[_subscription("active", None)])}).status_code == 409


@pytest.mark.parametrize(
    "subscriptions",
    [[], [_subscription("incomplete")], [_subscription("incomplete_expired")], [_subscription("active", 0)]],
    ids=["none", "first payment not made", "first payment expired", "free plan"],
)
def test_lets_a_first_subscription_through(subscriptions):
    assert _checkout({"return_value": SimpleNamespace(data=subscriptions)}).url == "https://pay"


def test_does_not_sell_when_stripe_cannot_tell():
    assert _checkout({"side_effect": stripe.APIConnectionError("down")}).status_code == 500


def test_portal_opens_after_a_failed_renewal():
    user = SimpleNamespace(id=1, stripe_id="cus_1")
    with (
        patch.object(stripe_helper, "STRIPE_ENABLED", True),
        patch.object(controller, "PUBLIC_URL", "https://example.com"),
        patch.object(controller, "get_user_or_404", return_value=user),
        patch(
            "src.helpers.stripe.stripe.Subscription.list",
            return_value=SimpleNamespace(data=[_subscription("past_due")]),
        ),
        patch.object(stripe_helper, "create_billing_portal_session", return_value="https://portal"),
    ):
        response = controller.get_billing_portal(
            return_url="https://example.com/account", user=user, session=MagicMock()
        )
    assert response.url == "https://portal"
