# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""A Stripe failure must not fail a sign-up or a profile change: both are already saved by then."""

import contextlib
import socket
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import stripe
from fastapi import HTTPException

from src.helpers import stripe as stripe_helper
from src.helpers.auth import setup_new_user_stripe, sync_existing_user_to_stripe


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


def test_profile_change_survives_a_stripe_failure():
    user = SimpleNamespace(
        id=1, email="a@b", username=None, first_name="Ada", last_name="Love", display_name=None, stripe_id="cus_1"
    )
    with (
        patch.object(stripe_helper, "STRIPE_ENABLED", True),
        patch("src.helpers.stripe.stripe.Customer.modify", side_effect=stripe.APIConnectionError("down")) as modify,
    ):
        sync_existing_user_to_stripe(user)
    modify.assert_called_once()


def test_a_hanging_stripe_gives_up_after_one_short_try(monkeypatch):
    """Through the real client, against a local server that never answers."""
    hits = []
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(3)

        def accept():
            with contextlib.suppress(OSError):
                while True:
                    hits.append(server.accept()[0])

        threading.Thread(target=accept, daemon=True).start()
        for name in ("api_key", "default_http_client"):
            monkeypatch.setattr(stripe, name, getattr(stripe, name))
        monkeypatch.setattr(stripe, "api_base", f"http://127.0.0.1:{server.getsockname()[1]}")
        monkeypatch.setattr(stripe_helper, "STRIPE_ENABLED", True)
        monkeypatch.setattr(stripe_helper, "STRIPE_API_KEY", "sk_test_fake")
        monkeypatch.setattr(stripe_helper, "STRIPE_TIMEOUT_SECONDS", 0.2)
        stripe_helper.init_stripe()
        with pytest.raises(HTTPException):
            stripe_helper.sync_customer(user_id=1, email="a@example.com", name="Ada", existing_stripe_id="cus_1")
    assert len(hits) == 1


def test_a_customer_already_linked_to_this_user_is_reused():
    """Its create worked but the reply got lost: a second one would never be cleaned up."""
    existing = SimpleNamespace(id="cus_1", metadata={"user_id": "1"})
    with (
        patch.object(stripe_helper, "STRIPE_ENABLED", True),
        patch("src.helpers.stripe.stripe.Customer.list", return_value=SimpleNamespace(data=[existing])),
        patch("src.helpers.stripe.stripe.Customer.modify"),
        patch("src.helpers.stripe.stripe.Customer.create") as create,
    ):
        customer_id = stripe_helper.sync_customer(1, "a@example.com", "Ada", check_user_exists=lambda _: True)
    assert customer_id == "cus_1"
    create.assert_not_called()
