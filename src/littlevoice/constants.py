"""Named values for the API's enum-like strings.

Result fields stay plain strings, so a value a newer server adds still parses: compare against
these constants and treat anything else as unknown::

    from littlevoice import ReadWordResults

    for word in reading.words:
        if word.result == ReadWordResults.OMISSION:
            print(word.word, "was skipped")

The classes are namespaces of ``str`` constants, not enums: ``ReadWordResults.CORRECT`` *is* the
string ``"correct"``.
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "AlignmentOpTypes",
    "ErrorCodes",
    "ExplainFlags",
    "HealthStatuses",
    "InsertionTypes",
    "PhoneErrorTypes",
    "PurchaseStatuses",
    "ReadFlags",
    "ReadWordResults",
    "ScoreModes",
    "SelfCorrectionTypes",
    "WarmupStatuses",
    "WordServiceStatuses",
]


class ScoreModes:
    """Values for ``score(mode=...)`` and :attr:`ScoreResult.mode`."""

    MATCH: Final = "match"
    """The default: the sounds heard, and the sound errors in each word."""
    GOP: Final = "gop"
    """Also a 0-100 goodness-of-pronunciation score for each word and each sound."""


class ReadWordResults:
    """Values of :attr:`ReadWord.result`: how each passage word was read."""

    CORRECT: Final = "correct"
    """Read as written."""
    SUBSTITUTION: Final = "substitution"
    """Another word was said instead (see :attr:`ReadWord.said`)."""
    OMISSION: Final = "omission"
    """Skipped."""
    SELF_CORRECTION: Final = "self_correction"
    """Misread, then corrected (see :attr:`ReadWord.said`). Counts as correct."""
    NOT_REACHED: Final = "not_reached"
    """After the last word the reader attempted."""
    POSSIBLE_MISREAD: Final = "possible_misread"
    """The word model heard the word, but its sounds didn't match. Counts as correct; worth a listen."""


class InsertionTypes:
    """Values of :attr:`Insertion.type`: words said that aren't in the passage."""

    INSERTION: Final = "insertion"
    """An extra word, such as "um"."""
    REPETITION: Final = "repetition"
    """A passage word said again."""


class ReadFlags:
    """Values in :attr:`ReadResult.flags`: reasons a reading result needs care."""

    NOISY_AUDIO: Final = "noisy_audio"
    """Background noise was high enough to affect the result."""
    FORCED_CHUNK_CUT: Final = "forced_chunk_cut"
    """A long stretch of speech had to be cut without a pause."""
    NO_WORDS_RECOGNISED: Final = "no_words_recognised"
    """The word model recognised no words."""
    SELF_CORRECTION_HEURISTIC: Final = "self_correction_heuristic"
    """Some words were marked ``self_correction``, which is a heuristic."""
    POSSIBLE_MISREAD: Final = "possible_misread"
    """Some words were marked ``possible_misread``."""
    NO_TIMING: Final = "no_timing"
    """Words were attempted but no reading time could be measured, so there is no words-correct-per-minute."""


class SelfCorrectionTypes:
    """Values of :attr:`SelfCorrection.type`: how a child corrected themselves while explaining."""

    REPEAT: Final = "repeat"
    """Words said again ("the the", "I think I think")."""
    RESTART: Final = "restart"
    """Started again after a correction word ("five, no, six")."""


class ExplainFlags:
    """Values in :attr:`ExplainResult.flags`: reasons an explanation result needs care."""

    NOISY_AUDIO: Final = "noisy_audio"
    """Background noise was high enough to affect the result."""
    FORCED_CHUNK_CUT: Final = "forced_chunk_cut"
    """A long stretch of speech had to be cut without a pause."""
    NO_WORDS_RECOGNISED: Final = "no_words_recognised"
    """The word model recognised no words."""
    CONFIDENCE_UNAVAILABLE: Final = "confidence_unavailable"
    """The word model gave no confidence for some words, so ``low_confidence_words`` may be incomplete."""


class PhoneErrorTypes:
    """Values of :attr:`PhoneError.type`: the sound errors in a scored word."""

    SUBSTITUTION: Final = "substitution"
    """A different sound was heard."""
    DELETION: Final = "deletion"
    """An expected sound wasn't heard."""
    INSERTION: Final = "insertion"
    """An extra sound was heard."""


class AlignmentOpTypes:
    """Values of :attr:`AlignmentOp.type`: each step of the expected-to-heard alignment."""

    MATCH: Final = "match"
    """The expected sound was heard."""
    SUBSTITUTION: Final = "substitution"
    """A different sound was heard."""
    DELETION: Final = "deletion"
    """An expected sound wasn't heard."""
    INSERTION: Final = "insertion"
    """An extra sound was heard."""


