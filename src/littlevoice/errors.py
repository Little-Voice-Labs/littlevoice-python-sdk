"""Exceptions raised by the SDK.

::

    LittleVoiceError                 base of everything the SDK raises
    ├── APIConnectionError           network failure, no HTTP response
    │   └── APITimeoutError          an attempt exceeded ``timeout``
    └── APIError                     any non-2xx response
        ├── AuthenticationError      401
        ├── InsufficientMinutesError 402 (has ``buy_url``)
        ├── PermissionDeniedError    403
        └── RateLimitError           429 (``code``: rate_limited / too_many_concurrent /
                                          daily_passage_limit)

Bad arguments raise the built-in ``TypeError`` or ``ValueError`` before any request is sent.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Union

from .models import Usage

__all__ = [
    "LittleVoiceError",
    "APIConnectionError",
    "APITimeoutError",
    "APIError",
    "AuthenticationError",
    "InsufficientMinutesError",
    "PermissionDeniedError",
    "RateLimitError",
]


class LittleVoiceError(Exception):
    """Base class of every exception the SDK raises."""


class APIConnectionError(LittleVoiceError):
    """The request failed without an HTTP response (DNS, refused connection, reset ...)."""

    def __init__(self, message: str = "Connection error.") -> None:
        super().__init__(message)
        self.message = message


class APITimeoutError(APIConnectionError):
    """An attempt took longer than the client's ``timeout``."""

    def __init__(self, message: str = "Request timed out.") -> None:
        super().__init__(message)


class APIError(LittleVoiceError):
    """The API answered with a non-2xx status.

    Attributes:
        status: HTTP status code.
        code: machine-readable error code, e.g. ``"no_speech"`` or ``"rate_limited"``
            (``"http_error"`` when the body had no ``error`` object). See :class:`ErrorCodes`.
        message: human-readable message.
        docs_url: link to the docs for this error, when the server gave one.
        buy_url: where to buy more minutes (402), when the server gave one.
        retry_after: seconds from the ``Retry-After`` header, if present.
        usage: the ``usage`` block, on keyed calls.
        body: the parsed JSON body (dict), or the raw text when it was not JSON.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int,
        code: str,
        docs_url: Optional[str] = None,
        buy_url: Optional[str] = None,
        retry_after: Optional[float] = None,
        usage: Optional[Usage] = None,
        body: Union[Dict[str, Any], str, None] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.docs_url = docs_url
        self.buy_url = buy_url
        self.retry_after = retry_after
        self.usage = usage
        self.body = body

    def __str__(self) -> str:
        return f"{self.status} {self.code}: {self.message}"


class AuthenticationError(APIError):
    """401: the API key is missing, malformed or revoked."""


class InsufficientMinutesError(APIError):
    """402: the prepaid balance is too small for this clip. Buy more minutes at ``buy_url``.
    Never retried."""


class PermissionDeniedError(APIError):
    """403: the key may not call this endpoint (e.g. its plan does not include it)."""


class RateLimitError(APIError):
    """429. ``code`` is ``rate_limited`` or ``too_many_concurrent`` (retried automatically) or
    ``daily_passage_limit`` (not retried; resets at midnight UTC)."""
