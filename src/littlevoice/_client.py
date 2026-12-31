"""The synchronous ``LittleVoice`` and asynchronous ``AsyncLittleVoice`` clients."""

from __future__ import annotations

import asyncio
import time
from types import TracebackType
from typing import Any, Awaitable, Callable, Iterable, List, Literal, Mapping, Optional, Type, TypeVar

import httpx

from . import _base
from ._base import Audio, AudioInput, Config, RequestSpec
from .errors import LittleVoiceError
from .models import (
    CheckoutResult,
    ExplainResult,
    G2PResult,
    Health,
    OffersResult,
    PhonemesResult,
    PricingResult,
    PurchasesResult,
    ReadResult,
    ScoreResult,
    TranscribeResult,
    Usage,
    WarmupResult,
)

Mode = Literal["match", "gop"]
_C = TypeVar("_C", bound="LittleVoice")
_A = TypeVar("_A", bound="AsyncLittleVoice")


class LittleVoice:
    """Synchronous Little Voice client.

    Args:
        api_key: API key, sent as ``Authorization: Bearer <key>``. Defaults to the
            ``LITTLEVOICE_API_KEY`` environment variable. With no key, no Authorization header is
            sent (a local server runs keyless).
        base_url: defaults to ``LITTLEVOICE_BASE_URL``, else ``https://api.littlevoicelabs.com``.
        timeout: seconds per attempt (default 300: a 3-minute reading plus a GPU cold start).
        max_retries: retries after the first attempt (default 2, so up to 3 attempts).
        http_client: an ``httpx.Client`` to use instead of creating one. The SDK does not close a
            client you pass in.
        transport: an httpx transport for the client the SDK creates (e.g. ``httpx.MockTransport``
            in tests).

    Use as a context manager, or call :meth:`close` when done.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        http_client: Optional[httpx.Client] = None,
        transport: Optional[httpx.BaseTransport] = None,
        _sleep: Optional[Callable[[float], None]] = None,
    ) -> None:
        self._config: Config = _base.make_config(api_key, base_url, timeout, max_retries)
        self._owns_client = http_client is None
        self._client = http_client if http_client is not None else httpx.Client(transport=transport)
        self._sleep = _sleep or time.sleep

    @property
    def api_key(self) -> Optional[str]:
        """The API key this client sends (the ``api_key`` argument, else ``LITTLEVOICE_API_KEY``),
        or None when it sends none. Keep it out of logs."""
        return self._config.api_key

    @property
    def base_url(self) -> str:
        return self._config.base_url

    @property
    def timeout(self) -> float:
        return self._config.timeout

    @property
    def max_retries(self) -> int:
        return self._config.max_retries

    # --- lifecycle

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self: _C) -> _C:
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc: Optional[BaseException],
        tb: Optional[TracebackType],
    ) -> None:
        self.close()

    # --- transport

    def _download(self, audio: Audio) -> Audio:
        """Fetch URL audio once, without the API key or any Little Voice header."""
        url = audio.url
        assert url is not None
        request = _base.download_request(url, self._config)
        try:
            response = self._client.send(request, auth=None, follow_redirects=True, stream=True)
        except httpx.TransportError as exc:
            raise _base.map_download_error(url, exc) from exc
        try:
            _base.check_download_response(url, response)
            chunks: List[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > _base.MAX_DOWNLOAD_BYTES:
                    raise _base.too_large(url)
                chunks.append(chunk)
        except httpx.TransportError as exc:
            raise _base.map_download_error(url, exc) from exc
        finally:
            response.close()
        return Audio(b"".join(chunks), audio.filename)

    def _request(self, spec: RequestSpec, *, health: bool = False) -> Mapping[str, Any]:
        if spec.audio is not None and spec.audio.url is not None:
            spec.audio = self._download(spec.audio)
        attempt = 0
        while True:
            error: LittleVoiceError
            try:
                response = self._client.send(_base.build_request(self._client, self._config, spec))
            except httpx.TransportError as exc:
                error = _base.map_transport_error(exc)
            else:
                if response.is_success or (health and _base.is_health_body(response)):
                    return _base.json_body(response)
                error = _base.make_api_error(response, bool(self._config.api_key))
            if attempt >= self._config.max_retries or not _base.should_retry(error, spec.retry_429, spec.retry):
                raise error
            self._sleep(_base.retry_delay(attempt, error))
            attempt += 1

    # --- endpoints

    def health(self) -> Health:
        """``GET /healthz``. Returns the body for 200 and for 503 (model loading or failed to
        load; ``status`` says which)."""
        return Health.from_dict(self._request(_base.health_spec(), health=True))

    def warmup(self) -> WarmupResult:
        """``POST /v1/warmup?source=sdk``. Starts the word model (used by read, transcribe and
        explain) so the first of those calls doesn't wait for a cold start. Returns at once; needs
        no API key and uses no minutes. Call it when a user is about to record.

        ``status`` is ``"warming"``, ``"warm"`` or ``"skipped"`` (:class:`WarmupStatuses`). Too many
        warm-ups from one address raise :class:`RateLimitError` (429); a server with warm-ups
        turned off answers 404 (:class:`APIError`)."""
        return WarmupResult.from_dict(self._request(_base.warmup_spec()))

    def phonemes(self, audio: AudioInput, *, filename: Optional[str] = None) -> PhonemesResult:
        """``POST /v1/phonemes``: the IPA heard, with each symbol's timing."""
        return PhonemesResult.from_dict(self._request(_base.phonemes_spec(audio, filename)))

    def score(
        self,
        audio: AudioInput,
        text: Optional[str] = None,
        *,
        scores: Optional[bool] = None,
        pass_score: Optional[float] = None,
        allowed_errors: Optional[int] = None,
        expected_ipa: Optional[str] = None,
        filename: Optional[str] = None,
        mode: Optional[Mode] = None,
        gop_threshold: Optional[float] = None,
        tolerance: Optional[int] = None,
    ) -> ScoreResult:
        """``POST /v1/score``: expected vs heard sounds, word by word.

        ``lv.score("ship.wav", "ship", scores=True)``

        Args:
            audio: a path, an http(s) URL, bytes or a binary file object.
            text: the words the child was asked to say. Give this or ``expected_ipa``.
            scores: add a 0-100 score per word and per sound, and ``sounded_like``.
            pass_score: with scores, a word is correct at this score or above (0 < x <= 100;
                server default 50). Turns ``scores`` on.
            allowed_errors: without scores, sound errors allowed per word before it is marked
                wrong (>= 0; server default 0).
            expected_ipa: expected IPA, space-separated, instead of ``text``.
            filename: an upload name for bytes or a file object, e.g. "clip.webm" (default: the
                path's, URL's or file object's own name, else "audio"). Don't put student names in it.
            mode, gop_threshold, tolerance: older names for ``scores`` (``"gop"``/``"match"``),
                ``pass_score`` and ``allowed_errors``; still accepted.
        """
        spec = _base.score_spec(
            audio, text, expected_ipa, tolerance, mode, gop_threshold, filename, scores, pass_score, allowed_errors
        )
        return ScoreResult.from_dict(self._request(spec))

    def read(
        self,
        audio: AudioInput,
        passage: str,
        *,
        misread_threshold: Optional[float] = None,
        filename: Optional[str] = None,
    ) -> ReadResult:
        """``POST /v1/read``: a passage reading with per-word results, accuracy and words correct
        per minute.

        Args:
            passage: the passage the child read.
            misread_threshold: score (0 < x <= 100) below which a "correct" word is flagged
                ``possible_misread``.
            filename: an upload name for bytes or a file object, e.g. "clip.webm" (default: the
                path's, URL's or file object's own name, else "audio"). Don't put student names in it.
        """
        return ReadResult.from_dict(self._request(_base.read_spec(audio, passage, misread_threshold, filename)))

    def explain(
        self,
        audio: AudioInput,
        *,
        prompt: Optional[str] = None,
        key_terms: Optional[Iterable[str]] = None,
        pause_threshold_ms: Optional[int] = None,
        count_like_as_filler: Optional[bool] = None,
        filename: Optional[str] = None,
    ) -> ExplainResult:
        """``POST /v1/explain``: a child explaining their thinking (up to 2 minutes). Returns their
        exact words with timings, pauses, fillers, self-corrections, key terms and word
        confidence. Features, not scores.

        Args:
            prompt: the question the child was asked (at most 2000 characters). Echoed back as
                ``prompt``; never used for transcription.
            key_terms: words or short phrases to listen for (at most 50, each at most 6 words),
                e.g. ``["tens", "regroup"]``. Sent as one JSON-list form field.
            pause_threshold_ms: shortest silence counted as a pause (200-5000; server default 700).
            count_like_as_filler: count "like" as a filler (server default False).
            filename: an upload name for bytes or a file object, e.g. "clip.webm" (default: the
                path's, URL's or file object's own name, else "audio"). Don't put student names in it.
        """
        spec = _base.explain_spec(audio, prompt, key_terms, pause_threshold_ms, count_like_as_filler, filename)
        return ExplainResult.from_dict(self._request(spec))

    def transcribe(self, audio: AudioInput, *, filename: Optional[str] = None) -> TranscribeResult:
        """``POST /v1/transcribe``: a word transcript from the word model."""
        return TranscribeResult.from_dict(self._request(_base.transcribe_spec(audio, filename)))

    def g2p(self, text: str) -> G2PResult:
        """``GET /v1/g2p``: the expected IPA for some text, as the scorer compares it."""
        return G2PResult.from_dict(self._request(_base.g2p_spec(text)))

    def usage(self) -> Usage:
        """``GET /v1/usage``: your account's minutes used and remaining, tier and request limits.
        Uses no minutes."""
        return _base.usage_report(self._request(_base.usage_spec()))

    # --- billing

    def pricing(self) -> PricingResult:
        """``GET /v1/pricing``. Public prices: the packs on sale, their rates and the free minutes.
        Needs no API key."""
        return PricingResult.from_dict(self._request(_base.pricing_spec()))

    def offers(self) -> OffersResult:
        """``GET /v1/offers``. Your account's private custom offers that can be bought now."""
        return OffersResult.from_dict(self._request(_base.offers_spec()))

    def purchases(self) -> PurchasesResult:
        """``GET /v1/purchases``. Your recent purchases, newest first, and their state."""
        return PurchasesResult.from_dict(self._request(_base.purchases_spec()))

    def checkout(self, *, pack: Optional[str] = None, offer: Optional[str] = None) -> CheckoutResult:
        """``POST /v1/checkout``. Starts a checkout for one pack (a code from :meth:`pricing`) or
        one of your custom offers (an id from :meth:`offers`). Open ``checkout_url`` in a browser
        to pay; the minutes are added once payment clears (see :meth:`purchases`). Never retried,
        so a failure can't open a second checkout.

        Give exactly one of ``pack`` and ``offer``. Raises :class:`APIError` with code
        ``unknown_pack`` or ``unknown_offer`` (404), or ``billing_unavailable`` (503) when buying
        minutes isn't open."""
        return CheckoutResult.from_dict(self._request(_base.checkout_spec(pack, offer)))


