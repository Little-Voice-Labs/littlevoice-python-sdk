from __future__ import annotations

import pytest

import littlevoice
from littlevoice import (
    AlignmentOpTypes,
    APIError,
    ErrorCodes,
    ExplainFlags,
    ExplainResult,
    HealthStatuses,
    InsertionTypes,
    PhoneErrorTypes,
    PurchaseStatuses,
    ReadFlags,
    ReadResult,
    ReadWordResults,
    ScoreModes,
    SelfCorrectionTypes,
    WarmupStatuses,
    WordServiceStatuses,
)

from .conftest import EXPLAIN_BODY, SCORE_BODY, MakeClient, error_body, multipart, respond
from .test_models import READ_BODY


def test_values_match_the_wire() -> None:
    """The constants must equal the strings the server sends: pin every one."""
    assert [ScoreModes.MATCH, ScoreModes.GOP] == ["match", "gop"]
    assert [
        ReadWordResults.CORRECT,
        ReadWordResults.SUBSTITUTION,
        ReadWordResults.OMISSION,
        ReadWordResults.SELF_CORRECTION,
        ReadWordResults.NOT_REACHED,
        ReadWordResults.POSSIBLE_MISREAD,
    ] == ["correct", "substitution", "omission", "self_correction", "not_reached", "possible_misread"]
    assert [InsertionTypes.INSERTION, InsertionTypes.REPETITION] == ["insertion", "repetition"]
    assert [
        ReadFlags.NOISY_AUDIO,
        ReadFlags.FORCED_CHUNK_CUT,
        ReadFlags.NO_WORDS_RECOGNISED,
        ReadFlags.SELF_CORRECTION_HEURISTIC,
        ReadFlags.POSSIBLE_MISREAD,
        ReadFlags.NO_TIMING,
    ] == ["noisy_audio", "forced_chunk_cut", "no_words_recognised", "self_correction_heuristic", "possible_misread", "no_timing"]
    assert [SelfCorrectionTypes.REPEAT, SelfCorrectionTypes.RESTART] == ["repeat", "restart"]
    assert [
        ExplainFlags.NOISY_AUDIO,
        ExplainFlags.FORCED_CHUNK_CUT,
        ExplainFlags.NO_WORDS_RECOGNISED,
        ExplainFlags.CONFIDENCE_UNAVAILABLE,
    ] == ["noisy_audio", "forced_chunk_cut", "no_words_recognised", "confidence_unavailable"]
    assert [PhoneErrorTypes.SUBSTITUTION, PhoneErrorTypes.DELETION, PhoneErrorTypes.INSERTION] == [
        "substitution",
        "deletion",
        "insertion",
    ]
    assert [
        AlignmentOpTypes.MATCH,
        AlignmentOpTypes.SUBSTITUTION,
        AlignmentOpTypes.DELETION,
        AlignmentOpTypes.INSERTION,
    ] == ["match", "substitution", "deletion", "insertion"]
    assert [HealthStatuses.OK, HealthStatuses.LOADING, HealthStatuses.ERROR] == ["ok", "loading", "error"]
    assert [WarmupStatuses.WARMING, WarmupStatuses.WARM, WarmupStatuses.SKIPPED] == ["warming", "warm", "skipped"]
    assert [
        PurchaseStatuses.OPEN,
        PurchaseStatuses.PAYMENT_PENDING,
        PurchaseStatuses.PAID,
        PurchaseStatuses.FAILED,
        PurchaseStatuses.EXPIRED,
    ] == ["open", "payment_pending", "paid", "failed", "expired"]
    assert [WordServiceStatuses.UP, WordServiceStatuses.DOWN, WordServiceStatuses.CONFIGURED] == [
        "up",
        "down",
        "configured",
    ]
    assert [
        ErrorCodes.INVALID_API_KEY,
        ErrorCodes.INSUFFICIENT_MINUTES,
        ErrorCodes.ACCOUNT_SUSPENDED,
        ErrorCodes.RATE_LIMITED,
        ErrorCodes.TOO_MANY_CONCURRENT,
        ErrorCodes.DAILY_PASSAGE_LIMIT,
        ErrorCodes.AUDIO_TOO_LONG,
        ErrorCodes.AUDIO_TOO_SHORT,
        ErrorCodes.UNSUPPORTED_FORMAT,
        ErrorCodes.NO_SPEECH,
        ErrorCodes.BAD_IPA,
        ErrorCodes.BAD_REQUEST,
        ErrorCodes.WORD_SERVICE_UNAVAILABLE,
        ErrorCodes.SERVICE_UNAVAILABLE,
        ErrorCodes.MODEL_NOT_LOADED,
        ErrorCodes.NOT_FOUND,
        ErrorCodes.INVALID_REQUEST,
        ErrorCodes.UNKNOWN_PACK,
        ErrorCodes.UNKNOWN_OFFER,
        ErrorCodes.BILLING_UNAVAILABLE,
        ErrorCodes.PRICING_UNAVAILABLE,
        ErrorCodes.HTTP_ERROR,
        ErrorCodes.INVALID_RESPONSE,
    ] == [
        "invalid_api_key",
        "insufficient_minutes",
        "account_suspended",
        "rate_limited",
        "too_many_concurrent",
        "daily_passage_limit",
        "audio_too_long",
        "audio_too_short",
        "unsupported_format",
        "no_speech",
        "bad_ipa",
        "bad_request",
        "word_service_unavailable",
        "service_unavailable",
        "model_not_loaded",
        "not_found",
        "invalid_request",
        "unknown_pack",
        "unknown_offer",
        "billing_unavailable",
        "pricing_unavailable",
        "http_error",
        "invalid_response",
    ]


def test_constants_are_plain_strings_and_exported() -> None:
    assert type(ReadWordResults.CORRECT) is str
    for name in littlevoice.constants.__all__:
        assert name in littlevoice.__all__
        assert getattr(littlevoice, name) is getattr(littlevoice.constants, name)


def test_mode_constant_is_sent_as_is(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(b"audio", text="ship", mode=ScoreModes.GOP)
    assert multipart(rec.last)["mode"][1] == b"gop"


def test_parsed_values_compare_with_the_constants() -> None:
    r = ReadResult.from_dict(READ_BODY)
    assert r.words[0].result == ReadWordResults.CORRECT
    assert r.words[1].result == ReadWordResults.SUBSTITUTION
    assert r.words[2].result == ReadWordResults.POSSIBLE_MISREAD
    assert r.insertions[0].type == InsertionTypes.INSERTION
    assert ReadFlags.NOISY_AUDIO in r.flags


def test_explain_values_compare_with_the_constants() -> None:
    r = ExplainResult.from_dict(EXPLAIN_BODY)
    assert [c.type for c in r.self_corrections] == [SelfCorrectionTypes.REPEAT, SelfCorrectionTypes.RESTART]
    assert ExplainFlags.CONFIDENCE_UNAVAILABLE in r.flags


def test_error_code_can_be_matched_with_a_constant(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(422, body=error_body("no_speech")))
    with pytest.raises(APIError) as info:
        lv.score(b"audio", text="ship")
    assert info.value.code == ErrorCodes.NO_SPEECH
