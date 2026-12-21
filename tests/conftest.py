from __future__ import annotations

import email.parser
import email.policy
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import httpx
import pytest

from littlevoice import AsyncLittleVoice, LittleVoice

MODEL = {"id": "facebook/wav2vec2-xlsr-53-espeak-cv-ft", "revision": "abc123"}
META = {"model": MODEL, "littlevoice_version": "0.9.0"}

USAGE: Dict[str, Any] = {
    "tier": "payg",
    "price_plan": "payg-2026",
    "rate_usd_per_minute": 0.045,
    "this_call_seconds": 2,
    "this_call_cost_usd": 0.0015,
    "requests_per_minute_limit": 60,
    "requests_remaining_this_minute": 59,
    "minutes_used": 12.5,
    "minutes_used_period": "month",
    "minutes_remaining": 87.5,
    "next_expiry": "2027-12-01",
}

SCORE_BODY: Dict[str, Any] = {
    **META,
    "mode": "gop",
    "gop_threshold": 50.0,
    "mean_score": 81,
    "expected_ipa": "ʃ ɪ p",
    "heard_ipa": "s ɪ p",
    "heard_ipa_raw": "sɪp",
    "phone_error_rate": 0.3333,
    "counts": {"expected_phones": 3, "substitutions": 1, "deletions": 0, "insertions": 0},
    "tolerance": 0,
    "words": [
        {
            "word": "ship",
            "expected": "ʃ ɪ p",
            "heard": "s ɪ p",
            "correct": True,
            "start": 0.12,
            "end": 0.5,
            "errors": [{"type": "substitution", "expected": "ʃ", "heard": "s", "position": 0}],
            "match_correct": False,
            "score": 81,
            "sounded_like": {"ʃ": "s"},
            "phone_scores": [{"phone": "ʃ", "score": 42}, {"phone": "ɪ", "score": 95}, {"phone": "p", "score": 97}],
        }
    ],
    "alignment": [
        {"type": "substitution", "expected": "ʃ", "heard": "s", "word": 0, "position": 0, "start": 0.12, "end": 0.2},
        {"type": "match", "expected": "ɪ", "heard": "ɪ", "word": 0, "position": 1, "start": None, "end": None},
    ],
    "duration_s": 0.8,
    "inference_s": 0.1,
    "processing_s": 0.15,
    "notes": ["Scores support a teacher's judgment; they are not a diagnosis or placement decision."],
    "usage": USAGE,
}

Item = Union[httpx.Response, Exception]


class Recorder:
    """A MockTransport handler that replays queued responses (or raises queued exceptions) and
    records each request."""

    def __init__(self, *responses: Item) -> None:
        self.responses: List[Item] = list(responses)
        self.requests: List[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        if not self.responses:
            raise AssertionError("unexpected extra request")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def handle_async(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        return self(request)

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]


def respond(
    status: int = 200, body: Any = None, headers: Optional[Dict[str, str]] = None, text: Optional[str] = None
) -> httpx.Response:
    if text is not None:
        return httpx.Response(status, text=text, headers=headers)
    return httpx.Response(status, json=body if body is not None else {}, headers=headers)


def error_body(code: str, message: str = "nope", **extra: Any) -> Dict[str, Any]:
    return {"error": {"code": code, "message": message, **extra}, **META}


def multipart(request: httpx.Request) -> Dict[str, Tuple[Optional[str], bytes, Optional[str]]]:
    """name -> (filename, content, content type) for a multipart/form-data request."""
    raw = b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n" + request.content
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
    out: Dict[str, Tuple[Optional[str], bytes, Optional[str]]] = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True)
        assert isinstance(name, str) and isinstance(payload, bytes)
        ctype = part.get("content-type")
        out[name] = (part.get_filename(), payload, str(ctype) if ctype else None)
    return out


class Sleeps:
    def __init__(self) -> None:
        self.calls: List[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class AsyncSleeps:
    def __init__(self) -> None:
        self.calls: List[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LITTLEVOICE_API_KEY", raising=False)
    monkeypatch.delenv("LITTLEVOICE_BASE_URL", raising=False)


MakeClient = Callable[..., Tuple[LittleVoice, Recorder, Sleeps]]
MakeAsyncClient = Callable[..., Tuple[AsyncLittleVoice, Recorder, AsyncSleeps]]


@pytest.fixture
def make_client() -> MakeClient:
    def make(*responses: Item, **kwargs: Any) -> Tuple[LittleVoice, Recorder, Sleeps]:
        rec, sleeps = Recorder(*responses), Sleeps()
        kwargs.setdefault("api_key", "lv_test_key")
        kwargs.setdefault("base_url", "https://api.test/")
        client = LittleVoice(transport=httpx.MockTransport(rec), _sleep=sleeps, **kwargs)
        return client, rec, sleeps

    return make


@pytest.fixture
def make_async_client() -> MakeAsyncClient:
    def make(*responses: Item, **kwargs: Any) -> Tuple[AsyncLittleVoice, Recorder, AsyncSleeps]:
        rec, sleeps = Recorder(*responses), AsyncSleeps()
        kwargs.setdefault("api_key", "lv_test_key")
        kwargs.setdefault("base_url", "https://api.test/")
        client = AsyncLittleVoice(transport=httpx.MockTransport(rec.handle_async), _sleep=sleeps, **kwargs)
        return client, rec, sleeps

    return make


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
