from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, Type
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

import littlevoice
from littlevoice import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    InsufficientMinutesError,
    LittleVoice,
    PermissionDeniedError,
    RateLimitError,
    WarmupStatuses,
)

from .conftest import EXPLAIN_BODY, META, SCORE_BODY, USAGE, MakeClient, error_body, multipart, multipart_all, respond

AUDIO = b"RIFF....WAVEfake-audio"


# --- configuration and headers ----------------------------------------------------------------


def test_auth_header_user_agent_and_accept(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={**META, "text": "ship", "expected_ipa": "ʃ ɪ p", "words": []}))
    lv.g2p("ship")
    req = rec.last
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert req.headers["user-agent"] == "littlevoice-python/0.1.0"
    assert req.headers["accept"] == "application/json"
    assert littlevoice.__version__ == "0.1.0"


def test_no_key_sends_no_authorization(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={"status": "ok", **META, "word_service": "up"}), api_key=None)
    lv.health()
    assert "authorization" not in rec.last.headers


def test_env_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LITTLEVOICE_API_KEY", "lv_env")
    monkeypatch.setenv("LITTLEVOICE_BASE_URL", "http://127.0.0.1:8080///")
    seen: Dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"status": "ok", **META, "word_service": "up"})

    with LittleVoice(transport=httpx.MockTransport(handler)) as lv:
        assert lv.base_url == "http://127.0.0.1:8080"
        assert lv.timeout == 300
        assert lv.max_retries == 2
        lv.health()
    assert seen == {"url": "http://127.0.0.1:8080/healthz", "auth": "Bearer lv_env"}


def test_api_key_accessor(monkeypatch: pytest.MonkeyPatch) -> None:
    with LittleVoice() as lv:
        assert lv.api_key is None
    monkeypatch.setenv("LITTLEVOICE_API_KEY", "lv_env")
    with LittleVoice() as lv:
        assert lv.api_key == "lv_env"
    with LittleVoice(api_key="lv_test_explicit") as lv:
        assert lv.api_key == "lv_test_explicit"


def test_api_key_is_trimmed_and_blank_means_none(monkeypatch: pytest.MonkeyPatch) -> None:
    with LittleVoice(api_key="  lv_test_abc \n") as lv:
        assert lv.api_key == "lv_test_abc"
    monkeypatch.setenv("LITTLEVOICE_API_KEY", " lv_env\n")
    with LittleVoice() as lv:
        assert lv.api_key == "lv_env"
    # an explicit blank key means no key, even with LITTLEVOICE_API_KEY set
    with LittleVoice(api_key="   ") as lv:
        assert lv.api_key is None
    monkeypatch.setenv("LITTLEVOICE_API_KEY", "  ")
    with LittleVoice() as lv:
        assert lv.api_key is None


def test_trimmed_key_is_what_is_sent(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={"status": "ok", **META}), api_key=" lv_test_abc\n")
    lv.health()
    assert rec.last.headers["authorization"] == "Bearer lv_test_abc"


def test_default_base_url() -> None:
    with LittleVoice() as lv:
        assert lv.base_url == "https://api.littlevoicelabs.com"


def test_timeout_is_passed_per_request(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={"status": "ok", **META}), timeout=12.5)
    lv.health()
    assert rec.last.extensions["timeout"]["read"] == 12.5


def test_external_http_client_is_not_closed() -> None:
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    with LittleVoice(http_client=http) as lv:
        lv.health()
    assert not http.is_closed
    http.close()


# --- multipart fields -------------------------------------------------------------------------


