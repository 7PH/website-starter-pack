# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Small hardening: clean errors instead of 500s or leaked internals, and email changes end old sessions."""

import os

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.controllers import auth as auth_controller
from src.helpers import llm
from src.helpers.auth import decode_access_token
from src.helpers.auth_tokens import create_email_change_token, create_password_reset_token
from src.main import app
from src.schemas.user import EmailChangeConfirm


def test_malformed_json_body_is_a_400():
    response = TestClient(app).post("/v1/users", content=b"{not json", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert "detail" in response.json()


def test_email_link_token_used_as_bearer_is_a_401():
    with pytest.raises(HTTPException) as exc:
        decode_access_token(create_password_reset_token(1, 0))
    assert exc.value.status_code == 401


def test_llm_errors_stay_out_of_the_response(monkeypatch):
    monkeypatch.setattr(llm, "LLM_ENABLED", True)
    with pytest.raises(HTTPException) as exc, llm._llm_available():
        raise RuntimeError("bad key sk-secret for model xyz")
    assert "sk-secret" not in exc.value.detail


def test_email_change_revokes_sessions():
    user = SimpleNamespace(id=1, email="old@example.com", email_confirmed=True, token_version=0, stripe_id=None)
    token = create_email_change_token(1, "old@example.com", "new@example.com", 0)
    with (
        patch.object(auth_controller, "get_user_or_404", return_value=user),
        patch.object(auth_controller, "is_email_taken", return_value=False),
        patch.object(auth_controller, "update_user"),
        patch.object(auth_controller, "sync_existing_user_to_stripe"),
        patch.object(auth_controller, "log_event"),
    ):
        auth_controller.confirm_email_change(session=MagicMock(), body=EmailChangeConfirm(token=token))
    assert user.email == "new@example.com"
    assert user.token_version == 1
