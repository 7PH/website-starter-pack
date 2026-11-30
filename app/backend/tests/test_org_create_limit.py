# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Organization creation is capped per user per day, so create-delete-create can't reset per-org quotas."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.controllers import organizations
from src.schemas.organization import OrganizationCreate

LIMIT = 3


@pytest.fixture(autouse=True)
def org_stubs():
    with (
        patch.object(organizations, "ORG_SELF_SERVICE_CREATION", True),
        patch.object(organizations, "ORG_MAX_PER_USER", 100),
        patch.object(organizations, "ORG_CREATE_PER_USER_PER_DAY", LIMIT),
        # Memberships drop to 0 after each delete: only the daily cap may refuse.
        patch.object(organizations, "count_user_organizations", return_value=0),
        patch.object(organizations, "create_organization", side_effect=lambda _s, org: org),
        patch.object(organizations, "add_organization_member"),
        patch.object(organizations, "log_event"),
        patch.object(organizations, "_org_to_read", side_effect=lambda _s, org, _u: org),
    ):
        yield


def _create(user):
    return organizations.create_new_organization(
        session=MagicMock(),
        request=MagicMock(),
        user=user,
        org_data=OrganizationCreate(name="Org", email="o@example.com"),
    )


def test_creates_past_the_daily_cap_are_refused_even_after_deleting():
    user = SimpleNamespace(id=1, is_admin=False)
    for _ in range(LIMIT):
        _create(user)  # each one deleted right after: count_user_organizations stays 0
    with pytest.raises(HTTPException) as exc:
        _create(user)
    assert exc.value.status_code == 429
    assert exc.value.headers["X-Error-Code"] == "org_create_limit"
    assert int(exc.value.headers["Retry-After"]) > 0


def test_system_admins_are_not_capped():
    admin = SimpleNamespace(id=2, is_admin=True)
    for _ in range(LIMIT + 2):
        _create(admin)