def test_score_sends_only_given_fields(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(audio=AUDIO, text="ship")
    req = rec.last
    assert req.method == "POST"
    assert str(req.url) == "https://api.test/v1/score"
    parts = multipart(req)
    assert set(parts) == {"audio", "text"}
    assert parts["audio"] == ("audio", AUDIO, "application/octet-stream")
    assert parts["text"][1] == b"ship"


def test_score_sends_all_fields_as_plain_numbers(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(audio=AUDIO, text="ship", expected_ipa="ʃ ɪ p", tolerance=1, mode="gop", gop_threshold=50.0)
    parts = multipart(rec.last)
    assert {k: v[1].decode() for k, v in parts.items() if k != "audio"} == {
        "text": "ship",
        "expected_ipa": "ʃ ɪ p",
        "tolerance": "1",
        "mode": "gop",
        "gop_threshold": "50",
    }


def test_number_formatting_has_no_exponent(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY), respond(body=SCORE_BODY))
    lv.score(audio=AUDIO, text="a", gop_threshold=0.5)
    assert multipart(rec.last)["gop_threshold"][1] == b"0.5"
    lv.score(audio=AUDIO, text="a", gop_threshold=1e-7)
    assert multipart(rec.last)["gop_threshold"][1] == b"0.0000001"


def test_audio_from_path_uses_filename(make_client: MakeClient, tmp_path: Path) -> None:
    clip = tmp_path / "ship_red.wav"
    clip.write_bytes(AUDIO)
    lv, rec, _ = make_client(respond(body=SCORE_BODY), respond(body=SCORE_BODY))
    lv.score(audio=clip, text="ship")
    assert multipart(rec.last)["audio"][:2] == ("ship_red.wav", AUDIO)
    lv.score(audio=str(clip), text="ship")
    assert multipart(rec.last)["audio"][:2] == ("ship_red.wav", AUDIO)


def test_audio_from_file_object(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(audio=io.BytesIO(AUDIO), text="ship")
    assert multipart(rec.last)["audio"][:2] == ("audio", AUDIO)


def test_audio_file_object_uses_its_own_name(make_client: MakeClient, tmp_path: Path) -> None:
    clip = tmp_path / "reading.webm"
    clip.write_bytes(AUDIO)
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    with open(clip, "rb") as f:
        lv.score(audio=f, text="ship")
    assert multipart(rec.last)["audio"][:2] == ("reading.webm", AUDIO)


def test_filename_names_the_upload_on_every_method(make_client: MakeClient, tmp_path: Path) -> None:
    clip = tmp_path / "ship_red.wav"
    clip.write_bytes(AUDIO)
    lv, rec, _ = make_client(*[respond(body=SCORE_BODY) for _ in range(5)])
    lv.score(AUDIO, text="ship", filename="short.wav")
    assert multipart(rec.last)["audio"][:2] == ("short.wav", AUDIO)
    lv.phonemes(io.BytesIO(AUDIO), filename="a.flac")
    assert multipart(rec.last)["audio"][0] == "a.flac"
    lv.read(AUDIO, passage="The dog.", filename="r.webm")
    assert multipart(rec.last)["audio"][0] == "r.webm"
    lv.transcribe(AUDIO, filename="t.ogg")
    assert multipart(rec.last)["audio"][0] == "t.ogg"
    # filename wins over a path's own name, and only its last part is sent
    lv.score(clip, text="ship", filename="/private/dir/x.wav")
    assert multipart(rec.last)["audio"][:2] == ("x.wav", AUDIO)


def test_filename_must_be_a_str(make_client: MakeClient) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(TypeError, match="filename"):
        lv.phonemes(AUDIO, filename=b"x.wav")  # type: ignore[arg-type]
    assert not rec.requests


def test_text_mode_file_is_rejected(make_client: MakeClient) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(TypeError):
        lv.phonemes(io.StringIO("not bytes"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        lv.phonemes(123)  # type: ignore[arg-type]
    assert rec.requests == []


def test_read_fields(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={}), respond(body={}))
    lv.read(audio=AUDIO, passage="Sam has a dog.")
    parts = multipart(rec.last)
    assert str(rec.last.url) == "https://api.test/v1/read"
    assert set(parts) == {"audio", "passage"}
    lv.read(audio=AUDIO, passage="Sam has a dog.", misread_threshold=35)
    assert multipart(rec.last)["misread_threshold"][1] == b"35"


def test_explain_sends_all_fields_with_key_terms_as_json(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY))
    lv.explain(
        AUDIO,
        prompt="How did you solve 23 + 18?",
        key_terms=["tens", "regroup", "because"],
        pause_threshold_ms=900,
        count_like_as_filler=True,
        filename="e.webm",
    )
    req = rec.last
    assert req.method == "POST" and str(req.url) == "https://api.test/v1/explain"
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert sorted(multipart_all(req)) == sorted(
        [
            ("audio", AUDIO),
            ("prompt", b"How did you solve 23 + 18?"),
            ("key_terms", b'["tens", "regroup", "because"]'),
            ("pause_threshold_ms", b"900"),
            ("count_like_as_filler", b"true"),
        ]
    )
    # one field holding a JSON list, in the caller's order
    assert [v for k, v in multipart_all(req) if k == "key_terms"] == [b'["tens", "regroup", "because"]']
    assert multipart(req)["audio"][0] == "e.webm"


def test_explain_sends_only_audio_when_nothing_is_set(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY), respond(body=EXPLAIN_BODY))
    lv.explain(AUDIO)
    assert [k for k, _ in multipart_all(rec.last)] == ["audio"]
    # an empty key_terms list sends nothing either
    lv.explain(AUDIO, key_terms=[])
    assert [k for k, _ in multipart_all(rec.last)] == ["audio"]


def test_explain_count_like_as_filler_false_is_sent(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY))
    lv.explain(AUDIO, count_like_as_filler=False, key_terms=("tens",))
    parts = multipart_all(rec.last)
    assert ("count_like_as_filler", b"false") in parts and ("key_terms", b'["tens"]') in parts


