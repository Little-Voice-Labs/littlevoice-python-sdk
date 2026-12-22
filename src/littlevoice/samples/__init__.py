"""Sample recordings bundled with the SDK, for a first call with no recording of your own.

    from littlevoice import LittleVoice, samples

    with LittleVoice() as lv:
        result = lv.score(samples.word.audio, samples.word.text, scores=True)

Synthetic adult speech (Piper, public-domain LJSpeech voice), for trying the API; not children's
speech. Each clip is Ogg Opus.

- ``word``: says "ship red"; both words score 100.
- ``reading``: reads ``passage`` but says "hat" for "mat" (one substitution; accuracy 0.95).
- ``explanation``: answers ``prompt`` and says all three ``key_terms``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from typing import Tuple

__all__ = ["WordSample", "ReadingSample", "ExplanationSample", "word", "reading", "explanation"]


def _load(name: str) -> bytes:
    return resources.files(__name__).joinpath(name).read_bytes()


@dataclass(frozen=True)
class WordSample:
    """A short clip for ``score``: ``lv.score(word.audio, word.text)``."""

    audio: bytes = field(repr=False)
    filename: str
    text: str


@dataclass(frozen=True)
class ReadingSample:
    """A passage reading for ``read``: ``lv.read(reading.audio, reading.passage)``."""

    audio: bytes = field(repr=False)
    filename: str
    passage: str


@dataclass(frozen=True)
class ExplanationSample:
    """A spoken explanation for ``explain``:
    ``lv.explain(explanation.audio, prompt=explanation.prompt, key_terms=explanation.key_terms)``."""

    audio: bytes = field(repr=False)
    filename: str
    prompt: str
    key_terms: Tuple[str, ...]


word = WordSample(audio=_load("word.ogg"), filename="word.ogg", text="ship red")

reading = ReadingSample(
    audio=_load("reading.ogg"),
    filename="reading.ogg",
    passage="The cat sat on the mat. It was a sunny day, so the cat went to sleep in the sun.",
)

explanation = ExplanationSample(
    audio=_load("explanation.ogg"),
    filename="explanation.ogg",
    prompt="How did you solve 23 + 18?",
    key_terms=("tens", "regroup", "because"),
)
