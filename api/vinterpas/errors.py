"""API errors: always ``{"error": "<code>", "message": "<i18n key>"}`` (contract section 5)."""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Raise anywhere in a request; ``create_app`` turns it into a JSON response.

    ``message`` is an i18n key (normally ``errors.<code>``), never display text: the web app
    translates it, so errors read the same in Danish and English."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str | None = None,
        *,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or f"errors.{code}"
        self.extra = extra or {}
        self.headers = headers or {}

    def to_json(self) -> dict[str, Any]:
        return {"error": self.code, "message": self.message, **self.extra}


def bad_request(code: str = "bad_request", **kw: Any) -> ApiError:
    return ApiError(400, code, **kw)


def not_found(code: str = "not_found") -> ApiError:
    return ApiError(404, code)


def forbidden(code: str = "forbidden") -> ApiError:
    return ApiError(403, code)