def test_explain_website_example(make_client: MakeClient, tmp_path: Path) -> None:
    """The Python example on littlevoicelabs.com/oral-reasoning, as written."""
    clip = tmp_path / "explanation.webm"
    clip.write_bytes(AUDIO)
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY))
    with open(clip, "rb") as audio:
        explanation = lv.explain(audio=audio, prompt="How did you solve 23 + 18?", key_terms=["tens", "regroup", "because"])
    assert multipart(rec.last)["audio"][:2] == ("explanation.webm", AUDIO)
    assert [k.term for k in explanation.key_terms] == ["tens", "regroup"]
    assert explanation.prompt == "How did you solve 23 + 18?"


@pytest.mark.parametrize(
    "kwargs, exc",
    [
        ({"key_terms": "tens"}, TypeError),
        ({"key_terms": ["tens", 3]}, TypeError),
        ({"prompt": 5}, TypeError),
        ({"pause_threshold_ms": 199}, ValueError),
        ({"pause_threshold_ms": 5001}, ValueError),
        ({"pause_threshold_ms": 700.0}, TypeError),
        ({"pause_threshold_ms": True}, TypeError),
        ({"count_like_as_filler": "true"}, TypeError),
    ],
)
def test_explain_validation(make_client: MakeClient, kwargs: Dict[str, Any], exc: Type[Exception]) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(exc):
        lv.explain(AUDIO, **kwargs)
    assert rec.requests == []


def test_explain_accepts_threshold_bounds(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY), respond(body=EXPLAIN_BODY))
    lv.explain(AUDIO, pause_threshold_ms=200)
    assert multipart(rec.last)["pause_threshold_ms"][1] == b"200"
    lv.explain(AUDIO, pause_threshold_ms=5000)
    assert multipart(rec.last)["pause_threshold_ms"][1] == b"5000"


def test_explain_errors(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(
        respond(422, error_body("bad_request", "key_terms has more than 50 terms.")),
        respond(429, error_body("daily_passage_limit")),
        respond(503, error_body("word_service_unavailable")),
        respond(503, error_body("word_service_unavailable")),
        respond(503, error_body("word_service_unavailable")),
        max_retries=2,
    )
    with pytest.raises(APIError) as info:
        lv.explain(AUDIO, key_terms=["tens"])
    assert info.value.status == 422 and info.value.code == "bad_request"
    assert info.value.message == "key_terms has more than 50 terms."
    with pytest.raises(RateLimitError) as limit:
        lv.explain(AUDIO)
    assert limit.value.code == "daily_passage_limit"
    assert len(rec.requests) == 2 and sleeps.calls == []  # neither is retried
    with pytest.raises(APIError) as down:
        lv.explain(AUDIO)
    assert down.value.code == "word_service_unavailable"
    assert len(rec.requests) == 5 and len(sleeps.calls) == 2  # 503 is retried


def test_phonemes_and_transcribe_send_only_audio(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={}), respond(body={}))
    lv.phonemes(AUDIO)
    assert str(rec.last.url) == "https://api.test/v1/phonemes"
    assert set(multipart(rec.last)) == {"audio"}
    lv.transcribe(audio=AUDIO)
    assert str(rec.last.url) == "https://api.test/v1/transcribe"
    assert set(multipart(rec.last)) == {"audio"}


