# Little Voice Python SDK

Python client for the [Little Voice](https://littlevoicelabs.com) API, which scores children's
speech: the sounds a child said, how they compare to the words they meant to say, how a
passage reading went, and how a child explained their thinking.

> **Scores support a teacher's judgment; they are not a diagnosis or placement decision.**
> Keep this sentence in any UI that shows Little Voice scores.

- Python 3.9+, one dependency (`httpx`), fully typed (`py.typed`).
- Sync (`LittleVoice`) and async (`AsyncLittleVoice`) clients.
- Automatic retries for rate limits, timeouts and temporary server errors.

## Install

```sh
pip install littlevoice
```

## Quickstart: score a word

```python
from littlevoice import LittleVoice

lv = LittleVoice(api_key="lv_live_...")  # or set LITTLEVOICE_API_KEY

with open("ship.wav", "rb") as f:
    result = lv.score(audio=f, text="ship", mode="gop")

word = result.words[0]
print(word.word, word.correct, word.score)  # ship True 87
print(result.heard_ipa)                     # ʃɪp
print(word.phone_scores[0])                 # PhoneScore(phone='ʃ', score=91)
```

`audio` can be `bytes`, a binary file object (`open(path, "rb")`), or a path (`str` or
`pathlib.Path`). WAV, FLAC, MP3, M4A, OGG and WebM all work; the server detects the format.

The upload is named after the path or the file object's own name, or "audio" for bytes. Every
audio method takes `filename=` to set it, for example for audio you recorded into memory:
`lv.score(recording, text="ship", filename="clip.webm")`. Only the last part of a path is sent.
Don't put student names or IDs in it.

`mode="match"` (the default) counts sound errors per word against `tolerance` (default 0).
`mode="gop"` also gives a 0-100 goodness-of-pronunciation `score` per word, `phone_scores` per
sound and `sounded_like`; a word is `correct` when its score is at least `gop_threshold` (default
50). Give `expected_ipa` instead of (or as well as) `text` to score against exact sounds.

## Read a passage

```python
reading = lv.read(audio="reading.m4a", passage="The cat sat on the mat. It was a sunny day.")

print(reading.accuracy, reading.words_correct_per_minute)
for w in reading.words:
    if w.result != "correct":
        print(w.index, w.word, w.result, w.said)
```

Each word's `result` is `correct`, `substitution`, `omission`, `self_correction`, `not_reached`
or `possible_misread` (the word model heard it right but it scored below `misread_threshold`).
`reading.insertions` lists extra words and repetitions; `reading.flags` and
`reading.audio_quality` warn about noisy or short recordings.

## Oral reasoning: a child explaining their thinking

```python
with open("explanation.webm", "rb") as audio:
    explanation = lv.explain(audio=audio, prompt="How did you solve 23 + 18?", key_terms=["tens", "regroup", "because"])
print(explanation.key_terms)

for term in explanation.key_terms:
    print(term.term, term.said, term.count, term.times)   # tens True 2 [1.1, 3.9]
print(explanation.transcript)                            # their exact words, fillers included
print(explanation.timing.words_per_minute, explanation.timing.longest_pause_s)
print(explanation.fillers.count, [c.said for c in explanation.self_corrections])
```

`explain` takes up to 2 minutes of audio and returns the child's exact words (`words`, each with
`start`/`end` seconds, a 0-1 `confidence`, and `filler` / `filler_before` / `timing_estimated`
markers), `timing` (speech time, words per minute, and each `pause` with the word indexes around
it), `fillers`, `self_corrections` (`repeat` or `restart`, with the word indexes they span),
`key_terms` (whether and when each was said), `low_confidence_words` and `flags`. These are
features, not scores.

All arguments but `audio` are optional and are sent only when set:

| Argument | |
|---|---|
| `prompt` | The question asked (at most 2000 characters). Echoed back as `explanation.prompt`; never used for transcription. |
| `key_terms` | Up to 50 words or short phrases (each at most 6 words) to listen for. Sent as one form field holding a JSON list, so a term may contain a comma. |
| `pause_threshold_ms` | Shortest silence counted as a pause, 200-5000 (default 700). |
| `count_like_as_filler` | Count "like" as a filler (default `False`). |

## Other methods

```python
lv.phonemes(audio="clip.wav")       # heard IPA with per-symbol timings
lv.transcribe(audio="clip.wav")     # word transcript (word model)
lv.g2p("ship red")                  # expected IPA for text: .expected_ipa, .words[i].ipa
lv.health()                         # status "ok" | "loading" | "error" (also returned on 503)
```

Every result is a frozen dataclass with snake_case attributes matching the API's JSON, plus
`.raw` (the parsed JSON dict). Unknown fields are ignored, so newer servers don't break older
SDKs. Keyed calls carry a `usage` block:

```python
u = result.usage
if u is not None:
    print(u.tier, u.this_call_cost_usd, u.minutes_used)
    print(f"{u.minutes_remaining} minutes left")  # always a number: every plan is prepaid
    if u.next_expiry:                             # any tier, when some minutes expire
        print("next minutes expire", u.next_expiry)
```

`minutes_used_period` is `"lifetime"` on Free and `"calendar_month"` on Pay as you go and
Custom. `rate_usd_per_minute` is the rate actually paid for the call and can be a blended value
such as `0.04333`.

## Async

```python
import asyncio
from littlevoice import AsyncLittleVoice

async def main() -> None:
    async with AsyncLittleVoice() as lv:
        result = await lv.score(audio="ship.wav", text="ship")
        print(result.words[0].correct)

asyncio.run(main())
```

