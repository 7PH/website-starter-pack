# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

"""Account-related guards used from controllers."""

from datetime import UTC, datetime, timedelta
from math import ceil

from sqlalchemy.orm import Session

from ..crud.users import get_user_by_id
from .exception import coded_error


def assert_min_account_age(session: Session, user_id: int, min_minutes: int = 10) -> None:
    """Reject requests from accounts created less than ``min_minutes`` ago.

    Blocks signup-and-spam scripts that race through registration then hammer a
    rate-limited endpoint from the fresh account.
    """
    user = get_user_by_id(session, user_id)
    # A confirmed email already shows a real person, and new users often need support right after signup.
    if user is None or user.created_at is None or user.email_confirmed:
        return
    wait = timedelta(minutes=min_minutes) - (datetime.now(UTC) - user.created_at)
    if wait > timedelta(0):
        raise coded_error(
            429,
            "account_too_new",
            "Account too new, try again later.",
            {"Retry-After": str(max(1, ceil(wait.total_seconds())))},
        )