def test_g2p_url_encodes_text(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={}))
    lv.g2p("ship & red?")
    req = rec.last
    assert req.method == "GET"
    assert urlsplit(str(req.url)).path == "/v1/g2p"
    assert parse_qs(urlsplit(str(req.url)).query) == {"text": ["ship & red?"]}


def test_usage_returns_the_report_itself(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body={**META, "usage": USAGE}), respond(body=META))
    u = lv.usage()
    assert (u.tier, u.minutes_used, u.minutes_remaining) == ("payg", 12.5, 87.5)
    assert (rec.last.method, rec.last.url.path) == ("GET", "/v1/usage")
    with pytest.raises(littlevoice.LittleVoiceError, match="no usage report"):
        lv.usage()


# --- argument validation ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs, exc",
    [
        ({}, ValueError),
        ({"text": ""}, ValueError),
        ({"text": "ship", "tolerance": -1}, ValueError),
        ({"text": "ship", "tolerance": 1.5}, TypeError),
        ({"text": "ship", "gop_threshold": 0}, ValueError),
        ({"text": "ship", "gop_threshold": 100.5}, ValueError),
        ({"text": "ship", "gop_threshold": "50"}, TypeError),
    ],
)
def test_score_validation(make_client: MakeClient, kwargs: Dict[str, Any], exc: Type[Exception]) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(exc):
        lv.score(audio=AUDIO, **kwargs)
    assert rec.requests == []


def test_score_accepts_expected_ipa_alone(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(audio=AUDIO, expected_ipa="ʃ ɪ p")
    assert set(multipart(rec.last)) == {"audio", "expected_ipa"}


def test_read_and_g2p_validation(make_client: MakeClient) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(ValueError):
        lv.read(audio=AUDIO, passage="  ")
    with pytest.raises(ValueError):
        lv.read(audio=AUDIO, passage="Sam", misread_threshold=0)
    with pytest.raises(ValueError):
        lv.g2p("")
    assert rec.requests == []


# --- errors -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "status, code, cls",
    [
        (400, "bad_audio", APIError),
        (401, "invalid_api_key", AuthenticationError),
        (402, "insufficient_minutes", InsufficientMinutesError),
        (403, "endpoint_not_in_plan", PermissionDeniedError),
        (413, "audio_too_long", APIError),
        (422, "bad_request", APIError),
        (429, "daily_passage_limit", RateLimitError),
        (500, "internal_error", APIError),
    ],
)
def test_error_mapping(make_client: MakeClient, status: int, code: str, cls: Type[APIError]) -> None:
    lv, rec, sleeps = make_client(respond(status, error_body(code, "Something went wrong.")))
    with pytest.raises(cls) as info:
        lv.phonemes(AUDIO)
    err = info.value
    assert type(err) is cls
    assert err.status == status
    assert err.code == code
    assert err.message == "Something went wrong."
    assert isinstance(err.body, dict)
    assert len(rec.requests) == 1  # none of these are retried
    assert sleeps.calls == []


def test_402_carries_buy_url_docs_url_and_usage(make_client: MakeClient) -> None:
    body = error_body(
        "insufficient_minutes",
        "This clip needs 3 s.",
        docs_url="https://littlevoicelabs.com/developers#errors",
        buy_url="https://littlevoicelabs.com/buy",
    )
    body["usage"] = {**USAGE, "minutes_remaining": 0.0}
    lv, rec, _ = make_client(respond(402, body))
    with pytest.raises(InsufficientMinutesError) as info:
        lv.score(audio=AUDIO, text="ship")
    err = info.value
    assert err.buy_url == "https://littlevoicelabs.com/buy"
    assert err.docs_url == "https://littlevoicelabs.com/developers#errors"
    assert err.usage is not None and err.usage.minutes_remaining == 0.0
    assert len(rec.requests) == 1


def test_retry_after_on_error(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(429, error_body("daily_passage_limit"), headers={"Retry-After": "3600"}))
    with pytest.raises(RateLimitError) as info:
        lv.read(audio=AUDIO, passage="Sam")
    assert info.value.retry_after == 3600
    assert info.value.code == "daily_passage_limit"


def test_non_json_error_body(make_client: MakeClient) -> None:
    html = "<html><body>" + "Bad Gateway " * 50 + "</body></html>"
    lv, rec, _ = make_client(respond(502, text=html), max_retries=0)
    with pytest.raises(APIError) as info:
        lv.phonemes(AUDIO)
    err = info.value
    assert err.status == 502
    assert err.code == "http_error"
    assert err.message.startswith("HTTP 502")
    assert html[:200] in err.message
    assert len(err.message) <= len("HTTP 502: ") + 200
    assert err.body == html
    assert len(rec.requests) == 1