class AsyncLittleVoice:
    """Asynchronous Little Voice client. Same arguments and methods as :class:`LittleVoice`,
    with ``http_client`` an ``httpx.AsyncClient`` and ``transport`` an async transport.

    Use as an async context manager, or ``await client.close()`` when done.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        _sleep: Optional[Callable[[float], Awaitable[None]]] = None,
    ) -> None:
        self._config: Config = _base.make_config(api_key, base_url, timeout, max_retries)
        self._owns_client = http_client is None
        self._client = http_client if http_client is not None else httpx.AsyncClient(transport=transport)
        self._sleep = _sleep or asyncio.sleep

    @property
    def api_key(self) -> Optional[str]:
        """The API key this client sends (the ``api_key`` argument, else ``LITTLEVOICE_API_KEY``),
        or None when it sends none. Keep it out of logs."""
        return self._config.api_key

    @property
    def base_url(self) -> str:
        return self._config.base_url

    @property
    def timeout(self) -> float:
        return self._config.timeout

    @property
    def max_retries(self) -> int:
        return self._config.max_retries

    # --- lifecycle

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self: _A) -> _A:
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc: Optional[BaseException],
        tb: Optional[TracebackType],
    ) -> None:
        await self.close()

    # --- transport

    async def _download(self, audio: Audio) -> Audio:
        """Fetch URL audio once, without the API key or any Little Voice header."""
        url = audio.url
        assert url is not None
        request = _base.download_request(url, self._config)
        try:
            response = await self._client.send(request, auth=None, follow_redirects=True, stream=True)
        except httpx.TransportError as exc:
            raise _base.map_download_error(url, exc) from exc
        try:
            _base.check_download_response(url, response)
            chunks: List[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > _base.MAX_DOWNLOAD_BYTES:
                    raise _base.too_large(url)
                chunks.append(chunk)
        except httpx.TransportError as exc:
            raise _base.map_download_error(url, exc) from exc
        finally:
            await response.aclose()
        return Audio(b"".join(chunks), audio.filename)

    async def _request(self, spec: RequestSpec, *, health: bool = False) -> Mapping[str, Any]:
        if spec.audio is not None and spec.audio.url is not None:
            spec.audio = await self._download(spec.audio)
        attempt = 0
        while True:
            error: LittleVoiceError
            try:
                response = await self._client.send(_base.build_request(self._client, self._config, spec))
            except httpx.TransportError as exc:
                error = _base.map_transport_error(exc)
            else:
                if response.is_success or (health and _base.is_health_body(response)):
                    return _base.json_body(response)
                error = _base.make_api_error(response, bool(self._config.api_key))
            if attempt >= self._config.max_retries or not _base.should_retry(error, spec.retry_429, spec.retry):
                raise error
            await self._sleep(_base.retry_delay(attempt, error))
            attempt += 1

    # --- endpoints

    async def health(self) -> Health:
        """``GET /healthz``. Returns the body for 200 and for 503 (``status`` says which)."""
        return Health.from_dict(await self._request(_base.health_spec(), health=True))

    async def warmup(self) -> WarmupResult:
        """``POST /v1/warmup?source=sdk``. Starts the word model (used by read, transcribe and
        explain) so the first of those calls doesn't wait for a cold start. Returns at once; needs
        no API key and uses no minutes. Call it when a user is about to record.

        ``status`` is ``"warming"``, ``"warm"`` or ``"skipped"`` (:class:`WarmupStatuses`). Too many
        warm-ups from one address raise :class:`RateLimitError` (429); a server with warm-ups
        turned off answers 404 (:class:`APIError`)."""
        return WarmupResult.from_dict(await self._request(_base.warmup_spec()))

    async def phonemes(self, audio: AudioInput, *, filename: Optional[str] = None) -> PhonemesResult:
        """``POST /v1/phonemes``."""
        return PhonemesResult.from_dict(await self._request(_base.phonemes_spec(audio, filename)))

    async def score(
        self,
        audio: AudioInput,
        text: Optional[str] = None,
        *,
        scores: Optional[bool] = None,
        pass_score: Optional[float] = None,
        allowed_errors: Optional[int] = None,
        expected_ipa: Optional[str] = None,
        filename: Optional[str] = None,
        mode: Optional[Mode] = None,
        gop_threshold: Optional[float] = None,
        tolerance: Optional[int] = None,
    ) -> ScoreResult:
        """``POST /v1/score``. Same arguments as :meth:`LittleVoice.score`."""
        spec = _base.score_spec(
            audio, text, expected_ipa, tolerance, mode, gop_threshold, filename, scores, pass_score, allowed_errors
        )
        return ScoreResult.from_dict(await self._request(spec))

    async def read(
        self,
        audio: AudioInput,
        passage: str,
        *,
        misread_threshold: Optional[float] = None,
        filename: Optional[str] = None,
    ) -> ReadResult:
        """``POST /v1/read``."""
        return ReadResult.from_dict(await self._request(_base.read_spec(audio, passage, misread_threshold, filename)))

    async def explain(
        self,
        audio: AudioInput,
        *,
        prompt: Optional[str] = None,
        key_terms: Optional[Iterable[str]] = None,
        pause_threshold_ms: Optional[int] = None,
        count_like_as_filler: Optional[bool] = None,
        filename: Optional[str] = None,
    ) -> ExplainResult:
        """``POST /v1/explain``."""
        spec = _base.explain_spec(audio, prompt, key_terms, pause_threshold_ms, count_like_as_filler, filename)
        return ExplainResult.from_dict(await self._request(spec))

    async def transcribe(self, audio: AudioInput, *, filename: Optional[str] = None) -> TranscribeResult:
        """``POST /v1/transcribe``."""
        return TranscribeResult.from_dict(await self._request(_base.transcribe_spec(audio, filename)))

    async def g2p(self, text: str) -> G2PResult:
        """``GET /v1/g2p``."""
        return G2PResult.from_dict(await self._request(_base.g2p_spec(text)))

    async def usage(self) -> Usage:
        """``GET /v1/usage``: your account's minutes used and remaining, tier and request limits.
        Uses no minutes."""
        return _base.usage_report(await self._request(_base.usage_spec()))

    # --- billing

    async def pricing(self) -> PricingResult:
        """``GET /v1/pricing``. Public prices: the packs on sale, their rates and the free minutes.
        Needs no API key."""
        return PricingResult.from_dict(await self._request(_base.pricing_spec()))

    async def offers(self) -> OffersResult:
        """``GET /v1/offers``. Your account's private custom offers that can be bought now."""
        return OffersResult.from_dict(await self._request(_base.offers_spec()))

    async def purchases(self) -> PurchasesResult:
        """``GET /v1/purchases``. Your recent purchases, newest first, and their state."""
        return PurchasesResult.from_dict(await self._request(_base.purchases_spec()))

    async def checkout(self, *, pack: Optional[str] = None, offer: Optional[str] = None) -> CheckoutResult:
        """``POST /v1/checkout``. Starts a checkout for one pack (a code from :meth:`pricing`) or
        one of your custom offers (an id from :meth:`offers`). Open ``checkout_url`` in a browser
        to pay; the minutes are added once payment clears (see :meth:`purchases`). Never retried,
        so a failure can't open a second checkout. Same arguments as :meth:`LittleVoice.checkout`."""
        return CheckoutResult.from_dict(await self._request(_base.checkout_spec(pack, offer)))
