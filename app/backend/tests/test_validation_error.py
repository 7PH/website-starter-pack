# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""Validation errors become a readable 400, including errors on a list item (int index in the location)."""

import os

# helpers.db reads APP_DB_* at import time; seed dummies before importing src.*
os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel

from src import main


class Settings(BaseModel):
    numbers: list[int]


class Body(BaseModel):
    settings: Settings


def test_list_item_error_is_a_400_with_its_index():
    app = FastAPI()
    app.add_exception_handler(RequestValidationError, main.custom_form_validation_error)

    @app.post("/")
    def endpoint(body: Body):
        return {}

    response = TestClient(app).post("/", json={"settings": {"numbers": [1, "x"]}})
    assert response.status_code == 400
    assert response.json()["detail"].startswith("settings.numbers.1: ")