def test_json_error_without_error_object(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(404, {"detail": "Not Found"}))
    with pytest.raises(APIError) as info:
        lv.g2p("x")
    assert info.value.code == "http_error"
    assert info.value.message.startswith("HTTP 404")


def test_connection_error_is_retried_then_raised(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(
        httpx.ConnectError("refused"), httpx.ConnectError("refused"), httpx.ConnectError("refused")
    )
    with pytest.raises(APIConnectionError) as info:
        lv.phonemes(AUDIO)
    assert not isinstance(info.value, APITimeoutError)
    assert len(rec.requests) == 3
    assert len(sleeps.calls) == 2


def test_timeout_maps_to_api_timeout_error(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(httpx.ReadTimeout("slow"), max_retries=0)
    with pytest.raises(APITimeoutError):
        lv.phonemes(AUDIO)
    assert len(rec.requests) == 1


# --- retries ----------------------------------------------------------------------------------


def test_retry_on_429_rate_limited_honours_retry_after(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(
        respond(429, error_body("rate_limited"), headers={"Retry-After": "7"}),
        respond(body=SCORE_BODY),
    )
    result = lv.score(audio=AUDIO, text="ship")
    assert result.words[0].word == "ship"
    assert sleeps.calls == [7]
    assert len(rec.requests) == 2
    # the same audio bytes went up both times
    assert multipart(rec.requests[0])["audio"] == multipart(rec.requests[1])["audio"]


def test_retry_on_429_too_many_concurrent(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(
        respond(429, error_body("too_many_concurrent"), headers={"Retry-After": "1"}),
        respond(body={}),
    )
    lv.transcribe(AUDIO)
    assert sleeps.calls == [1]


def test_retry_after_is_capped_at_60(make_client: MakeClient) -> None:
    lv, _, sleeps = make_client(
        respond(429, error_body("rate_limited"), headers={"Retry-After": "600"}), respond(body={})
    )
    lv.phonemes(AUDIO)
    assert sleeps.calls == [60]


def test_retry_on_503_with_backoff(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(
        respond(503, error_body("model_not_loaded")),
        respond(503, error_body("model_not_loaded")),
        respond(body=SCORE_BODY),
    )
    lv.score(audio=AUDIO, text="ship")
    assert len(rec.requests) == 3
    assert 0.375 <= sleeps.calls[0] <= 0.625  # 0.5 * [0.75, 1.25]
    assert 0.75 <= sleeps.calls[1] <= 1.25  # 1.0 * [0.75, 1.25]


@pytest.mark.parametrize("status", [408, 502, 504])
def test_retry_on_other_transient_statuses(make_client: MakeClient, status: int) -> None:
    lv, rec, _ = make_client(respond(status, text="busy"), respond(body={}))
    lv.phonemes(AUDIO)
    assert len(rec.requests) == 2


def test_retries_exhausted_raises_last_error(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(*[respond(503, error_body("model_not_loaded")) for _ in range(3)])
    with pytest.raises(APIError) as info:
        lv.phonemes(AUDIO)
    assert info.value.status == 503
    assert len(rec.requests) == 3
    assert len(sleeps.calls) == 2


def test_max_retries_zero(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(respond(503, error_body("model_not_loaded")), max_retries=0)
    with pytest.raises(APIError):
        lv.phonemes(AUDIO)
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_no_retry_on_402(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(respond(402, error_body("insufficient_minutes", buy_url="https://x/buy")))
    with pytest.raises(InsufficientMinutesError):
        lv.read(audio=AUDIO, passage="Sam")
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_no_retry_on_429_daily_passage_limit(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(respond(429, error_body("daily_passage_limit"), headers={"Retry-After": "5"}))
    with pytest.raises(RateLimitError):
        lv.read(audio=AUDIO, passage="Sam")
    assert len(rec.requests) == 1 and sleeps.calls == []


# --- health -----------------------------------------------------------------------------------


def test_health_ok(make_client: MakeClient) -> None:
    body = {
        "status": "ok",
        "threads": 4,
        **META,
        "word_service": "configured",
    }
    lv, rec, _ = make_client(respond(body=body))
    h = lv.health()
    assert str(rec.last.url) == "https://api.test/healthz"
    assert h.status == "ok" and h.threads == 4 and h.word_service == "configured"
    assert h.littlevoice_version == META["littlevoice_version"]


def test_health_returns_on_503_without_retrying(make_client: MakeClient) -> None:
    body = {"status": "loading", "detail": None, "word_service": "down", **META}
    lv, rec, sleeps = make_client(respond(503, body))
    h = lv.health()
    assert h.status == "loading"
    assert h.detail is None and h.threads is None
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_health_503_error_status(make_client: MakeClient) -> None:
    body = {"status": "error", "detail": "model files missing", "word_service": "down", **META}
    lv, _, _ = make_client(respond(503, body))
    h = lv.health()
    assert h.status == "error" and h.detail == "model files missing"


def test_health_non_json_503_raises_after_retries(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(*[respond(503, text="Service Unavailable") for _ in range(3)])
    with pytest.raises(APIError):
        lv.health()
    assert len(rec.requests) == 3


# --- warmup -----------------------------------------------------------------------------------


def test_warmup_posts_with_source_sdk(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(202, {"status": "warming"}))
    w = lv.warmup()
    req = rec.last
    assert req.method == "POST"
    assert req.url.path == "/v1/warmup"
    assert dict(req.url.params) == {"source": "sdk"}
    assert req.content == b""
    assert w.status == WarmupStatuses.WARMING and w.raw == {"status": "warming"}


def test_warmup_without_key_sends_no_auth(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(202, {"status": "warm"}), api_key=None)
    assert lv.warmup().status == "warm"
    assert "authorization" not in rec.last.headers


def test_warmup_429_raises_at_once_without_retrying(make_client: MakeClient) -> None:
    body = {"error": {"code": "rate_limited", "message": "Too many warm-ups from this address. Try again later."}}
    lv, rec, sleeps = make_client(*[respond(429, body, headers={"Retry-After": "3600"}) for _ in range(3)])
    with pytest.raises(RateLimitError) as info:
        lv.warmup()
    assert info.value.code == "rate_limited" and info.value.retry_after == 3600
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_warmup_still_retries_503(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(503, {"error": {"code": "unavailable", "message": "busy"}}), respond(202, {"status": "warm"}))
    assert lv.warmup().status == WarmupStatuses.WARM
    assert len(rec.requests) == 2


def test_warmup_404_when_disabled(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(404, {"detail": "Not Found"}))
    with pytest.raises(APIError) as info:
        lv.warmup()
    assert info.value.status == 404


# --- result parsing ---------------------------------------------------------------------------


def test_score_result_parsed(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(body=SCORE_BODY))
    r = lv.score(audio=AUDIO, text="ship", mode="gop")
    assert r.mode == "gop" and r.gop_threshold == 50.0 and r.mean_score == 81
    assert r.counts.substitutions == 1
    w = r.words[0]
    assert w.correct is True and w.match_correct is False and w.score == 81
    assert w.sounded_like == {"ʃ": "s"}
    assert w.phone_scores is not None and w.phone_scores[0].phone == "ʃ" and w.phone_scores[0].score == 42
    assert w.errors[0].type == "substitution" and w.errors[0].heard == "s"
    assert r.alignment[1].start is None
    assert r.usage is not None and r.usage.minutes_remaining == 87.5
    assert r.raw == SCORE_BODY


def test_explain_result_parsed(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(body=EXPLAIN_BODY))
    r = lv.explain(AUDIO, prompt="How did you solve 23 + 18?")
    assert r.transcript.startswith("um I put")
    assert r.words[0].filler is True and r.timing.pauses[1].after_word == 6
    assert r.usage is not None and r.usage.minutes_remaining == 87.5
    assert r.raw == EXPLAIN_BODY


def test_unknown_response_is_not_a_json_object(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(text="not json"))
    with pytest.raises(APIError) as info:
        lv.phonemes(AUDIO)
    assert info.value.code == "invalid_response"


def test_explain_keeps_a_comma_inside_a_key_term(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=EXPLAIN_BODY))
    lv.explain(AUDIO, key_terms=["tens, ones"])
    assert [v for k, v in multipart_all(rec.last) if k == "key_terms"] == [b'["tens, ones"]']