## Configuration

| Argument | Default | |
|---|---|---|
| `api_key` | env `LITTLEVOICE_API_KEY` | Sent as `Authorization: Bearer <key>`. With no key, no header is sent. |
| `base_url` | env `LITTLEVOICE_BASE_URL`, else `https://api.littlevoicelabs.com` | Trailing `/` is stripped. |
| `timeout` | `300` | Seconds per attempt (a 3-minute reading plus a GPU cold start). |
| `max_retries` | `2` | Retries after the first attempt, so up to 3 attempts. |
| `http_client` | — | Your own `httpx.Client` / `httpx.AsyncClient` (proxies, custom TLS). Not closed by the SDK. |
| `transport` | — | An httpx transport for the client the SDK creates. |

Use the client as a context manager (`with LittleVoice() as lv:`) or call `lv.close()`.

## Errors and retries

```
LittleVoiceError                 base of everything the SDK raises
├── APIConnectionError           network failure, no HTTP response
│   └── APITimeoutError          an attempt exceeded `timeout`
└── APIError                     any non-2xx response
    ├── AuthenticationError      401
    ├── InsufficientMinutesError 402
    ├── PermissionDeniedError    403
    └── RateLimitError           429
```

`APIError` has `status`, `code`, `message`, `docs_url`, `buy_url`, `retry_after` (seconds),
`usage` and `body`. Bad arguments (e.g. `score()` with neither `text` nor `expected_ipa`) raise
`ValueError`/`TypeError` before any request is sent.

**429 and 402 mean different things:**

- **429 `RateLimitError`** is temporary. `rate_limited` (too many requests this minute) and
  `too_many_concurrent` (too many calls running at once) are retried automatically, waiting for
  `Retry-After`. `daily_passage_limit` (Free tier's daily passage reads) is **not** retried; it
  resets at midnight UTC.
- **402 `InsufficientMinutesError`** means the prepaid balance is out of minutes. It is never
  retried; send the user to `err.buy_url`.

```python
from littlevoice import ErrorCodes, InsufficientMinutesError, RateLimitError

try:
    result = lv.read(audio="reading.m4a", passage=passage)
except InsufficientMinutesError as err:
    print("Out of minutes. Buy more:", err.buy_url)
except RateLimitError as err:
    if err.code == ErrorCodes.DAILY_PASSAGE_LIMIT:
        print("Daily passage limit reached; try again tomorrow.")
    else:
        print(err.code, "- try again in", err.retry_after, "s")
```

The SDK retries (up to `max_retries`) connection errors, timeouts, HTTP 408, 502, 503 and 504,
and 429 `rate_limited` / `too_many_concurrent`. It waits for `Retry-After` when the server sends
one (at most 60 s), otherwise `min(0.5 × 2^attempt, 8)` seconds with ±25% jitter. Other 4xx
errors and 500 are not retried. Failed calls are never billed, so retries are safe.

## Named values

Fields with a fixed set of values are plain strings, so a value a newer server adds never breaks
parsing. Compare them with these constants (and treat anything else as unknown). Each constant
*is* its string: `ReadWordResults.CORRECT == "correct"`.

| Class | Values of |
|---|---|
| `ScoreModes` | `score(mode=...)` and `ScoreResult.mode`: `MATCH`, `GOP` |
| `ReadWordResults` | `ReadWord.result`: `CORRECT`, `SUBSTITUTION`, `OMISSION`, `SELF_CORRECTION`, `NOT_REACHED`, `POSSIBLE_MISREAD` |
| `InsertionTypes` | `Insertion.type`: `INSERTION`, `REPETITION` |
| `ReadFlags` | `ReadResult.flags`, e.g. `NOISY_AUDIO`, `POSSIBLE_MISREAD`, `NO_TIMING` |
| `SelfCorrectionTypes` | `SelfCorrection.type`: `REPEAT`, `RESTART` |
| `ExplainFlags` | `ExplainResult.flags`: `NOISY_AUDIO`, `FORCED_CHUNK_CUT`, `NO_WORDS_RECOGNISED`, `CONFIDENCE_UNAVAILABLE` |
| `PhoneErrorTypes` | `PhoneError.type`: `SUBSTITUTION`, `DELETION`, `INSERTION` |
| `AlignmentOpTypes` | `AlignmentOp.type`: `MATCH` plus the three above |
| `HealthStatuses`, `WordServiceStatuses` | `Health.status` and `Health.word_service` |
| `ErrorCodes` | `APIError.code`, e.g. `NO_SPEECH`, `AUDIO_TOO_LONG`, `WORD_SERVICE_UNAVAILABLE` |

```python
from littlevoice import ReadFlags, ReadWordResults

reading = lv.read(audio="reading.m4a", passage=passage)
for word in reading.words:
    if word.result == ReadWordResults.OMISSION:
        print(word.word, "was skipped")
if ReadFlags.NOISY_AUDIO in reading.flags:
    print("The recording was noisy: check the result by ear.")
```

## Local server

A Little Voice server running on your machine needs no key:

```python
lv = LittleVoice(base_url="http://127.0.0.1:8080")
print(lv.health().status)
```

## Example

```sh
python examples/quickstart.py ship.wav "ship"
```

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
.venv/bin/mypy src tests
```

The live smoke test in `tests/test_live.py` runs only when `LITTLEVOICE_LIVE_BASE_URL` is set
(plus `LITTLEVOICE_LIVE_API_KEY` if that server needs one; `LITTLEVOICE_LIVE_READ=1` adds read,
explain and transcribe, which need a word service).
