# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

"""
Stripe integration helper.
Provides functions for customer management, billing portal, and webhook handling.
"""

import logging
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import stripe
from fastapi import HTTPException

# App params go last in each call's dict, so a key set by the app wins over core's (kwargs would raise on a duplicate).
from .stripe_ext import BILLING_PORTAL_PARAMS, CHECKOUT_SESSION_PARAMS, CUSTOMER_PARAMS

logger = logging.getLogger(__name__)

# In-process TTL cache for /stripe/subscription. Eliminates per-pageload Stripe
# round-trips while keeping the staleness window short (webhook handlers also
# invalidate explicitly). Each worker has its own cache; with N workers and a
# T-second TTL each user costs at most N Stripe calls every T seconds.
_SUBSCRIPTION_CACHE_TTL_SECONDS = 30.0
_subscription_status_cache: dict[str, tuple[float, dict]] = {}
_org_subscription_status_cache: dict[str, tuple[float, dict]] = {}

# Default status dicts for subscriptions (avoid duplication)
_DEFAULT_USER_SUB_STATUS: dict = {
    "is_premium": False,
    "plan": None,
    "expires_at": None,
    "cancel_at_period_end": False,
    "current_period_end": None,
}
_DEFAULT_ORG_SUB_STATUS: dict = {
    "stripe_premium": False,
    "stripe_quota": 0,
    "expires_at": None,
    "cancel_at_period_end": False,
    "price_id": None,
    "current_period_end": None,
}

# Configuration
STRIPE_ENABLED = bool(os.environ.get("STRIPE_API_KEY"))
STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
# (connect, read). Connecting is tried on each of Stripe's addresses in turn, so keep it short.
STRIPE_TIMEOUT_SECONDS = (3, 10)


def init_stripe():
    """Initialize Stripe with API key. Call this at app startup."""
    if STRIPE_ENABLED:
        stripe.api_key = STRIPE_API_KEY
        # The library waits 80s by default, and has no per-call timeout.
        stripe.default_http_client = stripe.new_default_http_client(
            timeout=STRIPE_TIMEOUT_SECONDS, verify_ssl_certs=stripe.verify_ssl_certs, proxy=stripe.proxy
        )
        logger.info("Stripe initialized")


def is_enabled() -> bool:
    """Check if Stripe is configured."""
    return STRIPE_ENABLED


def _customer_metadata(**ids: str) -> dict:
    """App metadata plus core's id, which wins: customer reuse and webhooks look customers up by it."""
    return {**CUSTOMER_PARAMS.get("metadata", {}), **ids}


def sync_org_customer(
    org_id: int,
    email: str,
    name: str,
    existing_stripe_id: str | None = None,
) -> str:
    """
    Sync an organization to Stripe as a customer.
    Creates a new customer if none exists, or updates the existing one.

    Args:
        org_id: Internal organization ID
        email: Organization's email
        name: Organization's name
        existing_stripe_id: Existing Stripe customer ID if any

    Returns:
        Stripe customer ID
    """
    if not STRIPE_ENABLED:
        logger.warning("Stripe not enabled, skipping org customer sync")
        return ""

    try:
        if existing_stripe_id:
            # Update existing customer
            customer = stripe.Customer.modify(
                existing_stripe_id,
                email=email,
                name=name,
                metadata={"org_id": str(org_id)},
            )
            return customer.id

        # Create new customer for organization
        customer = stripe.Customer.create(
            **{**CUSTOMER_PARAMS, "email": email, "name": name, "metadata": _customer_metadata(org_id=str(org_id))}
        )
        return customer.id

    except stripe.error.StripeError as e:
        logger.error(f"Stripe org customer sync error: {e}")
        raise HTTPException(status_code=500, detail="Failed to sync with payment provider") from e