class HealthStatuses:
    """Values of :attr:`Health.status`."""

    OK: Final = "ok"
    """Ready."""
    LOADING: Final = "loading"
    """The model is still loading (the server answers 503)."""
    ERROR: Final = "error"
    """The model failed to load (see :attr:`Health.detail`)."""


class WordServiceStatuses:
    """Values of :attr:`Health.word_service`: whether reading and transcription are available."""

    UP: Final = "up"
    """Available."""
    DOWN: Final = "down"
    """Unavailable: read, explain and transcribe fail with ``word_service_unavailable``."""
    CONFIGURED: Final = "configured"
    """Configured but not probed (probing would start a GPU); assumed up until a call fails."""


class WarmupStatuses:
    """Values of :attr:`WarmupResult.status`."""

    WARMING: Final = "warming"
    """A warm-up started; the word model is starting in the background."""
    WARM: Final = "warm"
    """The word model was used or warmed recently, so nothing was started."""
    SKIPPED: Final = "skipped"
    """The server has no word service configured, so there is nothing to warm."""


class PurchaseStatuses:
    """Values of :attr:`Purchase.status`."""

    OPEN: Final = "open"
    """The checkout was started and not yet paid."""
    PAYMENT_PENDING: Final = "payment_pending"
    """Paid by bank transfer that hasn't cleared yet; the minutes are added when it does."""
    PAID: Final = "paid"
    """Paid; the minutes were added."""
    FAILED: Final = "failed"
    """The payment failed."""
    EXPIRED: Final = "expired"
    """The checkout expired without payment."""


class ErrorCodes:
    """Values of :attr:`APIError.code`."""

    INVALID_API_KEY: Final = "invalid_api_key"
    """401: the API key is missing, invalid or revoked (:class:`AuthenticationError`)."""
    INSUFFICIENT_MINUTES: Final = "insufficient_minutes"
    """402: not enough minutes for this recording; retrying won't help (:class:`InsufficientMinutesError`)."""
    ACCOUNT_SUSPENDED: Final = "account_suspended"
    """403: the account is suspended (:class:`PermissionDeniedError`)."""
    RATE_LIMITED: Final = "rate_limited"
    """429: too many requests this minute. Retried automatically (:class:`RateLimitError`)."""
    TOO_MANY_CONCURRENT: Final = "too_many_concurrent"
    """429: too many requests running at once. Retried automatically (:class:`RateLimitError`)."""
    DAILY_PASSAGE_LIMIT: Final = "daily_passage_limit"
    """429: a free key's passage reads for today are used up; resets at midnight UTC. Not retried."""
    AUDIO_TOO_LONG: Final = "audio_too_long"
    """413: over the length limit for this endpoint."""
    AUDIO_TOO_SHORT: Final = "audio_too_short"
    """422: under 0.3 seconds, or empty."""
    UNSUPPORTED_FORMAT: Final = "unsupported_format"
    """415: the audio couldn't be decoded."""
    NO_SPEECH: Final = "no_speech"
    """422: no speech was found in the recording."""
    BAD_IPA: Final = "bad_ipa"
    """400: ``expected_ipa`` has symbols Little Voice doesn't support."""
    BAD_REQUEST: Final = "bad_request"
    """422: a field is missing or out of range."""
    WORD_SERVICE_UNAVAILABLE: Final = "word_service_unavailable"
    """503: the word model is unavailable; read, explain and transcribe fail, phoneme endpoints still work."""
    SERVICE_UNAVAILABLE: Final = "service_unavailable"
    """503: the API can't check keys right now. Retried automatically."""
    MODEL_NOT_LOADED: Final = "model_not_loaded"
    """503: the phonetic model hasn't finished loading. Retried automatically."""
    NOT_FOUND: Final = "not_found"
    """404: no such endpoint."""
    INVALID_REQUEST: Final = "invalid_request"
    """422: checkout was sent neither or both of a pack and an offer."""
    UNKNOWN_PACK: Final = "unknown_pack"
    """404: checkout named a pack that isn't on sale (see ``pricing()``)."""
    UNKNOWN_OFFER: Final = "unknown_offer"
    """404: checkout named an offer that isn't open to your account (see ``offers()``)."""
    BILLING_UNAVAILABLE: Final = "billing_unavailable"
    """503: buying minutes isn't available right now; checkout is never retried."""
    PRICING_UNAVAILABLE: Final = "pricing_unavailable"
    """503: prices can't be loaded right now. Retried automatically."""
    HTTP_ERROR: Final = "http_error"
    """Any other HTTP error, including responses with no Little Voice error body (e.g. a proxy page)."""
    INVALID_RESPONSE: Final = "invalid_response"
    """Set by this SDK: a successful response that wasn't the expected JSON."""
