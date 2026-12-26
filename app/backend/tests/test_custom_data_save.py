# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Saving some custom_data fields leaves the other stored ones alone, whichever way they're saved."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from src.controllers import admin, users
from src.models.user import UserBase


class _CustomData(BaseModel):
    theme: str = "light"
    phone: str | None = None


@pytest.mark.parametrize(
    ("module", "save", "body", "extra"),
    [
        (users, users.update_me, "user_change_info", {"current_user": MagicMock()}),
        (admin, admin.update_user_by_admin, "user_update", {"admin": MagicMock(), "user_id": 1}),
    ],
)
def test_only_the_fields_sent_change(monkeypatch, module, save, body, extra):
    row = UserBase(id=1, custom_data={})
    session = MagicMock()

    # Another device saved since this request loaded the row: only the locked read sees it.
    def _refresh(user, **options):
        assert options == {"with_for_update": True}
        user.custom_data = {"theme": "dark"}

    session.refresh.side_effect = _refresh
    monkeypatch.setattr(module, "UserCustomData", _CustomData)
    monkeypatch.setattr(module, "get_user_or_404", lambda *_: row)
    monkeypatch.setattr(module, "log_event", MagicMock())
    monkeypatch.setattr(users, "sync_existing_user_to_stripe", MagicMock())
    monkeypatch.setattr(users, "build_user_read_with_orgs", MagicMock())
    monkeypatch.setattr(admin, "AdminUserRead", MagicMock())

    change = MagicMock(
        first_name=None, last_name=None, display_name=None, username=None, email=None, is_admin=None, is_premium=None
    )
    change.custom_data = _CustomData(phone="123")
    save(request=MagicMock(), session=session, **{body: change}, **extra)

    assert row.custom_data == {"theme": "dark", "phone": "123"}
