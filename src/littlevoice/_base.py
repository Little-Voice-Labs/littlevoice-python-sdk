"""Request building, error mapping and retry policy shared by the sync and async clients."""

from __future__ import annotations

import json
import math
import os
import re
import random
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import unquote, urlsplit
from typing import IO, Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

import httpx

from ._version import __version__
from .constants import ErrorCodes
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    InsufficientMinutesError,
    LittleVoiceError,
    PermissionDeniedError,
    RateLimitError,
)
from .models import Usage

DEFAULT_BASE_URL = "https://api.littlevoicelabs.com"
DEFAULT_TIMEOUT = 300.0
DEFAULT_MAX_RETRIES = 2
USER_AGENT = f"littlevoice-python/{__version__}"

MAX_RETRY_AFTER = 60.0
RETRY_STATUSES = frozenset({408, 502, 503, 504})
RETRY_429_CODES = frozenset({ErrorCodes.RATE_LIMITED, ErrorCodes.TOO_MANY_CONCURRENT})

AudioInput = Union[bytes, bytearray, memoryview, "os.PathLike[str]", str, httpx.URL, IO[bytes]]
"""Audio: a path to a file, an http(s) URL (a str starting with ``http://`` or ``https://``, or an
``httpx.URL``), raw bytes, or a binary file-like object (anything with ``read()`` returning bytes).
WAV, FLAC, MP3, M4A, OGG or WebM; the server detects the format."""

MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
"""Audio downloaded from a URL may be at most 50 MB."""

FormValue = Union[str, int, float]


@dataclass
class Config:
    api_key: Optional[str]
    base_url: str
    timeout: float
    max_retries: int


def make_config(
    api_key: Optional[str], base_url: Optional[str], timeout: Optional[float], max_retries: Optional[int]
) -> Config:
    # An explicit key (even "") wins over the environment; surrounding whitespace is trimmed, and
    # a blank key means no key (as in the Java SDK).
    key = api_key if api_key is not None else os.environ.get("LITTLEVOICE_API_KEY")
    key = key.strip() if key else None
    url = base_url or os.environ.get("LITTLEVOICE_BASE_URL") or DEFAULT_BASE_URL
    t = DEFAULT_TIMEOUT if timeout is None else float(timeout)
    if t <= 0:
        raise ValueError("timeout must be greater than 0")
    n = DEFAULT_MAX_RETRIES if max_retries is None else max_retries
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("max_retries must be an integer >= 0")
    return Config(api_key=key or None, base_url=url.rstrip("/"), timeout=t, max_retries=n)


def default_headers(config: Config) -> Dict[str, str]:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    return headers


# --- request building -------------------------------------------------------------------------


@dataclass
class Audio:
    data: bytes
    filename: str
    url: Optional[str] = None
    """Set while the audio is still to be downloaded from this URL (see ``download_request``)."""


def _base_name(name: str) -> str:
    """The last part of a path ("/tmp/x/ship.wav" -> "ship.wav"), so no directories are sent."""
    return re.split(r"[\\/]", name)[-1]


def _url_of(audio: Any) -> Optional[str]:
    """The URL when ``audio`` is an ``httpx.URL`` or a str starting with http:// or https://."""
    if isinstance(audio, httpx.URL):
        return str(audio)
    if isinstance(audio, str) and audio[:8].lower().startswith(("http://", "https://")):
        return audio
    return None


def url_filename(url: str) -> str:
    """The last path segment of a URL, without query or fragment ("audio" when there is none)."""
    path = urlsplit(url).path
    return unquote(path.rsplit("/", 1)[-1]) or "audio"


