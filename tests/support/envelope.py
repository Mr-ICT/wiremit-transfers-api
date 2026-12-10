"""Envelope checks shared by the whole suite (R9, R10).

EnvelopeClient is a TestClient that checks every response it receives, so any API test written
with it doubles as a consistency check: exact envelope keys (plus pagination on lists), the
body's status equal to the HTTP status, error true exactly when the status is 4xx/5xx, and the
body valid against the envelope models. /health and the docs pages are the only exceptions (R11).
"""

from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from app.shared.web.envelope import ApiErrorResponse, ApiListResponse, ApiResponse

ENVELOPE_KEYS = ["error", "status", "code", "message", "data", "errors", "meta"]
LIST_ENVELOPE_KEYS = ["error", "status", "code", "message", "data", "pagination", "errors", "meta"]
# Paths that are not part of the API surface: probes and the generated docs.
UNENVELOPED_PATHS = frozenset({"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


def assert_envelope(response: Response) -> dict[str, Any]:
    """Assert response is a well-formed envelope and return its body."""
    body: Any = response.json()
    assert isinstance(body, dict), f"body is not a JSON object: {body!r}"
    keys = list(body)
    assert keys in (ENVELOPE_KEYS, LIST_ENVELOPE_KEYS), f"unexpected envelope keys: {keys}"
    assert body["status"] == response.status_code, "body status differs from the HTTP status (R9)"
    is_error = response.status_code >= 400
    assert body["error"] is is_error, f"error={body['error']!r} with HTTP {response.status_code}"

    if is_error:
        assert keys == ENVELOPE_KEYS, "an error envelope has no pagination"
        ApiErrorResponse.model_validate(body)
    elif keys == LIST_ENVELOPE_KEYS:
        assert isinstance(body["data"], list), "pagination is only sent with a list"
        ApiListResponse[Any].model_validate(body)
    else:
        ApiResponse[Any].model_validate(body)
    return body


def is_checked(response: Response) -> bool:
    if response.request.url.path in UNENVELOPED_PATHS:
        return False
    # 204 No Content and HEAD answers carry no body to check.
    return response.status_code != 204 and response.request.method != "HEAD"


class EnvelopeClient(TestClient):
    """TestClient that asserts the envelope on every response (see module docstring)."""

    def request(self, method: str, url: Any, *args: Any, **kwargs: Any) -> Response:  # type: ignore[override]
        response = super().request(method, url, *args, **kwargs)
        if is_checked(response):
            assert_envelope(response)
        return response


def envelope_client(app: FastAPI, **kwargs: Any) -> EnvelopeClient:
    """An envelope-checking client for app; server exceptions become 500 envelopes by default."""
    kwargs.setdefault("raise_server_exceptions", False)
    return EnvelopeClient(app, **kwargs)
