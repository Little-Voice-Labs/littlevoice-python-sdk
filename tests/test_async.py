from __future__ import annotations

import httpx
import pytest

from littlevoice import AsyncLittleVoice, InsufficientMinutesError, RateLimitError

from .conftest import META, SCORE_BODY, MakeAsyncClient, error_body, multipart, respond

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
    lv, rec, _ = make_async_client(*[respond(body={**META, "status": "ok"}) for _ in range(5)])
    await lv.health()
    await lv.phonemes(AUDIO)
    await lv.read(audio=AUDIO, passage="Sam")
    await lv.transcribe(AUDIO)
    await lv.g2p("ship")
    await lv.close()
    assert [r.url.path for r in rec.requests] == ["/healthz", "/v1/phonemes", "/v1/read", "/v1/transcribe", "/v1/g2p"]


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
