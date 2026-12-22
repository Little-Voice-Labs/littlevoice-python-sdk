"""Little Voice: score children's speech.

    from littlevoice import LittleVoice, samples

    with LittleVoice() as lv:  # reads LITTLEVOICE_API_KEY
        result = lv.score(samples.word.audio, samples.word.text, scores=True)
        print(result.words[0].correct)  # or lv.score("ship.wav", "ship")

Scores support a teacher's judgment; they are not a diagnosis or placement decision.
"""

from ._base import AudioInput
from ._client import AsyncLittleVoice, LittleVoice
from .constants import (
    AlignmentOpTypes,
    ErrorCodes,
    ExplainFlags,
    HealthStatuses,
    InsertionTypes,
    PhoneErrorTypes,
    ReadFlags,
    ReadWordResults,
    ScoreModes,
    SelfCorrectionTypes,
    WordServiceStatuses,
)
from ._version import __version__
from . import samples
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    InsufficientMinutesError,
    LittleVoiceError,
    PermissionDeniedError,
    RateLimitError,
)
from .models import (
    AlignmentOp,
    AudioQuality,
    Chunk,
    ExplainResult,
    ExplainTiming,
    ExplainWord,
    Fillers,
    G2PResult,
    G2PWord,
    Health,
    InferredFiller,
    Insertion,
    KeyTerm,
    LowConfidenceWord,
    Pause,
    PhoneCounts,
    PhoneError,
    PhonemesResult,
    PhoneScore,
    ReadResult,
    ReadWord,
    ScoredWord,
    ScoreResult,
    SelfCorrection,
    Symbol,
    TranscribeResult,
    Usage,
)

__all__ = [
    "__version__",
    "LittleVoice",
    "AsyncLittleVoice",
    "AudioInput",
    "samples",
    "LittleVoiceError",
    "APIConnectionError",
    "APITimeoutError",
    "APIError",
    "AuthenticationError",
    "InsufficientMinutesError",
    "PermissionDeniedError",
    "RateLimitError",
    "AlignmentOp",
    "AudioQuality",
    "Chunk",
    "ExplainResult",
    "ExplainTiming",
    "ExplainWord",
    "Fillers",
    "G2PResult",
    "G2PWord",
    "Health",
    "InferredFiller",
    "Insertion",
    "KeyTerm",
    "LowConfidenceWord",
    "Pause",
    "PhoneCounts",
    "PhoneError",
    "PhonemesResult",
    "PhoneScore",
    "ReadResult",
    "ReadWord",
    "ScoredWord",
    "ScoreResult",
    "SelfCorrection",
    "Symbol",
    "TranscribeResult",
    "Usage",
    "AlignmentOpTypes",
    "ErrorCodes",
    "ExplainFlags",
    "HealthStatuses",
    "InsertionTypes",
    "PhoneErrorTypes",
    "ReadFlags",
    "ReadWordResults",
    "ScoreModes",
    "SelfCorrectionTypes",
    "WordServiceStatuses",
]
