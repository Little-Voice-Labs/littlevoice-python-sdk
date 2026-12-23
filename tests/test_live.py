"""Live smoke tests against a real Little Voice server.

Skipped unless LITTLEVOICE_LIVE_BASE_URL is set (LITTLEVOICE_LIVE_API_KEY too, if the server needs a
key). The read/explain/transcribe tests also need LITTLEVOICE_LIVE_READ=1 (a word service must be up).
"""

from __future__ import annotations

import io
import os
from typing import Iterator

import pytest

from littlevoice import LittleVoice, samples

BASE_URL = os.environ.get("LITTLEVOICE_LIVE_BASE_URL")
CLIP = samples.word.audio
READ_CLIP = samples.reading.audio
PASSAGE = samples.reading.passage

pytestmark = pytest.mark.skipif(not BASE_URL, reason="LITTLEVOICE_LIVE_BASE_URL not set")
needs_read = pytest.mark.skipif(os.environ.get("LITTLEVOICE_LIVE_READ") != "1", reason="LITTLEVOICE_LIVE_READ != 1")


@pytest.fixture
def lv(monkeypatch: pytest.MonkeyPatch) -> Iterator[LittleVoice]:
    # conftest clears the env for unit tests; put the key back for the live server
    key = os.environ.get("LITTLEVOICE_LIVE_API_KEY")
    with LittleVoice(api_key=key, base_url=BASE_URL) as client:
        yield client


def test_live_health(lv: LittleVoice) -> None:
    assert lv.health().status in ("ok", "loading", "error")


def test_live_warmup(lv: LittleVoice) -> None:
    assert lv.warmup().status in ("warming", "warm", "skipped")


def test_live_pricing() -> None:
    # Public: no key needed.
    with LittleVoice(api_key="", base_url=BASE_URL) as client:
        p = client.pricing()
    assert p.currency and p.packs and p.free_minutes >= 0
    assert all(isinstance(k.price_usd, str) and k.minutes > 0 for k in p.packs)


def test_live_offers(lv: LittleVoice) -> None:
    assert isinstance(lv.offers().offers, list)


def test_live_purchases(lv: LittleVoice) -> None:
    r = lv.purchases()
    assert isinstance(r.purchases, list) and len(r.purchases) <= 20


def test_live_phonemes(lv: LittleVoice) -> None:
    r = lv.phonemes(CLIP)
    assert r.heard_ipa
    assert r.symbols
    assert r.duration_s > 0


def test_live_score_match(lv: LittleVoice) -> None:
    r = lv.score(CLIP, "ship red")
    assert r.mode == "match"
    assert [w.word for w in r.words] == ["ship", "red"]
    assert r.words[0].phone_scores is None
    assert 0 <= r.phone_error_rate


def test_live_score_gop(lv: LittleVoice) -> None:
    r = lv.score(audio=io.BytesIO(CLIP), text="ship red", mode="gop", gop_threshold=50)
    assert r.mode == "gop"
    assert r.gop_threshold == 50
    assert r.words[0].phone_scores
    assert all(0 <= p.score <= 100 for p in r.words[0].phone_scores or [])


def test_live_score_sample_with_scores(lv: LittleVoice) -> None:
    r = lv.score(samples.word.audio, samples.word.text, scores=True)
    assert r.mode == "gop" and [w.correct for w in r.words] == [True, True]


def test_live_g2p(lv: LittleVoice) -> None:
    r = lv.g2p("ship red")
    assert [w.word for w in r.words] == ["ship", "red"]
    assert r.expected_ipa


@needs_read
def test_live_read(lv: LittleVoice) -> None:
    r = lv.read(READ_CLIP, PASSAGE)
    assert r.passage == PASSAGE
    assert r.passage_words == 20
    wrong = [(w.word, w.result, w.said) for w in r.words if w.result != "correct"]
    assert wrong == [("mat", "substitution", "hat")]
    assert isinstance(r.words_correct_per_minute, float)


@needs_read
def test_live_explain(lv: LittleVoice) -> None:
    s = samples.explanation
    r = lv.explain(s.audio, prompt=s.prompt, key_terms=[*s.key_terms, "kangaroo"])
    assert "tens" in r.transcript and r.words
    assert r.prompt == s.prompt
    assert [k.term for k in r.key_terms] == ["tens", "regroup", "because", "kangaroo"]
    assert [k.said for k in r.key_terms] == [True, True, True, False]
    assert r.timing.pause_threshold_ms == 700


@needs_read
def test_live_transcribe(lv: LittleVoice) -> None:
    r = lv.transcribe(READ_CLIP)
    assert "the cat sat on the" in r.text.lower()