def read_audio(audio: Any, filename: Optional[str] = None) -> Audio:
    """Buffer the audio once so every retry sends the same bytes.

    The upload is named ``filename`` when given; otherwise after the path, the URL's last path
    segment, or a file object's own ``name``; otherwise "audio". Only the last part of a path is
    ever sent. A URL is not fetched here: the returned ``Audio`` has ``url`` set and the client
    downloads it (once, before the API request).
    """
    if filename is not None and not isinstance(filename, str):
        raise TypeError("filename must be a str")
    url = _url_of(audio)
    if url is not None:
        chosen_url = filename if filename is not None else url_filename(url)
        return Audio(b"", (_base_name(chosen_url) if chosen_url else "") or "audio", url=url)
    if isinstance(audio, (bytes, bytearray, memoryview)):
        data, name = bytes(audio), None
    elif isinstance(audio, (str, os.PathLike)):
        path = os.fspath(audio)
        if isinstance(path, bytes):
            path = path.decode()
        with open(path, "rb") as f:
            data, name = f.read(), path
    else:
        read = getattr(audio, "read", None)
        if not callable(read):
            raise TypeError("audio must be a path (str or os.PathLike), an http(s) URL, bytes, or a binary file-like object")
        raw = read()
        if not isinstance(raw, (bytes, bytearray, memoryview)):
            raise TypeError("audio file objects must be opened in binary mode ('rb')")
        own = getattr(audio, "name", None)
        data, name = bytes(raw), own if isinstance(own, str) else None
    chosen = filename if filename is not None else name
    return Audio(data, (_base_name(chosen) if chosen else "") or "audio")


