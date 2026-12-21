"""Little Voice: score children's speech.

    from littlevoice import LittleVoice

    with LittleVoice() as lv:  # reads LITTLEVOICE_API_KEY
        result = lv.score(audio="ship.wav", text="ship")
        print(result.words[0].correct)

Scores support a teacher's judgment; they are not a diagnosis or placement decision.
"""

from ._base import AudioInput
from ._client import AsyncLittleVoice, LittleVoice
from .constants import (
    AlignmentOpTypes,
    ErrorCodes,
    HealthStatuses,
    InsertionTypes,
    PhoneErrorTypes,
    ReadFlags,
    ReadWordResults,
    ScoreModes,
    WordServiceStatuses,
)
from ._version import __version__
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
    G2PResult,
    G2PWord,
    Health,
    Insertion,
    ModelInfo,
    PhoneCounts,
    PhoneError,
    PhonemesResult,
    PhoneScore,
    ReadModels,
    ReadResult,
    ReadWord,
    ScoredWord,
    ScoreResult,
    Symbol,
    TranscribeResult,
    Usage,
)

__all__ = [
    "__version__",
    "LittleVoice",
    "AsyncLittleVoice",
    "AudioInput",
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
    "G2PResult",
    "G2PWord",
    "Health",
    "Insertion",
    "ModelInfo",
    "PhoneCounts",
    "PhoneError",
    "PhonemesResult",
    "PhoneScore",
    "ReadModels",
    "ReadResult",
    "ReadWord",
    "ScoredWord",
    "ScoreResult",
    "Symbol",
    "TranscribeResult",
    "Usage",
    "AlignmentOpTypes",
    "ErrorCodes",
    "HealthStatuses",
    "InsertionTypes",
    "PhoneErrorTypes",
    "ReadFlags",
    "ReadWordResults",
    "ScoreModes",
    "WordServiceStatuses",
]