def get_price_details(price_id: str) -> dict | None:
    """
    Get price details from Stripe.

    Returns the full ``price.metadata`` dict as a passthrough so apps can
    label plans with arbitrary keys (tier, seat quota, etc.) without the
    starterpack growing a typed field per use case. ``seats`` is also
    extracted as a typed int for backward compatibility with existing
    callers.

    Args:
        price_id: Stripe price ID

    Returns:
        Dict with price_id, name, amount, currency, seats, interval, metadata
        or None if not found/error.
    """
    if not STRIPE_ENABLED:
        return None

    try:
        price = stripe.Price.retrieve(price_id, expand=["product"])
        product = price.product

        # Get product name
        product_name = product.name if hasattr(product, "name") else "Unknown Plan"

        # Full metadata passthrough (Stripe stores values as strings).
        metadata = dict(price.metadata or {})

        # Typed seats extraction kept for OrganizationPlan back-compat.
        try:
            seats = int(metadata.get("seats", 0))
        except (ValueError, TypeError):
            seats = 0

        # Get billing interval (month, year, etc.)
        interval = price.recurring.interval if price.recurring else "month"

        return {
            "price_id": price.id,
            "name": product_name,
            "amount": price.unit_amount or 0,
            "currency": price.currency,
            "seats": seats,
            "interval": interval,
            "metadata": metadata,
        }

    except stripe.error.StripeError as e:
        logger.warning(f"Stripe price fetch error for {price_id}: {e}")
        return None
    except Exception as e:
        logger.warning(f"Unexpected error fetching price {price_id}: {e}")
        return None


def sync_customer(
    user_id: int,
    email: str,
    name: str,
    existing_stripe_id: str | None = None,
    check_user_exists: Callable[[int], bool] | None = None,
) -> str:
    """
    Sync a user to Stripe as a customer.
    Creates a new customer if none exists, or updates the existing one.
    Will reuse an orphaned customer (linked to deleted user) if found.

    Args:
        user_id: Internal user ID
        email: User's email
        name: User's display name
        existing_stripe_id: Existing Stripe customer ID if any
        check_user_exists: Optional callback to check if a user ID exists in the database.
                          Required to enable orphaned customer reuse.

    Returns:
        Stripe customer ID
    """
    if not STRIPE_ENABLED:
        logger.warning("Stripe not enabled, skipping customer sync")
        return ""

    # No retries: a user is waiting, and Postgres drops a transaction left idle for 30s.
    try:
        if existing_stripe_id:
            # Update existing customer
            customer = stripe.Customer.modify(
                existing_stripe_id,
                email=email,
                name=name,
                metadata={"user_id": str(user_id)},
                max_network_retries=0,
            )
            return customer.id

        # Search for existing customer by email that we can reuse
        existing = stripe.Customer.list(email=email, limit=1, max_network_retries=0)
        if existing.data:
            candidate = existing.data[0]
            linked_user_id = candidate.metadata.get("user_id")

            # Reuse if the linked user no longer exists, or is this one (an earlier create whose reply got lost)
            if linked_user_id and check_user_exists is not None:
                try:
                    if int(linked_user_id) == user_id or not check_user_exists(int(linked_user_id)):
                        stripe.Customer.modify(
                            candidate.id,
                            name=name,
                            metadata={"user_id": str(user_id)},
                            max_network_retries=0,
                        )
                        logger.info(f"Reused Stripe customer {candidate.id}")
                        return candidate.id
                except (ValueError, TypeError):
                    pass  # Invalid linked_user_id, skip reuse

        # Create new customer (default path)
        customer = stripe.Customer.create(
            **{**CUSTOMER_PARAMS, "email": email, "name": name, "metadata": _customer_metadata(user_id=str(user_id))},
            max_network_retries=0,
        )
        return customer.id

    except stripe.error.StripeError as e:
        logger.error(f"Stripe customer sync error: {e}")
        raise HTTPException(status_code=500, detail="Failed to sync with payment provider") from e


def create_subscription(
    stripe_customer_id: str,
    price_id: str,
) -> str | None:
    """
    Create a subscription for a customer.

    Args:
        stripe_customer_id: Stripe customer ID
        price_id: Stripe price ID. Required since v3.4.1 — the
            STRIPE_PRICING_FREE env var fallback was removed alongside
            the auto-create-free-sub flow.

    Returns:
        Subscription ID if created, None otherwise.
    """
    if not STRIPE_ENABLED:
        return None

    try:
        subscription = stripe.Subscription.create(
            customer=stripe_customer_id,
            items=[{"price": price_id}],
        )
        logger.info(f"Created subscription {subscription.id} for customer {stripe_customer_id}")
        return subscription.id

    except stripe.error.StripeError as e:
        logger.error(f"Stripe subscription error: {e}")
        return None


