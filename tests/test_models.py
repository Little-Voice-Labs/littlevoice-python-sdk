from __future__ import annotations

import dataclasses
from typing import Any, Dict

import pytest

from littlevoice import (
    ExplainResult,
    G2PResult,
    Health,
    PhonemesResult,
    ReadResult,
    ScoreResult,
    TranscribeResult,
    Usage,
)

from .conftest import EXPLAIN_BODY, META, SCORE_BODY, USAGE


def test_usage_minutes_remaining_number() -> None:
    u = Usage.from_dict(USAGE)
    assert u.minutes_remaining == 87.5
    assert u.next_expiry == "2027-12-01"
    assert u.requests_remaining_this_minute == 59
    assert not hasattr(u, "cycle_cost_usd") and not hasattr(u, "minutes_unlimited")


def test_usage_custom_tier_is_prepaid() -> None:
    body = {
        **USAGE,
        "tier": "custom",
        "price_plan": "custom-acme",
        "rate_usd_per_minute": 0.04333,
        "minutes_remaining": 412.5,
        "next_expiry": "2027-06-01",
        "requests_remaining_this_minute": None,
    }
    u = Usage.from_dict(body)
    assert u.minutes_remaining == 412.5
    assert u.rate_usd_per_minute == 0.04333
    assert u.minutes_used_period == "calendar_month"
    assert u.next_expiry == "2027-06-01"
    assert u.requests_remaining_this_minute is None


def test_usage_free_tier_next_expiry_optional() -> None:
    body = {**USAGE, "tier": "free", "minutes_used_period": "lifetime", "minutes_remaining": 3.25}
    del body["next_expiry"]
    u = Usage.from_dict(body)
    assert u.minutes_remaining == 3.25
    assert u.minutes_used_period == "lifetime"
    assert u.next_expiry is None
    with_expiry = Usage.from_dict({**body, "next_expiry": "2027-02-01"})
    assert with_expiry.next_expiry == "2027-02-01"


def test_unknown_fields_are_ignored() -> None:
    body: Dict[str, Any] = {
        **SCORE_BODY,
        "brand_new_field": {"nested": True},
        "words": [{**SCORE_BODY["words"][0], "future": 1, "errors": [{"type": "transposition", "position": 0, "x": 1}]}],
        "usage": {**USAGE, "loyalty_points": 3},
    }
    r = ScoreResult.from_dict(body)
    assert r.words[0].word == "ship"
    assert r.words[0].errors[0].type == "transposition"  # unknown enum values pass through
    assert r.raw["brand_new_field"] == {"nested": True}
    assert not hasattr(r, "brand_new_field")


def test_match_mode_has_no_gop_fields() -> None:
    body = {**SCORE_BODY, "mode": "match"}
    for k in ("gop_threshold", "mean_score"):
        body.pop(k)
    body["words"] = [
        {k: v for k, v in SCORE_BODY["words"][0].items() if k not in ("match_correct", "score", "sounded_like", "phone_scores")}
    ]
    r = ScoreResult.from_dict(body)
    assert r.mode == "match" and r.gop_threshold is None and r.mean_score is None
    w = r.words[0]
    assert w.score is None and w.phone_scores is None and w.sounded_like is None and w.match_correct is None


def test_models_are_frozen() -> None:
    r = ScoreResult.from_dict(SCORE_BODY)
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.mode = "match"  # type: ignore[misc]


def test_phonemes_result() -> None:
    body = {
        **META,
        "heard_ipa": "ʃ ɪ p",
        "heard_ipa_raw": "ʃɪp",
        "symbols": [{"symbol": "ʃ", "start": 0.1, "end": 0.2}],
        "duration_s": 0.8,
        "inference_s": 0.1,
        "processing_s": 0.2,
    }
    r = PhonemesResult.from_dict(body)
    assert r.symbols[0].symbol == "ʃ" and r.symbols[0].end == 0.2
    assert r.usage is None
    assert r.model.revision == "abc123"


