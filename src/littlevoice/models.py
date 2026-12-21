"""Response models.

Every model is a frozen dataclass whose attribute names match the snake_case JSON on the wire.
``from_dict`` is tolerant: unknown fields are ignored and missing optional fields become ``None``,
so a newer server never breaks an older SDK. Each top-level result keeps the parsed JSON in
``.raw``.

Enum-like values (``mode``, ``result``, ``type``, ``status`` ...) are plain strings, so a value the
SDK has not heard of yet still deserializes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, TypeVar

__all__ = [
    "ModelInfo",
    "Usage",
    "Health",
    "Symbol",
    "PhonemesResult",
    "PhoneError",
    "PhoneScore",
    "ScoredWord",
    "AlignmentOp",
    "PhoneCounts",
    "ScoreResult",
    "Chunk",
    "AudioQuality",
    "ReadModels",
    "ReadWord",
    "Insertion",
    "ReadResult",
    "TranscribeResult",
    "ExplainWord",
    "Pause",
    "ExplainTiming",
    "InferredFiller",
    "Fillers",
    "SelfCorrection",
    "KeyTerm",
    "LowConfidenceWord",
    "ExplainResult",
    "G2PWord",
    "G2PResult",
]

T = TypeVar("T")
Json = Mapping[str, Any]


# --- tolerant field readers -------------------------------------------------------------------


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _str(d: Json, key: str, default: str = "") -> str:
    v = d.get(key)
    return v if isinstance(v, str) else default


def _opt_str(d: Json, key: str) -> Optional[str]:
    v = d.get(key)
    return v if isinstance(v, str) else None


def _opt_float(d: Json, key: str) -> Optional[float]:
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _float(d: Json, key: str) -> float:
    v = _opt_float(d, key)
    return 0.0 if v is None else v


def _opt_int(d: Json, key: str) -> Optional[int]:
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v)


def _int(d: Json, key: str) -> int:
    v = _opt_int(d, key)
    return 0 if v is None else v


def _opt_bool(d: Json, key: str) -> Optional[bool]:
    v = d.get(key)
    return v if isinstance(v, bool) else None


def _bool(d: Json, key: str) -> bool:
    return bool(_opt_bool(d, key))


def _str_list(d: Json, key: str) -> List[str]:
    v = d.get(key)
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _int_list(d: Json, key: str) -> List[int]:
    v = d.get(key)
    if not isinstance(v, list):
        return []
    return [int(x) for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)]


def _opt_float_list(d: Json, key: str) -> List[Optional[float]]:
    v = d.get(key)
    if not isinstance(v, list):
        return []
    return [None if isinstance(x, bool) or not isinstance(x, (int, float)) else float(x) for x in v]


def _str_map(d: Json, key: str) -> Optional[Dict[str, str]]:
    v = d.get(key)
    if not isinstance(v, Mapping):
        return None
    return {str(k): str(x) for k, x in v.items()}


def _list(d: Json, key: str, build: Callable[[Json], T]) -> List[T]:
    v = d.get(key)
    if not isinstance(v, list):
        return []
    return [build(x) for x in v if isinstance(x, Mapping)]


def _opt_obj(d: Json, key: str, build: Callable[[Json], T]) -> Optional[T]:
    v = d.get(key)
    return build(v) if isinstance(v, Mapping) else None


def _raw() -> Any:
    return field(default_factory=dict, repr=False, compare=False)


# --- shared -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelInfo:
    id: str
    revision: str

    @classmethod
    def from_dict(cls, d: Json) -> ModelInfo:
        return cls(id=_str(d, "id"), revision=_str(d, "revision"))


def _model(d: Json, key: str = "model") -> ModelInfo:
    return ModelInfo.from_dict(_dict(d.get(key)))


@dataclass(frozen=True)
class Usage:
    """The ``usage`` block on keyed responses (successes and errors alike).

    ``minutes_remaining`` is ``None`` when the plan is unlimited (Custom); check
    ``minutes_unlimited``.
    """

    tier: str
    price_plan: str
    rate_usd_per_minute: float
    this_call_seconds: int
    this_call_cost_usd: float
    requests_per_minute_limit: int
    minutes_used: float
    minutes_used_period: str
    minutes_remaining: Optional[float]
    minutes_unlimited: bool
    requests_remaining_this_minute: Optional[int] = None
    next_expiry: Optional[str] = None
    cycle_cost_usd: Optional[float] = None
    cycle_ends: Optional[str] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> Usage:
        remaining = d.get("minutes_remaining")
        unlimited = isinstance(remaining, str) and remaining.lower() == "unlimited"
        return cls(
            tier=_str(d, "tier"),
            price_plan=_str(d, "price_plan"),
            rate_usd_per_minute=_float(d, "rate_usd_per_minute"),
            this_call_seconds=_int(d, "this_call_seconds"),
            this_call_cost_usd=_float(d, "this_call_cost_usd"),
            requests_per_minute_limit=_int(d, "requests_per_minute_limit"),
            minutes_used=_float(d, "minutes_used"),
            minutes_used_period=_str(d, "minutes_used_period"),
            minutes_remaining=None if unlimited else _opt_float(d, "minutes_remaining"),
            minutes_unlimited=unlimited,
            requests_remaining_this_minute=_opt_int(d, "requests_remaining_this_minute"),
            next_expiry=_opt_str(d, "next_expiry"),
            cycle_cost_usd=_opt_float(d, "cycle_cost_usd"),
            cycle_ends=_opt_str(d, "cycle_ends"),
            raw=dict(d),
        )


def _usage(d: Json) -> Optional[Usage]:
    return _opt_obj(d, "usage", Usage.from_dict)


# --- health -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Health:
    """``status`` is ``"ok"``, ``"loading"`` or ``"error"`` (:class:`HealthStatuses`);
    ``word_service`` is ``"up"``, ``"down"`` or ``"configured"`` (:class:`WordServiceStatuses`)."""

    status: str
    model: ModelInfo
    littlevoice_version: str
    word_service: str
    detail: Optional[str] = None
    threads: Optional[int] = None
    word_model: Optional[ModelInfo] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> Health:
        return cls(
            status=_str(d, "status"),
            model=_model(d),
            littlevoice_version=_str(d, "littlevoice_version"),
            word_service=_str(d, "word_service"),
            detail=_opt_str(d, "detail"),
            threads=_opt_int(d, "threads"),
            word_model=_opt_obj(d, "word_model", ModelInfo.from_dict),
            raw=dict(d),
        )


# --- phonemes ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Symbol:
    symbol: str
    start: float
    end: float

    @classmethod
    def from_dict(cls, d: Json) -> Symbol:
        return cls(symbol=_str(d, "symbol"), start=_float(d, "start"), end=_float(d, "end"))


@dataclass(frozen=True)
class PhonemesResult:
    model: ModelInfo
    littlevoice_version: str
    heard_ipa: str
    heard_ipa_raw: str
    symbols: List[Symbol]
    duration_s: float
    inference_s: float
    processing_s: float
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> PhonemesResult:
        return cls(
            model=_model(d),
            littlevoice_version=_str(d, "littlevoice_version"),
            heard_ipa=_str(d, "heard_ipa"),
            heard_ipa_raw=_str(d, "heard_ipa_raw"),
            symbols=_list(d, "symbols", Symbol.from_dict),
            duration_s=_float(d, "duration_s"),
            inference_s=_float(d, "inference_s"),
            processing_s=_float(d, "processing_s"),
            usage=_usage(d),
            raw=dict(d),
        )


# --- score ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PhoneError:
    """``type`` is ``"substitution"``, ``"deletion"`` or ``"insertion"`` (:class:`PhoneErrorTypes`)."""

    type: str
    position: int
    expected: Optional[str] = None
    heard: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Json) -> PhoneError:
        return cls(
            type=_str(d, "type"),
            position=_int(d, "position"),
            expected=_opt_str(d, "expected"),
            heard=_opt_str(d, "heard"),
        )


@dataclass(frozen=True)
class PhoneScore:
    phone: str
    score: int

    @classmethod
    def from_dict(cls, d: Json) -> PhoneScore:
        return cls(phone=_str(d, "phone"), score=_int(d, "score"))


@dataclass(frozen=True)
class ScoredWord:
    """One expected word. ``match_correct``, ``score``, ``sounded_like`` and ``phone_scores`` are
    set in gop mode only."""

    word: str
    expected: str
    heard: str
    correct: bool
    errors: List[PhoneError]
    start: Optional[float] = None
    end: Optional[float] = None
    match_correct: Optional[bool] = None
    score: Optional[int] = None
    sounded_like: Optional[Dict[str, str]] = None
    phone_scores: Optional[List[PhoneScore]] = None

    @classmethod
    def from_dict(cls, d: Json) -> ScoredWord:
        return cls(
            word=_str(d, "word"),
            expected=_str(d, "expected"),
            heard=_str(d, "heard"),
            correct=_bool(d, "correct"),
            errors=_list(d, "errors", PhoneError.from_dict),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
            match_correct=_opt_bool(d, "match_correct"),
            score=_opt_int(d, "score"),
            sounded_like=_str_map(d, "sounded_like"),
            phone_scores=_list(d, "phone_scores", PhoneScore.from_dict) if isinstance(d.get("phone_scores"), list) else None,
        )


@dataclass(frozen=True)
class AlignmentOp:
    """``type`` is ``"match"``, ``"substitution"``, ``"deletion"`` or ``"insertion"``
    (:class:`AlignmentOpTypes`)."""

    type: str
    word: int
    position: int
    expected: Optional[str] = None
    heard: Optional[str] = None
    start: Optional[float] = None
    end: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> AlignmentOp:
        return cls(
            type=_str(d, "type"),
            word=_int(d, "word"),
            position=_int(d, "position"),
            expected=_opt_str(d, "expected"),
            heard=_opt_str(d, "heard"),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
        )


@dataclass(frozen=True)
class PhoneCounts:
    expected_phones: int
    substitutions: int
    deletions: int
    insertions: int

    @classmethod
    def from_dict(cls, d: Json) -> PhoneCounts:
        return cls(
            expected_phones=_int(d, "expected_phones"),
            substitutions=_int(d, "substitutions"),
            deletions=_int(d, "deletions"),
            insertions=_int(d, "insertions"),
        )


@dataclass(frozen=True)
class ScoreResult:
    """``mode`` is ``"match"`` or ``"gop"`` (:class:`ScoreModes`); ``gop_threshold`` and
    ``mean_score`` are gop only."""

    model: ModelInfo
    littlevoice_version: str
    mode: str
    expected_ipa: str
    heard_ipa: str
    heard_ipa_raw: str
    phone_error_rate: float
    counts: PhoneCounts
    tolerance: int
    words: List[ScoredWord]
    alignment: List[AlignmentOp]
    duration_s: float
    inference_s: float
    processing_s: float
    notes: List[str]
    gop_threshold: Optional[float] = None
    mean_score: Optional[int] = None
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> ScoreResult:
        return cls(
            model=_model(d),
            littlevoice_version=_str(d, "littlevoice_version"),
            mode=_str(d, "mode", "match"),
            expected_ipa=_str(d, "expected_ipa"),
            heard_ipa=_str(d, "heard_ipa"),
            heard_ipa_raw=_str(d, "heard_ipa_raw"),
            phone_error_rate=_float(d, "phone_error_rate"),
            counts=PhoneCounts.from_dict(_dict(d.get("counts"))),
            tolerance=_int(d, "tolerance"),
            words=_list(d, "words", ScoredWord.from_dict),
            alignment=_list(d, "alignment", AlignmentOp.from_dict),
            duration_s=_float(d, "duration_s"),
            inference_s=_float(d, "inference_s"),
            processing_s=_float(d, "processing_s"),
            notes=_str_list(d, "notes"),
            gop_threshold=_opt_float(d, "gop_threshold"),
            mean_score=_opt_int(d, "mean_score"),
            usage=_usage(d),
            raw=dict(d),
        )


# --- read / transcribe ------------------------------------------------------------------------


@dataclass(frozen=True)
class Chunk:
    index: int
    start: float
    end: float
    forced_cut: bool
    text: str

    @classmethod
    def from_dict(cls, d: Json) -> Chunk:
        return cls(
            index=_int(d, "index"),
            start=_float(d, "start"),
            end=_float(d, "end"),
            forced_cut=_bool(d, "forced_cut"),
            text=_str(d, "text"),
        )


@dataclass(frozen=True)
class AudioQuality:
    speech_seconds: float
    noisy: bool
    snr_db: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> AudioQuality:
        return cls(
            speech_seconds=_float(d, "speech_seconds"),
            noisy=_bool(d, "noisy"),
            snr_db=_opt_float(d, "snr_db"),
        )


@dataclass(frozen=True)
class ReadModels:
    word: Optional[ModelInfo] = None
    phonetic: Optional[ModelInfo] = None

    @classmethod
    def from_dict(cls, d: Json) -> ReadModels:
        return cls(
            word=_opt_obj(d, "word", ModelInfo.from_dict),
            phonetic=_opt_obj(d, "phonetic", ModelInfo.from_dict),
        )


@dataclass(frozen=True)
class ReadWord:
    """``result`` is ``"correct"``, ``"substitution"``, ``"omission"``, ``"self_correction"``,
    ``"not_reached"`` or ``"possible_misread"`` (:class:`ReadWordResults`)."""

    index: int
    word: str
    result: str
    said: Optional[str] = None
    expected_ipa: Optional[str] = None
    heard_ipa: Optional[str] = None
    said_ipa: Optional[str] = None
    score: Optional[int] = None
    word_model: Optional[str] = None
    sounded_like: Optional[Dict[str, str]] = None
    start: Optional[float] = None
    end: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> ReadWord:
        return cls(
            index=_int(d, "index"),
            word=_str(d, "word"),
            result=_str(d, "result"),
            said=_opt_str(d, "said"),
            expected_ipa=_opt_str(d, "expected_ipa"),
            heard_ipa=_opt_str(d, "heard_ipa"),
            said_ipa=_opt_str(d, "said_ipa"),
            score=_opt_int(d, "score"),
            word_model=_opt_str(d, "word_model"),
            sounded_like=_str_map(d, "sounded_like"),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
        )


@dataclass(frozen=True)
class Insertion:
    """Words said that are not in the passage. ``after_index`` is -1 before the first word;
    ``type`` is ``"insertion"`` or ``"repetition"`` (:class:`InsertionTypes`)."""

    after_index: int
    said: str
    type: str
    start: Optional[float] = None
    end: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> Insertion:
        return cls(
            after_index=_int(d, "after_index"),
            said=_str(d, "said"),
            type=_str(d, "type"),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
        )


@dataclass(frozen=True)
class ReadResult:
    """A passage reading. ``flags`` holds reasons the result needs care (:class:`ReadFlags`)."""

    models: ReadModels
    littlevoice_version: str
    passage_words: int
    attempted_words: int
    correct_words: int
    possible_misread_words: int
    words: List[ReadWord]
    insertions: List[Insertion]
    flags: List[str]
    notes: List[str]
    transcript: str
    chunks: List[Chunk]
    audio_quality: AudioQuality
    misread_threshold: float
    duration_s: float
    phonetic_s: float
    phonetic_on: str
    word_service_s: float
    processing_s: float
    accuracy: Optional[float] = None
    words_correct_per_minute: Optional[float] = None
    reading_seconds: Optional[float] = None
    gpu_seconds: Optional[float] = None
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> ReadResult:
        return cls(
            models=ReadModels.from_dict(_dict(d.get("models"))),
            littlevoice_version=_str(d, "littlevoice_version"),
            passage_words=_int(d, "passage_words"),
            attempted_words=_int(d, "attempted_words"),
            correct_words=_int(d, "correct_words"),
            possible_misread_words=_int(d, "possible_misread_words"),
            words=_list(d, "words", ReadWord.from_dict),
            insertions=_list(d, "insertions", Insertion.from_dict),
            flags=_str_list(d, "flags"),
            notes=_str_list(d, "notes"),
            transcript=_str(d, "transcript"),
            chunks=_list(d, "chunks", Chunk.from_dict),
            audio_quality=AudioQuality.from_dict(_dict(d.get("audio_quality"))),
            misread_threshold=_float(d, "misread_threshold"),
            duration_s=_float(d, "duration_s"),
            phonetic_s=_float(d, "phonetic_s"),
            phonetic_on=_str(d, "phonetic_on"),
            word_service_s=_float(d, "word_service_s"),
            processing_s=_float(d, "processing_s"),
            accuracy=_opt_float(d, "accuracy"),
            words_correct_per_minute=_opt_float(d, "words_correct_per_minute"),
            reading_seconds=_opt_float(d, "reading_seconds"),
            gpu_seconds=_opt_float(d, "gpu_seconds"),
            usage=_usage(d),
            raw=dict(d),
        )


@dataclass(frozen=True)
class TranscribeResult:
    models: ReadModels
    littlevoice_version: str
    text: str
    chunks: List[Chunk]
    audio_quality: AudioQuality
    duration_s: float
    word_service_s: float
    processing_s: float
    gpu_seconds: Optional[float] = None
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> TranscribeResult:
        return cls(
            models=ReadModels.from_dict(_dict(d.get("models"))),
            littlevoice_version=_str(d, "littlevoice_version"),
            text=_str(d, "text"),
            chunks=_list(d, "chunks", Chunk.from_dict),
            audio_quality=AudioQuality.from_dict(_dict(d.get("audio_quality"))),
            duration_s=_float(d, "duration_s"),
            word_service_s=_float(d, "word_service_s"),
            processing_s=_float(d, "processing_s"),
            gpu_seconds=_opt_float(d, "gpu_seconds"),
            usage=_usage(d),
            raw=dict(d),
        )


# --- explain ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ExplainWord:
    """One word the child said, fillers and restarts included. Times are seconds from the start
    of the audio; ``confidence`` is 0-1. Each is ``None`` when unavailable.

    ``filler``: the word is a filler (um, uh ...; "like" too with ``count_like_as_filler``).
    ``filler_before``: an unwritten filler was probably just before this word (inferred).
    ``timing_estimated``: no sounds were matched to this word, so its times are spaced evenly.
    """

    word: str
    start: Optional[float] = None
    end: Optional[float] = None
    confidence: Optional[float] = None
    filler: bool = False
    filler_before: bool = False
    timing_estimated: bool = False

    @classmethod
    def from_dict(cls, d: Json) -> ExplainWord:
        return cls(
            word=_str(d, "word"),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
            confidence=_opt_float(d, "confidence"),
            filler=_bool(d, "filler"),
            filler_before=_bool(d, "filler_before"),
            timing_estimated=_bool(d, "timing_estimated"),
        )


@dataclass(frozen=True)
class Pause:
    """A silence at least ``pause_threshold_ms`` long. ``after_word`` and ``before_word`` index
    :attr:`ExplainResult.words`; ``None`` at the start or end of the recording."""

    start: float
    end: float
    duration_s: float
    after_word: Optional[int] = None
    before_word: Optional[int] = None

    @classmethod
    def from_dict(cls, d: Json) -> Pause:
        return cls(
            start=_float(d, "start"),
            end=_float(d, "end"),
            duration_s=_float(d, "duration_s"),
            after_word=_opt_int(d, "after_word"),
            before_word=_opt_int(d, "before_word"),
        )


@dataclass(frozen=True)
class ExplainTiming:
    """``speech_s`` runs from the first word to the last, less the pauses; ``words_per_minute``
    counts non-filler words per minute of ``speech_s``. Both are ``None`` when there are no words."""

    duration_s: float
    pause_threshold_ms: int
    pauses: List[Pause]
    longest_pause_s: float
    speech_s: Optional[float] = None
    words_per_minute: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> ExplainTiming:
        return cls(
            duration_s=_float(d, "duration_s"),
            pause_threshold_ms=_int(d, "pause_threshold_ms"),
            pauses=_list(d, "pauses", Pause.from_dict),
            longest_pause_s=_float(d, "longest_pause_s"),
            speech_s=_opt_float(d, "speech_s"),
            words_per_minute=_opt_float(d, "words_per_minute"),
        )


@dataclass(frozen=True)
class InferredFiller:
    """A filler probably said just before word ``before_word`` but not written by the word model."""

    before_word: int
    at: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> InferredFiller:
        return cls(before_word=_int(d, "before_word"), at=_opt_float(d, "at"))


@dataclass(frozen=True)
class Fillers:
    """``count`` is the fillers written (``words``) plus those inferred."""

    count: int
    words: List[str]
    inferred: List[InferredFiller]
    approximate: bool

    @classmethod
    def from_dict(cls, d: Json) -> Fillers:
        return cls(
            count=_int(d, "count"),
            words=_str_list(d, "words"),
            inferred=_list(d, "inferred", InferredFiller.from_dict),
            approximate=_bool(d, "approximate"),
        )


@dataclass(frozen=True)
class SelfCorrection:
    """``type`` is ``"repeat"`` or ``"restart"`` (:class:`SelfCorrectionTypes`); ``words`` is the
    first and last index into :attr:`ExplainResult.words`."""

    type: str
    said: str
    words: List[int]
    start: Optional[float] = None
    end: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> SelfCorrection:
        return cls(
            type=_str(d, "type"),
            said=_str(d, "said"),
            words=_int_list(d, "words"),
            start=_opt_float(d, "start"),
            end=_opt_float(d, "end"),
        )


@dataclass(frozen=True)
class KeyTerm:
    """Whether a key term was said, and when (seconds; an entry is ``None`` if untimed)."""

    term: str
    said: bool
    count: int
    times: List[Optional[float]]

    @classmethod
    def from_dict(cls, d: Json) -> KeyTerm:
        return cls(
            term=_str(d, "term"),
            said=_bool(d, "said"),
            count=_int(d, "count"),
            times=_opt_float_list(d, "times"),
        )


@dataclass(frozen=True)
class LowConfidenceWord:
    """A word the word model was unsure of. ``index`` is into :attr:`ExplainResult.words`."""

    index: int
    word: str
    confidence: float
    start: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Json) -> LowConfidenceWord:
        return cls(
            index=_int(d, "index"),
            word=_str(d, "word"),
            confidence=_float(d, "confidence"),
            start=_opt_float(d, "start"),
        )


@dataclass(frozen=True)
class ExplainResult:
    """A child explaining their thinking: their exact words with timings, pauses, fillers,
    self-corrections, key terms and word confidence. Features, not scores. ``flags`` holds reasons
    the result needs care (:class:`ExplainFlags`); ``prompt`` is echoed as sent."""

    models: ReadModels
    littlevoice_version: str
    transcript: str
    words: List[ExplainWord]
    timing: ExplainTiming
    fillers: Fillers
    self_corrections: List[SelfCorrection]
    key_terms: List[KeyTerm]
    low_confidence_words: List[LowConfidenceWord]
    flags: List[str]
    notes: List[str]
    chunks: List[Chunk]
    audio_quality: AudioQuality
    duration_s: float
    phonetic_s: float
    phonetic_on: str
    word_service_s: float
    processing_s: float
    gpu_seconds: Optional[float] = None
    prompt: Optional[str] = None
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> ExplainResult:
        return cls(
            models=ReadModels.from_dict(_dict(d.get("models"))),
            littlevoice_version=_str(d, "littlevoice_version"),
            transcript=_str(d, "transcript"),
            words=_list(d, "words", ExplainWord.from_dict),
            timing=ExplainTiming.from_dict(_dict(d.get("timing"))),
            fillers=Fillers.from_dict(_dict(d.get("fillers"))),
            self_corrections=_list(d, "self_corrections", SelfCorrection.from_dict),
            key_terms=_list(d, "key_terms", KeyTerm.from_dict),
            low_confidence_words=_list(d, "low_confidence_words", LowConfidenceWord.from_dict),
            flags=_str_list(d, "flags"),
            notes=_str_list(d, "notes"),
            chunks=_list(d, "chunks", Chunk.from_dict),
            audio_quality=AudioQuality.from_dict(_dict(d.get("audio_quality"))),
            duration_s=_float(d, "duration_s"),
            phonetic_s=_float(d, "phonetic_s"),
            phonetic_on=_str(d, "phonetic_on"),
            word_service_s=_float(d, "word_service_s"),
            processing_s=_float(d, "processing_s"),
            gpu_seconds=_opt_float(d, "gpu_seconds"),
            prompt=_opt_str(d, "prompt"),
            usage=_usage(d),
            raw=dict(d),
        )


# --- g2p --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class G2PWord:
    word: str
    ipa: List[str]
    source: str

    @classmethod
    def from_dict(cls, d: Json) -> G2PWord:
        return cls(word=_str(d, "word"), ipa=_str_list(d, "ipa"), source=_str(d, "source"))


@dataclass(frozen=True)
class G2PResult:
    model: ModelInfo
    littlevoice_version: str
    text: str
    expected_ipa: str
    words: List[G2PWord]
    usage: Optional[Usage] = None
    raw: Dict[str, Any] = _raw()

    @classmethod
    def from_dict(cls, d: Json) -> G2PResult:
        return cls(
            model=_model(d),
            littlevoice_version=_str(d, "littlevoice_version"),
            text=_str(d, "text"),
            expected_ipa=_str(d, "expected_ipa"),
            words=_list(d, "words", G2PWord.from_dict),
            usage=_usage(d),
            raw=dict(d),
        )