def delete_customer(stripe_customer_id: str) -> None:
    """Delete a Stripe customer. Stripe cancels its subscriptions at once, with no refund."""
    if not STRIPE_ENABLED or not stripe_customer_id:
        return

    try:
        stripe.Customer.delete(stripe_customer_id)
    except stripe.error.InvalidRequestError as e:
        if e.code != "resource_missing":
            logger.error(f"Stripe customer delete error: {e}")
            raise HTTPException(status_code=500, detail="Failed to sync with payment provider") from e
    except stripe.error.StripeError as e:
        logger.error(f"Stripe customer delete error: {e}")
        raise HTTPException(status_code=500, detail="Failed to sync with payment provider") from e


def has_live_subscription(stripe_customer_id: str, *, paid_only: bool = False) -> bool:
    """Whether the customer has a subscription that still runs, a failed renewal included.

    Always asks Stripe, and raises when it can't answer: "no" would let someone pay twice.

    Args:
        stripe_customer_id: Stripe customer ID
        paid_only: ignore free ($0) subscriptions
    """
    if not STRIPE_ENABLED or not stripe_customer_id:
        return False

    try:
        # Without a status, Stripe lists all but the canceled ones.
        subscriptions = stripe.Subscription.list(customer=stripe_customer_id, limit=100)
    except stripe.error.StripeError as e:
        logger.error(f"Stripe subscription check error: {e}")
        raise HTTPException(status_code=500, detail="Failed to check the subscription") from e
    return any(
        sub["status"] in ("active", "trialing", "past_due", "unpaid")
        and not (paid_only and all(item["price"]["unit_amount"] == 0 for item in sub["items"]["data"]))
        for sub in subscriptions.data
    )


def create_billing_portal_session(
    stripe_customer_id: str,
    return_url: str,
) -> str:
    """
    Create a Stripe billing portal session for the customer.

    Args:
        stripe_customer_id: Stripe customer ID
        return_url: URL to return to after portal session

    Returns:
        Billing portal session URL
    """
    if not STRIPE_ENABLED:
        raise HTTPException(status_code=500, detail="Payment provider not configured")

    if not stripe_customer_id:
        raise HTTPException(status_code=400, detail="No payment account linked")

    try:
        session = stripe.billing_portal.Session.create(
            **{"customer": stripe_customer_id, "return_url": return_url, **BILLING_PORTAL_PARAMS}
        )
        return session.url

    except stripe.error.StripeError as e:
        logger.error(f"Stripe billing portal error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create billing portal session") from e


def create_checkout_session(
    stripe_customer_id: str,
    price_id: str,
    success_url: str,
    cancel_url: str,
) -> str:
    """
    Create a Stripe checkout session for subscription.

    Args:
        stripe_customer_id: Stripe customer ID
        price_id: Stripe price ID for the subscription
        success_url: URL to redirect on success
        cancel_url: URL to redirect on cancel

    Returns:
        Checkout session URL
    """
    if not STRIPE_ENABLED:
        raise HTTPException(status_code=500, detail="Payment provider not configured")

    try:
        session = stripe.checkout.Session.create(
            **{
                "customer": stripe_customer_id,
                "payment_method_types": ["card"],
                "line_items": [{"price": price_id, "quantity": 1}],
                "mode": "subscription",
                "success_url": success_url,
                "cancel_url": cancel_url,
                **CHECKOUT_SESSION_PARAMS,
            }
        )
        # The customer's status is about to change: don't serve a cached "not premium" when they return.
        invalidate_subscription_cache(stripe_customer_id)
        return session.url

    except stripe.error.StripeError as e:
        logger.error(f"Stripe checkout error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create checkout session") from e


def verify_webhook_signature(payload: bytes, signature: str) -> dict:
    """
    Verify and parse a Stripe webhook event.

    Args:
        payload: Raw request body
        signature: Stripe-Signature header

    Returns:
        Parsed webhook event

    Raises:
        HTTPException if signature is invalid
    """
    if not STRIPE_WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="Webhook secret not configured")

    try:
        event = stripe.Webhook.construct_event(payload, signature, STRIPE_WEBHOOK_SECRET)
        return event

    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Webhook signature verification failed: {e}")
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from e