READ_BODY: Dict[str, Any] = {
    "models": {"word": {"id": "whisper", "revision": "w1"}, "phonetic": META["model"]},
    "littlevoice_version": "0.9.0",
    "passage_words": 5,
    "attempted_words": 4,
    "correct_words": 3,
    "possible_misread_words": 1,
    "accuracy": 0.75,
    "words_correct_per_minute": 61.2,
    "reading_seconds": 2.94,
    "words": [
        {"index": 0, "word": "Sam", "result": "correct", "expected_ipa": "s æ m", "heard_ipa": "s æ m", "score": 90, "start": 0.1, "end": 0.4},
        {"index": 1, "word": "has", "result": "substitution", "said": "had", "expected_ipa": "h æ z", "said_ipa": "h æ d", "start": 0.5, "end": 0.7},
        {"index": 2, "word": "a", "result": "possible_misread", "score": 20, "word_model": "correct", "sounded_like": {"ə": "eɪ"}},
        {"index": 3, "word": "big", "result": "self_correction", "said": "bag big"},
        {"index": 4, "word": "dog", "result": "not_reached", "start": None, "end": None},
    ],
    "insertions": [{"after_index": -1, "said": "um", "type": "insertion", "start": 0.0, "end": 0.1}],
    "flags": ["noisy_audio"],
    "notes": ["note"],
    "transcript": "um Sam had a bag big",
    "chunks": [{"index": 0, "start": 0.0, "end": 3.0, "forced_cut": False, "text": "um Sam had a bag big"}],
    "audio_quality": {"snr_db": None, "speech_seconds": 2.5, "noisy": True},
    "misread_threshold": 35,
    "duration_s": 3.0,
    "phonetic_s": 0.4,
    "phonetic_on": "cpu",
    "word_service_s": 1.1,
    "gpu_seconds": None,
    "processing_s": 1.6,
}


def test_read_result() -> None:
    r = ReadResult.from_dict(READ_BODY)
    assert r.words_correct_per_minute == 61.2
    assert r.models.word is not None and r.models.word.id == "whisper"
    assert [w.result for w in r.words] == ["correct", "substitution", "possible_misread", "self_correction", "not_reached"]
    assert r.words[2].sounded_like == {"ə": "eɪ"} and r.words[2].word_model == "correct"
    assert r.words[1].said_ipa == "h æ d" and r.words[1].expected_ipa == "h æ z"
    assert r.words[0].said_ipa is None
    assert r.words[4].start is None
    assert r.insertions[0].after_index == -1
    assert r.audio_quality.snr_db is None and r.audio_quality.noisy is True
    assert r.misread_threshold == 35.0 and r.gpu_seconds is None
    assert r.chunks[0].forced_cut is False


def test_read_result_with_null_accuracy() -> None:
    r = ReadResult.from_dict({**READ_BODY, "accuracy": None, "words_correct_per_minute": None, "reading_seconds": None})
    assert r.accuracy is None and r.words_correct_per_minute is None


def test_transcribe_result_word_model_only() -> None:
    body = {
        "models": {"word": {"id": "whisper", "revision": "w1"}},
        "littlevoice_version": "0.9.0",
        "text": "Sam has a big dog",
        "chunks": [],
        "audio_quality": {"snr_db": 21.5, "speech_seconds": 2.0, "noisy": False},
        "duration_s": 2.5,
        "word_service_s": 1.0,
        "gpu_seconds": 1.2,
        "processing_s": 1.1,
    }
    r = TranscribeResult.from_dict(body)
    assert r.models.phonetic is None and r.text == "Sam has a big dog" and r.gpu_seconds == 1.2


def test_g2p_result() -> None:
    body = {**META, "text": "ship red", "expected_ipa": "ʃ ɪ p ɹ ɛ d", "words": [{"word": "ship", "ipa": ["ʃ ɪ p"], "source": "dict"}]}
    r = G2PResult.from_dict(body)
    assert r.words[0].ipa == ["ʃ ɪ p"] and r.words[0].source == "dict"


