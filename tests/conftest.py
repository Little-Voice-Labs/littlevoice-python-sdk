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
    "minutes_used_period": "calendar_month",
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

EXPLAIN_BODY: Dict[str, Any] = {
    "models": {
        "word": {"id": "openai/whisper-large-v3-turbo", "revision": "w1", "device": "gpu"},
        "phonetic": {**MODEL, "quantized": "int8"},
    },
    "littlevoice_version": "0.9.0",
    "transcript": "um I put the the tens together five no six tens and then",
    "words": [
        {"word": "um", "start": 0.2, "end": 0.4, "confidence": 0.91, "filler": True},
        {"word": "I", "start": 0.6, "end": 0.7, "confidence": 0.98},
        {"word": "put", "start": 0.7, "end": 0.9, "confidence": 0.97},
        {"word": "the", "start": 0.9, "end": 1.0, "confidence": 0.95},
        {"word": "the", "start": 1.0, "end": 1.1, "confidence": 0.93},
        {"word": "tens", "start": 1.1, "end": 1.5, "confidence": 0.88, "filler_before": True},
        {"word": "together", "start": 1.5, "end": 2.0, "confidence": 0.9},
        {"word": "five", "start": 3.1, "end": 3.4, "confidence": 0.42},
        {"word": "no", "start": 3.4, "end": 3.6, "confidence": 0.8},
        {"word": "six", "start": 3.6, "end": 3.9, "confidence": 0.85},
        {"word": "tens", "start": 3.9, "end": 4.3, "confidence": 0.9},
        {"word": "and", "start": 4.3, "end": 4.4, "confidence": None, "timing_estimated": True},
        {"word": "then", "start": None, "end": None, "confidence": None},
    ],
    "timing": {
        "duration_s": 5.0,
        "speech_s": 3.1,
        "words_per_minute": 232.3,
        "pause_threshold_ms": 700,
        "pauses": [
            {"start": 0.0, "end": 0.2, "duration_s": 0.2, "after_word": None, "before_word": 0},
            {"start": 2.0, "end": 3.1, "duration_s": 1.1, "after_word": 6, "before_word": 7},
        ],
        "longest_pause_s": 1.1,
    },
    "fillers": {"count": 2, "words": ["um"], "inferred": [{"before_word": 5, "at": 1.1}, {"before_word": 12, "at": None}], "approximate": True},
    "self_corrections": [
        {"start": 0.9, "end": 1.1, "type": "repeat", "said": "the the", "words": [3, 4]},
        {"start": None, "end": None, "type": "restart", "said": "five no six", "words": [7, 9]},
    ],
    "key_terms": [
        {"term": "tens", "said": True, "count": 2, "times": [1.1, None]},
        {"term": "regroup", "said": False, "count": 0, "times": []},
    ],
    "low_confidence_words": [{"index": 7, "word": "five", "start": 3.1, "confidence": 0.42}],
    "flags": ["confidence_unavailable"],
    "notes": ["Features, not scores: these describe how the child explained, not whether they are right."],
    "chunks": [{"index": 0, "start": 0.0, "end": 5.0, "forced_cut": False, "text": "um I put the the tens together five no six tens and then"}],
    "audio_quality": {"snr_db": 24.5, "speech_seconds": 3.4, "noisy": False},
    "duration_s": 5.0,
    "phonetic_s": 0.3,
    "phonetic_on": "gpu",
    "word_service_s": 1.2,
    "gpu_seconds": 1.4,
    "processing_s": 1.7,
    "prompt": "How did you solve 23 + 18?",
    "usage": USAGE,
    "a_future_field": [1, 2],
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


def multipart_all(request: httpx.Request) -> List[Tuple[str, bytes]]:
    """Every (name, content) part in order, repeated names included."""
    raw = b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n" + request.content
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
    out: List[Tuple[str, bytes]] = []
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True)
        assert isinstance(name, str) and isinstance(payload, bytes)
        out.append((name, payload))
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