def _parse_subscription(sub) -> dict:
    """
    Parse a Stripe subscription and extract common status fields.

    Returns dict with:
        - is_premium: bool - whether subscription has non-zero price
        - price_id: str | None - the price ID
        - seats: int - seats from price metadata (for org subscriptions)
        - cancel_at_period_end: bool
        - expires_at: str | None - ISO date if subscription is canceling
        - current_period_end: str | None - ISO date the current period ends (the renewal date)
    """
    # Fetch subscription items
    sub_items = stripe.SubscriptionItem.list(subscription=sub.id)
    items_list = list(sub_items.auto_paging_iter())

    price_id = items_list[0].price.id if items_list else None

    # Check if this is a paid subscription and get seats
    is_premium = False
    seats = 0
    for item in items_list:
        if item.price.unit_amount and item.price.unit_amount > 0:
            is_premium = True
            if item.price.metadata:
                try:
                    seats = int(item.price.metadata.get("seats", 0))
                except (ValueError, TypeError):
                    seats = 0
            break

    # The customer portal sets cancel_at and leaves cancel_at_period_end false on recent API versions.
    cancel_at = getattr(sub, "cancel_at", None)
    cancel_at_period_end = bool(getattr(sub, "cancel_at_period_end", False) or cancel_at)
    expires_at = datetime.fromtimestamp(cancel_at, tz=UTC).isoformat() if cancel_at else None

    # Newer Stripe API versions moved the period from the subscription to its items.
    period_end = (getattr(items_list[0], "current_period_end", None) if items_list else None) or getattr(
        sub, "current_period_end", None
    )

    return {
        "is_premium": is_premium,
        "price_id": price_id,
        "seats": seats,
        "cancel_at_period_end": cancel_at_period_end,
        "expires_at": expires_at,
        "current_period_end": datetime.fromtimestamp(period_end, tz=UTC).isoformat() if period_end else None,
    }


def _fetch_active_subscription(stripe_customer_id: str) -> dict | None:
    """Return the first active subscription parsed via :func:`_parse_subscription`, or None."""
    if not STRIPE_ENABLED or not stripe_customer_id:
        return None
    try:
        subscriptions = stripe.Subscription.list(
            customer=stripe_customer_id,
            status="active",
            limit=1,
        )
        for sub in subscriptions.auto_paging_iter():
            return _parse_subscription(sub)
    except stripe.error.StripeError as e:
        logger.error(f"Stripe subscription check error: {e}")
    return None


def get_subscription_status(stripe_customer_id: str) -> dict:
    """Return is_premium / plan / expires_at / cancel_at_period_end for a user.

    Cached for ~30s per customer to avoid a Stripe round-trip on every
    authenticated page load. Webhook handlers call
    :func:`invalidate_subscription_cache` so state-changing events show up
    immediately.
    """
    now = time.monotonic()
    cached = _subscription_status_cache.get(stripe_customer_id)
    if cached and now - cached[0] < _SUBSCRIPTION_CACHE_TTL_SECONDS:
        return cached[1].copy()

    parsed = _fetch_active_subscription(stripe_customer_id)
    if not parsed:
        result = _DEFAULT_USER_SUB_STATUS.copy()
    else:
        result = {
            "is_premium": parsed["is_premium"],
            "plan": parsed["price_id"],
            "expires_at": parsed["expires_at"],
            "cancel_at_period_end": parsed["cancel_at_period_end"],
            "current_period_end": parsed["current_period_end"],
        }
    _subscription_status_cache[stripe_customer_id] = (now, result)
    return result.copy()


def get_org_subscription_status(stripe_customer_id: str) -> dict:
    """Return stripe_premium / stripe_quota / expires_at / cancel_at_period_end for an org.

    Cached identically to :func:`get_subscription_status`.
    """
    now = time.monotonic()
    cached = _org_subscription_status_cache.get(stripe_customer_id)
    if cached and now - cached[0] < _SUBSCRIPTION_CACHE_TTL_SECONDS:
        return cached[1].copy()

    parsed = _fetch_active_subscription(stripe_customer_id)
    if not parsed:
        result = _DEFAULT_ORG_SUB_STATUS.copy()
    else:
        result = {
            "stripe_premium": parsed["is_premium"],
            "stripe_quota": parsed["seats"],
            "expires_at": parsed["expires_at"],
            "cancel_at_period_end": parsed["cancel_at_period_end"],
            "price_id": parsed["price_id"],
            "current_period_end": parsed["current_period_end"],
        }
    _org_subscription_status_cache[stripe_customer_id] = (now, result)
    return result.copy()


def invalidate_subscription_cache(stripe_customer_id: str) -> None:
    """Drop both user and org subscription cache entries for a customer.

    Call this from webhook handlers when subscription state changes so the
    next read sees Stripe's updated view immediately rather than waiting for
    the 30s TTL.
    """
    _subscription_status_cache.pop(stripe_customer_id, None)
    _org_subscription_status_cache.pop(stripe_customer_id, None)