def safe_url(url: str) -> str:
    """Origin and path only, for error messages: a query string may hold a signed token, and
    user info a password."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    try:
        port = parts.port
    except ValueError:
        port = None
    return f"{parts.scheme}://{host}{f':{port}' if port else ''}{parts.path}"


def download_request(url: str, config: Config) -> httpx.Request:
    """A bare GET for audio at ``url``. Built directly (not with ``client.build_request``) so none
    of the client's default headers or cookies, and no Little Voice header, reach the URL's host."""
    try:
        return httpx.Request("GET", url, extensions={"timeout": httpx.Timeout(config.timeout).as_dict()})
    except (httpx.InvalidURL, httpx.UnsupportedProtocol) as exc:
        raise LittleVoiceError(f"Could not download audio from {safe_url(url)}: invalid URL") from exc


def check_download_response(url: str, response: httpx.Response) -> None:
    if not response.is_success:
        raise LittleVoiceError(f"Could not download audio from {safe_url(url)}: HTTP {response.status_code}")
    length = response.headers.get("content-length")
    if length is not None and length.strip().isdigit() and int(length) > MAX_DOWNLOAD_BYTES:
        raise too_large(url)


def too_large(url: str) -> LittleVoiceError:
    return LittleVoiceError(f"Could not download audio from {safe_url(url)}: larger than {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB")


def map_download_error(url: str, exc: httpx.TransportError) -> APIConnectionError:
    # The transport's own message is left out: it may repeat the full URL.
    if isinstance(exc, httpx.TimeoutException):
        return APITimeoutError(f"Timed out downloading audio from {safe_url(url)}")
    return APIConnectionError(f"Could not download audio from {safe_url(url)}: {type(exc).__name__}")


def format_number(value: Union[int, float]) -> str:
    """Plain decimal: 50 -> "50", 50.0 -> "50", 0.5 -> "0.5", 1e-7 -> "0.0000001"."""
    if isinstance(value, bool):
        raise TypeError("expected a number, got bool")
    if isinstance(value, int):
        return str(value)
    if not math.isfinite(value):
        raise ValueError("number must be finite")
    if float(value).is_integer():
        return str(int(value))
    text = format(Decimal(repr(float(value))), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def check_number(name: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")


@dataclass
class RequestSpec:
    method: str
    path: str
    params: Optional[Dict[str, str]] = None
    fields: Optional[Dict[str, Union[str, List[str]]]] = None
    """Form fields; a list value is sent as one repeated field per item."""
    audio: Optional[Audio] = None
    json: Optional[Dict[str, str]] = None
    """A JSON object body (sent as ``application/json``), for checkout."""
    retry_429: bool = True
    """False for warmup: its 429 asks to wait up to an hour, so it is raised at once."""
    retry: bool = True
    """False for checkout: no error is ever retried (connection errors, timeouts, 5xx and 429
    included), since a retry could start a second checkout."""


def build_request(client: Union[httpx.Client, httpx.AsyncClient], config: Config, spec: RequestSpec) -> httpx.Request:
    files: Optional[List[Tuple[str, Tuple[str, bytes, str]]]] = None
    if spec.audio is not None:
        files = [("audio", (spec.audio.filename, spec.audio.data, "application/octet-stream"))]
    headers = default_headers(config)
    content: Optional[bytes] = None
    if spec.json is not None:
        content = json.dumps(spec.json, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    return client.build_request(
        spec.method,
        config.base_url + spec.path,
        params=spec.params,
        data=spec.fields or None,
        files=files,
        content=content,
        headers=headers,
        timeout=config.timeout,
    )


def phonemes_spec(audio: Any, filename: Optional[str] = None) -> RequestSpec:
    return RequestSpec("POST", "/v1/phonemes", audio=read_audio(audio, filename))


def transcribe_spec(audio: Any, filename: Optional[str] = None) -> RequestSpec:
    return RequestSpec("POST", "/v1/transcribe", audio=read_audio(audio, filename))


def _same(new_name: str, new: Any, old_name: str, old: Any) -> Any:
    """The value of an option given under its new name, its old alias, or both (if they agree)."""
    if new is not None and old is not None and new != old:
        raise ValueError(f"{new_name}={new!r} and {old_name}={old!r} disagree; give only {new_name}")
    return new if new is not None else old


def score_spec(
    audio: Any,
    text: Optional[str],
    expected_ipa: Optional[str],
    tolerance: Optional[int],
    mode: Optional[str],
    gop_threshold: Optional[float],
    filename: Optional[str] = None,
    scores: Optional[bool] = None,
    pass_score: Optional[float] = None,
    allowed_errors: Optional[int] = None,
) -> RequestSpec:
    # New names (scores, pass_score, allowed_errors) and their old aliases (mode, gop_threshold,
    # tolerance) map to the same wire fields; conflicting values are an argument error.
    if scores is not None:
        if not isinstance(scores, bool):
            raise TypeError("scores must be a bool")
        scores_mode = "gop" if scores else "match"
        if mode is not None and mode != scores_mode:
            raise ValueError(f"scores={scores!r} and mode={mode!r} disagree; give only scores")
        mode = scores_mode
    if pass_score is not None:
        check_number("pass_score", pass_score)
        if mode is not None and mode != "gop":
            raise ValueError("pass_score needs scores; it cannot be used with scores=False (mode='match')")
        mode = "gop"
    gop_threshold = _same("pass_score", pass_score, "gop_threshold", gop_threshold)
    if allowed_errors is not None and (isinstance(allowed_errors, bool) or not isinstance(allowed_errors, int)):
        raise TypeError("allowed_errors must be an int")
    tolerance = _same("allowed_errors", allowed_errors, "tolerance", tolerance)
    if not text and not expected_ipa:
        raise ValueError("score needs text or expected_ipa")
    fields: Dict[str, Union[str, List[str]]] = {}
    if text is not None:
        fields["text"] = _check_str("text", text)
    if expected_ipa is not None:
        fields["expected_ipa"] = _check_str("expected_ipa", expected_ipa)
    if tolerance is not None:
        if isinstance(tolerance, bool) or not isinstance(tolerance, int):
            raise TypeError("tolerance (allowed_errors) must be an int")
        if tolerance < 0:
            raise ValueError("allowed_errors (tolerance) must be 0 or more")
        fields["tolerance"] = str(tolerance)
    if mode is not None:
        fields["mode"] = _check_str("mode", mode)
    if gop_threshold is not None:
        check_number("gop_threshold", gop_threshold)
        if not 0 < gop_threshold <= 100:
            raise ValueError("pass_score (gop_threshold) must be greater than 0 and at most 100")
        fields["gop_threshold"] = format_number(gop_threshold)
    return RequestSpec("POST", "/v1/score", fields=fields, audio=read_audio(audio, filename))


def read_spec(
    audio: Any, passage: str, misread_threshold: Optional[float], filename: Optional[str] = None
) -> RequestSpec:
    if not isinstance(passage, str):
        raise TypeError("passage must be a str")
    if not passage.strip():
        raise ValueError("passage must not be empty")
    fields: Dict[str, Union[str, List[str]]] = {"passage": passage}
    if misread_threshold is not None:
        check_number("misread_threshold", misread_threshold)
        if not 0 < misread_threshold <= 100:
            raise ValueError("misread_threshold must be greater than 0 and at most 100")
        fields["misread_threshold"] = format_number(misread_threshold)
    return RequestSpec("POST", "/v1/read", fields=fields, audio=read_audio(audio, filename))


def explain_spec(
    audio: Any,
    prompt: Optional[str],
    key_terms: Optional[Iterable[str]],
    pause_threshold_ms: Optional[int],
    count_like_as_filler: Optional[bool],
    filename: Optional[str] = None,
) -> RequestSpec:
    fields: Dict[str, Union[str, List[str]]] = {}
    if prompt is not None:
        fields["prompt"] = _check_str("prompt", prompt)
    if key_terms is not None:
        if isinstance(key_terms, (str, bytes)):
            raise TypeError("key_terms must be a list of str, not a single string")
        terms = [_check_str("key_terms item", t) for t in key_terms]
        if terms:
            # One field holding a JSON list: the server never splits it, so a term may contain a comma.
            fields["key_terms"] = json.dumps(terms, ensure_ascii=False)
    if pause_threshold_ms is not None:
        if isinstance(pause_threshold_ms, bool) or not isinstance(pause_threshold_ms, int):
            raise TypeError("pause_threshold_ms must be an int")
        if not 200 <= pause_threshold_ms <= 5000:
            raise ValueError("pause_threshold_ms must be from 200 to 5000")
        fields["pause_threshold_ms"] = str(pause_threshold_ms)
    if count_like_as_filler is not None:
        if not isinstance(count_like_as_filler, bool):
            raise TypeError("count_like_as_filler must be a bool")
        fields["count_like_as_filler"] = "true" if count_like_as_filler else "false"
    return RequestSpec("POST", "/v1/explain", fields=fields, audio=read_audio(audio, filename))


def g2p_spec(text: str) -> RequestSpec:
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not text.strip():
        raise ValueError("text must not be empty")
    return RequestSpec("GET", "/v1/g2p", params={"text": text})


def usage_spec() -> RequestSpec:
    return RequestSpec("GET", "/v1/usage")


def usage_report(body: Mapping[str, Any]) -> Usage:
    """The report ``GET /v1/usage`` answers with. Never defaulted: zeros would read as no minutes left."""
    if not isinstance(body.get("usage"), dict):
        raise LittleVoiceError("The response had no usage report.")
    return Usage.from_dict(body["usage"])


def health_spec() -> RequestSpec:
    return RequestSpec("GET", "/healthz")


def warmup_spec() -> RequestSpec:
    return RequestSpec("POST", "/v1/warmup", params={"source": "sdk"}, retry_429=False)


def pricing_spec() -> RequestSpec:
    return RequestSpec("GET", "/v1/pricing")


def offers_spec() -> RequestSpec:
    return RequestSpec("GET", "/v1/offers")


def purchases_spec() -> RequestSpec:
    return RequestSpec("GET", "/v1/purchases")


def checkout_spec(pack: Optional[str], offer: Optional[str]) -> RequestSpec:
    if (pack is None) == (offer is None):
        raise ValueError("checkout needs exactly one of pack or offer")
    name, value = ("pack", pack) if pack is not None else ("offer", offer)
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")
    return RequestSpec("POST", "/v1/checkout", json={name: value}, retry=False)


def _check_str(name: str, value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str")
    return value


# --- responses and errors ---------------------------------------------------------------------


def parse_json(response: httpx.Response) -> Any:
    try:
        return json.loads(response.content)
    except ValueError:
        return None


def parse_retry_after(response: httpx.Response) -> Optional[float]:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


_ERROR_CLASSES = {
    401: AuthenticationError,
    402: InsufficientMinutesError,
    403: PermissionDeniedError,
    429: RateLimitError,
}


SIGNUP_URL = "https://littlevoicelabs.com/signup"
NO_KEY_HINT = (
    "No API key was sent: pass api_key or set LITTLEVOICE_API_KEY. "
    f"Get a key at {SIGNUP_URL} (30 free minutes; sign up with a work email, "
    "then create a key on your dashboard)."
)


def make_api_error(response: httpx.Response, has_key: bool = True) -> APIError:
    """The APIError for a non-2xx response. A 401 sent without a key says where to get one."""
    error = _make_api_error(response)
    if error.status == 401 and not has_key:
        error.message = f"{error.message} {NO_KEY_HINT}"
        error.args = (error.message,)
    return error


def _make_api_error(response: httpx.Response) -> APIError:
    status = response.status_code
    data = parse_json(response)
    err = data.get("error") if isinstance(data, dict) else None
    retry_after = parse_retry_after(response)
    cls = _ERROR_CLASSES.get(status, APIError)
    if isinstance(err, dict):
        assert isinstance(data, dict)
        usage = data.get("usage")
        message = err.get("message")
        return cls(
            message if isinstance(message, str) else f"HTTP {status}",
            status=status,
            code=str(err.get("code") or ErrorCodes.HTTP_ERROR),
            docs_url=_opt_str(err.get("docs_url")),
            buy_url=_opt_str(err.get("buy_url")),
            retry_after=retry_after,
            usage=Usage.from_dict(usage) if isinstance(usage, dict) else None,
            body=data,
        )
    text = response.text
    message = f"HTTP {status}"
    if text.strip():
        message += f": {text.strip()[:200]}"
    return cls(message, status=status, code=ErrorCodes.HTTP_ERROR, retry_after=retry_after, body=text)


def _opt_str(value: Any) -> Optional[str]:
    return value if isinstance(value, str) else None


def json_body(response: httpx.Response) -> Mapping[str, Any]:
    data = parse_json(response)
    if not isinstance(data, dict):
        raise APIError(
            f"Expected a JSON object from the API (HTTP {response.status_code}).",
            status=response.status_code,
            code=ErrorCodes.INVALID_RESPONSE,
            body=response.text,
        )
    return data


def is_health_body(response: httpx.Response) -> bool:
    """/healthz answers 503 with a normal health body while the model loads or failed to load."""
    if response.status_code != 503:
        return False
    data = parse_json(response)
    return isinstance(data, dict) and isinstance(data.get("status"), str) and "error" not in data


# --- retries ----------------------------------------------------------------------------------


def should_retry(error: LittleVoiceError, retry_429: bool = True, retry: bool = True) -> bool:
    if not retry:
        return False
    if isinstance(error, APIConnectionError):
        return True
    if isinstance(error, APIError):
        if error.status in RETRY_STATUSES:
            return True
        if retry_429 and error.status == 429 and error.code in RETRY_429_CODES:
            return True
    return False


def retry_delay(attempt: int, error: LittleVoiceError) -> float:
    if isinstance(error, APIError) and error.retry_after is not None:
        return min(error.retry_after, MAX_RETRY_AFTER)
    return min(0.5 * (2**attempt), 8.0) * random.uniform(0.75, 1.25)


def map_transport_error(exc: httpx.TransportError) -> APIConnectionError:
    if isinstance(exc, httpx.TimeoutException):
        return APITimeoutError(f"Request timed out: {exc}" if str(exc) else "Request timed out.")
    return APIConnectionError(f"Connection error: {exc}" if str(exc) else "Connection error.")
