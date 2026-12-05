# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

from fastapi import HTTPException, status


class InvalidTokenException(HTTPException):
    """Custom exception to handle invalid tokens with an appropriate header for authentication challenges"""

    def __init__(self, detail: str = None):
        super().__init__(
            detail=detail or "Could not validate token",
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={
                "WWW-Authenticate": "Bearer error='invalid_token'"
            },  # The client can use this header to know that the token is invalid
        )


def coded_error(status_code: int, code: str, detail: str, headers: dict[str, str] | None = None) -> HTTPException:
    """An HTTPException the frontend can translate: `X-Error-Code` is stable, `detail` stays English for logs."""
    return HTTPException(status_code=status_code, detail=detail, headers={**(headers or {}), "X-Error-Code": code})