def test_health_minimal() -> None:
    h = Health.from_dict({"status": "loading", "word_service": "down", **META})
    assert h.status == "loading" and h.word_model is None


def test_explain_result() -> None:
    r = ExplainResult.from_dict(EXPLAIN_BODY)
    assert r.models.word is not None and r.models.word.id == "openai/whisper-large-v3-turbo"
    assert r.models.phonetic is not None and r.models.phonetic.revision == "abc123"
    assert r.littlevoice_version == "0.9.0"
    assert len(r.words) == 13
    um, tens, and_, then = r.words[0], r.words[5], r.words[11], r.words[12]
    assert um.filler is True and um.filler_before is False and um.confidence == 0.91
    assert tens.filler is False and tens.filler_before is True and tens.timing_estimated is False
    assert and_.timing_estimated is True and and_.confidence is None and and_.start == 4.3
    assert then.start is None and then.end is None and then.confidence is None
    t = r.timing
    assert t.duration_s == 5.0 and t.speech_s == 3.1 and t.words_per_minute == 232.3
    assert t.pause_threshold_ms == 700 and t.longest_pause_s == 1.1
    assert t.pauses[0].after_word is None and t.pauses[0].before_word == 0
    assert t.pauses[1].duration_s == 1.1 and t.pauses[1].after_word == 6
    f = r.fillers
    assert f.count == 2 and f.words == ["um"] and f.approximate is True
    assert f.inferred[0].before_word == 5 and f.inferred[0].at == 1.1 and f.inferred[1].at is None
    sc = r.self_corrections
    assert [c.type for c in sc] == ["repeat", "restart"]
    assert sc[0].words == [3, 4] and sc[0].said == "the the" and sc[0].start == 0.9
    assert sc[1].start is None and sc[1].end is None and sc[1].words == [7, 9]
    assert r.key_terms[0].term == "tens" and r.key_terms[0].said is True and r.key_terms[0].count == 2
    assert r.key_terms[0].times == [1.1, None]
    assert r.key_terms[1].said is False and r.key_terms[1].times == []
    lc = r.low_confidence_words[0]
    assert lc.index == 7 and lc.word == "five" and lc.confidence == 0.42 and lc.start == 3.1
    assert r.flags == ["confidence_unavailable"] and r.notes[0].startswith("Features, not scores")
    assert r.chunks[0].forced_cut is False and r.audio_quality.snr_db == 24.5
    assert r.phonetic_on == "gpu" and r.gpu_seconds == 1.4 and r.processing_s == 1.7
    assert r.prompt == "How did you solve 23 + 18?"
    assert r.usage is not None and r.usage.tier == "payg"
    assert r.raw["a_future_field"] == [1, 2] and r.raw["models"]["phonetic"]["quantized"] == "int8"


def test_explain_result_nulls_and_absent_fields() -> None:
    body: Dict[str, Any] = {
        **EXPLAIN_BODY,
        "transcript": "",
        "words": [],
        "timing": {"duration_s": 1.0, "speech_s": None, "words_per_minute": None, "pause_threshold_ms": 700, "pauses": [], "longest_pause_s": 0.0},
        "fillers": {"count": 0, "words": [], "inferred": [], "approximate": True},
        "self_corrections": [],
        "key_terms": [],
        "low_confidence_words": [],
        "flags": ["no_words_recognised"],
        "audio_quality": {"snr_db": None, "speech_seconds": 0.0, "noisy": False},
        "gpu_seconds": None,
        "prompt": None,
    }
    del body["usage"]
    r = ExplainResult.from_dict(body)
    assert r.words == [] and r.timing.speech_s is None and r.timing.words_per_minute is None
    assert r.prompt is None and r.gpu_seconds is None and r.usage is None
    assert r.audio_quality.snr_db is None and r.flags == ["no_words_recognised"]
    # a minimal or empty body still parses
    empty = ExplainResult.from_dict({})
    assert empty.words == [] and empty.timing.pauses == [] and empty.fillers.count == 0 and empty.prompt is None
