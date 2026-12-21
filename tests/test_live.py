"""Live smoke tests against a real Little Voice server.

Skipped unless LITTLEVOICE_LIVE_BASE_URL is set (LITTLEVOICE_LIVE_API_KEY too, if the server needs a
key). The read/explain/transcribe tests also need LITTLEVOICE_LIVE_READ=1 (a word service must be up).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

import pytest

from littlevoice import LittleVoice

BASE_URL = os.environ.get("LITTLEVOICE_LIVE_BASE_URL")
SERVER_REPO = Path(os.environ.get("LITTLEVOICE_SERVER_REPO", "/Users/drewshoaf/lvl/littlevoice"))
CLIP = SERVER_REPO / "tests/fixtures/clips/ship_red.wav"
READ_CLIP = SERVER_REPO / "harness/sets/planted/short_errors.wav"
PASSAGE = (
    "Sam has a big brown dog. The dog likes to run in the park. One day the dog ran after a red ball. "
    "Sam ran too, and they both fell in the grass."
)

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


def test_live_phonemes(lv: LittleVoice) -> None:
    r = lv.phonemes(CLIP)
    assert r.heard_ipa
    assert r.symbols
    assert r.duration_s > 0


def test_live_score_match(lv: LittleVoice) -> None:
    r = lv.score(audio=CLIP, text="ship red")
    assert r.mode == "match"
    assert [w.word for w in r.words] == ["ship", "red"]
    assert r.words[0].phone_scores is None
    assert 0 <= r.phone_error_rate


def test_live_score_gop(lv: LittleVoice) -> None:
    with open(CLIP, "rb") as f:
        r = lv.score(audio=f, text="ship red", mode="gop", gop_threshold=50)
    assert r.mode == "gop"
    assert r.gop_threshold == 50
    assert r.words[0].phone_scores
    assert all(0 <= p.score <= 100 for p in r.words[0].phone_scores or [])


def test_live_g2p(lv: LittleVoice) -> None:
    r = lv.g2p("ship red")
    assert [w.word for w in r.words] == ["ship", "red"]
    assert r.expected_ipa


@needs_read
def test_live_read(lv: LittleVoice) -> None:
    r = lv.read(audio=READ_CLIP, passage=PASSAGE)
    assert r.passage_words == 33
    assert any(w.result != "correct" for w in r.words)
    assert r.insertions
    assert isinstance(r.words_correct_per_minute, float)


@needs_read
def test_live_explain(lv: LittleVoice) -> None:
    r = lv.explain(audio=READ_CLIP, prompt="Tell me about the story.", key_terms=["dog", "red ball", "kangaroo"])
    assert "Sam" in r.transcript and r.words
    assert r.prompt == "Tell me about the story."
    assert [k.term for k in r.key_terms] == ["dog", "red ball", "kangaroo"]
    assert r.key_terms[0].said and not r.key_terms[2].said
    assert r.timing.pause_threshold_ms == 700


@needs_read
def test_live_transcribe(lv: LittleVoice) -> None:
    r = lv.transcribe(READ_CLIP)
    assert "Sam has a big dog" in r.text
