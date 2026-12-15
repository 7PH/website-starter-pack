# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
"""Extra headers reach Mailgun as `h:<Name>` fields."""

from src.helpers import email as email_module


class _Ok:
    status_code = 200


def _sent_data(monkeypatch, **kwargs) -> dict:
    captured = {}
    monkeypatch.setattr(email_module, "MAILGUN_ENABLED", True)
    monkeypatch.setattr(email_module.requests, "post", lambda url, **kw: captured.update(kw["data"]) or _Ok())
    email_module._send_templated_email(
        to_email="ada@example.com",
        subject="Hi",
        template_basename="missing_template",
        context={},
        text_fallback="Body",
        **kwargs,
    )
    return captured


def test_headers_are_sent_as_mailgun_fields(monkeypatch):
    data = _sent_data(
        monkeypatch,
        headers={
            "List-Unsubscribe": "<https://app.example/unsub>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )
    assert data["h:List-Unsubscribe"] == "<https://app.example/unsub>"
    assert data["h:List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"


def test_no_headers_adds_no_fields(monkeypatch):
    assert not any(key.startswith("h:") for key in _sent_data(monkeypatch))
