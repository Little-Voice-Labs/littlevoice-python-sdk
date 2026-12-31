from __future__ import annotations

import httpx
import pytest

from littlevoice import AsyncLittleVoice, InsufficientMinutesError, RateLimitError, WarmupStatuses

from .conftest import EXPLAIN_BODY, META, SCORE_BODY, USAGE, MakeAsyncClient, error_body, multipart, multipart_all, respond

pytestmark = pytest.mark.anyio

AUDIO = b"fake-audio"


async def test_async_score_headers_and_fields(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(respond(body=SCORE_BODY))
    async with lv:
        r = await lv.score(audio=AUDIO, text="ship", mode="gop")
    assert r.mean_score == 81
    req = rec.last
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert req.headers["user-agent"] == "littlevoice-python/0.1.0"
    assert {k: v[1] for k, v in multipart(req).items()} == {"audio": AUDIO, "text": b"ship", "mode": b"gop"}


async def test_async_all_methods(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(*[respond(body={**META, "status": "ok", "usage": USAGE}) for _ in range(7)])
    await lv.health()
    await lv.phonemes(AUDIO)
    await lv.read(audio=AUDIO, passage="Sam")
    await lv.explain(audio=AUDIO)
    await lv.transcribe(AUDIO)
    await lv.g2p("ship")
    assert (await lv.usage()).minutes_remaining == 87.5
    await lv.close()
    assert [r.url.path for r in rec.requests] == [
        "/healthz",
        "/v1/phonemes",
        "/v1/read",
        "/v1/explain",
        "/v1/transcribe",
        "/v1/g2p",
        "/v1/usage",
    ]


async def test_async_explain_fields_and_result(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(respond(body=EXPLAIN_BODY), respond(body=EXPLAIN_BODY))
    async with lv:
        r = await lv.explain(
            AUDIO,
            prompt="How did you solve 23 + 18?",
            key_terms=["tens", "regroup"],
            pause_threshold_ms=500,
            count_like_as_filler=False,
            filename="e.wav",
        )
        assert str(rec.last.url) == "https://api.test/v1/explain"
        assert multipart_all(rec.last) == [
            ("prompt", b"How did you solve 23 + 18?"),
            ("key_terms", b'["tens", "regroup"]'),
            ("pause_threshold_ms", b"500"),
            ("count_like_as_filler", b"false"),
            ("audio", AUDIO),
        ]
        assert multipart(rec.last)["audio"][0] == "e.wav"
        assert r.key_terms[0].times == [1.1, None] and r.self_corrections[1].type == "restart"
        assert r.timing.pauses[0].after_word is None and r.prompt == "How did you solve 23 + 18?"
        await lv.explain(AUDIO)
        assert [k for k, _ in multipart_all(rec.last)] == ["audio"]


async def test_async_explain_error(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(respond(402, error_body("insufficient_minutes")))
    with pytest.raises(InsufficientMinutesError):
        await lv.explain(AUDIO, key_terms=["tens"])
    with pytest.raises(ValueError):
        await lv.explain(AUDIO, pause_threshold_ms=10)
    assert len(rec.requests) == 1 and sleeps.calls == []


async def test_async_retry_on_429_rate_limited(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(
        respond(429, error_body("rate_limited"), headers={"Retry-After": "2"}), respond(body=SCORE_BODY)
    )
    await lv.score(audio=AUDIO, text="ship")
    assert sleeps.calls == [2] and len(rec.requests) == 2


async def test_async_retry_on_503_and_connection_error(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(
        respond(503, error_body("model_not_loaded")), httpx.ConnectError("refused"), respond(body={})
    )
    await lv.phonemes(AUDIO)
    assert len(rec.requests) == 3 and len(sleeps.calls) == 2


async def test_async_no_retry_on_402_or_daily_limit(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(
        respond(402, error_body("insufficient_minutes", buy_url="https://x/buy")),
        respond(429, error_body("daily_passage_limit")),
    )
    with pytest.raises(InsufficientMinutesError) as info:
        await lv.read(audio=AUDIO, passage="Sam")
    assert info.value.buy_url == "https://x/buy"
    with pytest.raises(RateLimitError):
        await lv.read(audio=AUDIO, passage="Sam")
    assert len(rec.requests) == 2 and sleeps.calls == []


async def test_async_health_on_503(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(respond(503, {"status": "loading", "detail": None, "word_service": "down", **META}))
    h = await lv.health()
    assert h.status == "loading" and len(rec.requests) == 1


async def test_async_warmup(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(respond(202, {"status": "skipped"}))
    w = await lv.warmup()
    req = rec.last
    assert req.method == "POST" and req.url.path == "/v1/warmup" and dict(req.url.params) == {"source": "sdk"}
    assert w.status == WarmupStatuses.SKIPPED


async def test_async_warmup_429(make_async_client: MakeAsyncClient) -> None:
    body = {"error": {"code": "rate_limited", "message": "Too many warm-ups"}}
    lv, rec, _ = make_async_client(*[respond(429, body, headers={"Retry-After": "60"}) for _ in range(3)])
    with pytest.raises(RateLimitError):
        await lv.warmup()
    assert len(rec.requests) == 1  # not retried


async def test_async_validation_before_request(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client()
    with pytest.raises(ValueError):
        await lv.score(audio=AUDIO)
    assert rec.requests == []


async def test_async_external_client_not_closed() -> None:
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    async with AsyncLittleVoice(http_client=http) as lv:
        await lv.g2p("ship")
    assert not http.is_closed
    await http.aclose()


@pytest.mark.anyio
async def test_async_filename(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(*[respond(body=SCORE_BODY) for _ in range(4)])
    await lv.score(AUDIO, text="ship", filename="short.wav")
    assert multipart(rec.last)["audio"][0] == "short.wav"
    await lv.phonemes(AUDIO, filename="p.wav")
    assert multipart(rec.last)["audio"][0] == "p.wav"
    await lv.read(AUDIO, passage="The dog.", filename="r.wav")
    assert multipart(rec.last)["audio"][0] == "r.wav"
    await lv.transcribe(AUDIO, filename="t.wav")
    assert multipart(rec.last)["audio"][0] == "t.wav"


async def test_async_api_key_accessor(monkeypatch: pytest.MonkeyPatch) -> None:
    async with AsyncLittleVoice() as lv:
        assert lv.api_key is None
    monkeypatch.setenv("LITTLEVOICE_API_KEY", "lv_env")
    async with AsyncLittleVoice() as lv:
        assert lv.api_key == "lv_env"
    async with AsyncLittleVoice(api_key="lv_test_explicit") as lv:
        assert lv.api_key == "lv_test_explicit"