# ---------------------------------------------------------------------------
# Customer balance (admin-managed billing ledger)
#
# Stripe's customer.balance convention: negative = customer has credit,
# positive = customer owes. That's counterintuitive for admin UI, so every
# helper below flips the sign at the boundary. In Python-land: positive =
# credit (they've paid us), negative = owed (they're behind). See
# https://docs.stripe.com/invoicing/customer/balance.
# ---------------------------------------------------------------------------


def get_org_balance(stripe_customer_id: str) -> dict:
    """Return the org's running balance + currency (admin sign convention)."""
    if not STRIPE_ENABLED or not stripe_customer_id:
        return {"balance_cents": 0, "currency": "eur"}

    try:
        customer = stripe.Customer.retrieve(stripe_customer_id)
        return {
            "balance_cents": -int(customer.get("balance", 0) or 0),
            "currency": customer.get("currency") or "eur",
        }
    except stripe.error.StripeError as e:
        logger.error(f"Stripe balance fetch error: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch balance") from e


def adjust_org_balance(
    stripe_customer_id: str,
    amount_cents: int,
    description: str,
    currency: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """Record a balance change. Positive = credit them, negative = charge them.

    Pass ``idempotency_key`` for at-least-once callers (cron-driven debits) so
    a retry of the same logical event reuses Stripe's prior transaction instead
    of double-charging.
    """
    if not STRIPE_ENABLED or not stripe_customer_id:
        raise HTTPException(status_code=500, detail="Payment provider not configured")

    if amount_cents == 0:
        raise HTTPException(status_code=400, detail="Amount cannot be zero")

    try:
        resolved_currency = currency
        if not resolved_currency:
            customer = stripe.Customer.retrieve(stripe_customer_id)
            resolved_currency = customer.get("currency") or "eur"

        create_kwargs: dict = {
            "amount": -amount_cents,
            "currency": resolved_currency,
            "description": description,
        }
        if idempotency_key:
            create_kwargs["idempotency_key"] = idempotency_key

        tx = stripe.Customer.create_balance_transaction(
            stripe_customer_id,
            **create_kwargs,
        )
        return {
            "id": tx.id,
            "amount_cents": -int(tx.amount),
            "currency": tx.currency,
            "description": tx.description,
            "created_at": datetime.fromtimestamp(tx.created, tz=UTC).isoformat(),
            "type": tx.type,
        }
    except stripe.error.StripeError as e:
        logger.error(f"Stripe balance adjustment error: {e}")
        raise HTTPException(status_code=500, detail="Failed to adjust balance") from e


def list_org_balance_transactions(stripe_customer_id: str, limit: int = 50) -> list[dict]:
    """Return recent balance transactions, newest first, with flipped sign."""
    if not STRIPE_ENABLED or not stripe_customer_id:
        return []

    try:
        txs = stripe.Customer.list_balance_transactions(stripe_customer_id, limit=limit)
        return [
            {
                "id": tx.id,
                "amount_cents": -int(tx.amount),
                "currency": tx.currency,
                "description": tx.description,
                "created_at": datetime.fromtimestamp(tx.created, tz=UTC).isoformat(),
                "type": tx.type,
            }
            for tx in txs.data
        ]
    except stripe.error.StripeError as e:
        logger.error(f"Stripe balance transaction list error: {e}")
        return []


def get_dashboard_customer_url(stripe_customer_id: str) -> str | None:
    """Return the Stripe dashboard URL for a customer, or None if Stripe isn't configured."""
    if not stripe_customer_id or not STRIPE_API_KEY:
        return None
    prefix = "test/" if STRIPE_API_KEY.startswith("sk_test_") else ""
    return f"https://dashboard.stripe.com/{prefix}customers/{stripe_customer_id}"


def compute_next_cycle_end(interval: str, from_ts: datetime, interval_count: int = 1) -> datetime:
    """Advance a billing cycle boundary by one interval."""
    count = max(1, int(interval_count or 1))
    if interval == "day":
        return from_ts + timedelta(days=count)
    if interval == "week":
        return from_ts + timedelta(weeks=count)
    if interval == "year":
        return from_ts.replace(year=from_ts.year + count)
    # Default: month. Approximate one month as 30 days — keeps things deterministic
    # and avoids the pitfalls of end-of-month arithmetic (e.g. Jan 31 + 1 month).
    return from_ts + timedelta(days=30 * count)
