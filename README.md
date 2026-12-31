# Little Voice Python SDK

Score children's speech with the [Little Voice](https://littlevoicelabs.com) API: words, passage
readings and spoken explanations.

## Install

```sh
pip install git+https://github.com/Little-Voice-Labs/littlevoice-python-sdk
```

Coming to PyPI as `littlevoice`; until then, install from GitHub as above.

Python 3.9+, one dependency (`httpx`), fully typed, sync and async clients, automatic retries. Keep
your API key on your server; never ship it in an app or web page.

## Get an API key

1. Sign up at **[littlevoicelabs.com/signup](https://littlevoicelabs.com/signup)** with your work
   email (personal addresses like Gmail aren't accepted). We email you a 6-digit code to confirm it.
2. Your account starts with **30 free minutes** of audio, every endpoint included.
3. On your [dashboard](https://littlevoicelabs.com/dashboard), under **API keys**, name a key and
   click **Create key**. Copy it straight away: it's shown only once.
4. Put it in your server's environment:

   ```bash
   export LITTLEVOICE_API_KEY=lv_live_...
   ```

Already have an account? [Sign in](https://littlevoicelabs.com/signin). Need more minutes?
[Contact us](https://littlevoicelabs.com/contact). If a call is made without a key, the error
message says where to get one.

## Quickstart

```python
from littlevoice import LittleVoice, samples

lv = LittleVoice()  # reads LITTLEVOICE_API_KEY

result = lv.score(samples.word.audio, samples.word.text, scores=True)
for word in result.words:
    print(word.word, word.correct, word.score)  # ship True 100 / red True 100
```

With your own recording: `lv.score("ship.wav", "ship")`.

## What you can call

```python
lv.score("ship.wav", "ship", scores=True)       # .words[i].correct, .score (0-100), .sounded_like
lv.read("reading.m4a", "The cat sat on the mat.")  # .passage, .accuracy, .words_correct_per_minute, .words[i].result
lv.explain("answer.webm", key_terms=["tens"])   # .transcript, .key_terms[i].said, .timing, .fillers
lv.phonemes("clip.wav")                         # .heard_ipa: "ʃɪpɹɛd"
lv.transcribe("clip.wav")                       # .text: "the cat sat on the hat ..."
lv.g2p("ship red")                              # .expected_ipa: "ʃɪp ɹɛd"
lv.usage()                                      # .minutes_remaining, .minutes_used, .tier
lv.pricing()                                    # .packs[i].code, .price_usd: "10.00", .free_minutes
lv.checkout(pack="starter")                     # .checkout_url: open it in a browser to pay
```

Audio can be a file path, an `https://` URL or `bytes`. The bundled `samples` (`word`,
`reading`, `explanation`) work with every call:

```python
reading = lv.read(samples.reading.audio, samples.reading.passage)
print(reading.accuracy)                                       # 0.95
print([(w.word, w.said) for w in reading.words if w.result != "correct"])  # [('mat', 'hat')]

e = lv.explain(samples.explanation.audio, prompt=samples.explanation.prompt,
               key_terms=samples.explanation.key_terms)
print([(k.term, k.said) for k in e.key_terms])  # [('tens', True), ('regroup', True), ('because', True)]
```

The samples are synthetic adult speech (Piper, public-domain LJSpeech voice), for trying the API;
not children's speech.

> **Scores support a teacher's judgment; they are not a diagnosis or placement decision.**
> Keep this sentence in any UI that shows Little Voice scores.

## Reference

### Audio

Every audio method (`score`, `read`, `explain`, `phonemes`, `transcribe`) takes:

- a **path** (`str` or `pathlib.Path`),
- an **http(s) URL** (a `str` starting with `http://` or `https://`, or an `httpx.URL`). The SDK
  downloads it once before calling the API, following redirects, within the client's `timeout`
  and without retries. Your API key and Little Voice headers are never sent to the URL's host.
  A failed download raises `LittleVoiceError` (`Could not download audio from ...: HTTP 404`;
  `APIConnectionError` when the host can't be reached); files over 50 MB are refused.
- **bytes** (`bytes`, `bytearray`, `memoryview`) or a binary file object (`open(path, "rb")`).

WAV, FLAC, MP3, M4A, OGG and WebM all work; the server detects the format.

The upload is named after the path, the URL's last path segment, or a file object's own name,
else "audio". Every audio method takes `filename=` to set it, e.g.
`lv.score(recording, "ship", filename="clip.webm")`. Only the last part of a path is sent.
Don't put student names or IDs in file names.

### Options

**`score(audio, text=None, *, ...)`**: give `text` or `expected_ipa` (exact sounds, instead of or
as well as `text`).

| Option | |
|---|---|
| `scores=True` | Add a 0-100 `score` per word, `phone_scores` per sound, and `sounded_like`. Without it, words are judged by counting sound errors. |
| `pass_score` | With scores: a word is `correct` at this score or above (0 < x ≤ 100, default 50). Turns `scores` on. |
| `allowed_errors` | Without scores: sound errors allowed per word before it is marked wrong (≥ 0, default 0). |
| `expected_ipa` | Expected IPA, space-separated. |

Older names still work: `mode="gop"`/`"match"` (= `scores=True`/`False`), `gop_threshold`
(= `pass_score`), `tolerance` (= `allowed_errors`). Giving a new name and its old one with
different values raises `ValueError`, as does `pass_score` with `scores=False`.

**`read(audio, passage, *, misread_threshold=None)`**: each word's `result` is `correct`,
`substitution`, `omission`, `self_correction`, `not_reached` or `possible_misread` (the word model
heard it right but it scored below `misread_threshold`, 0 < x ≤ 100). `reading.insertions` lists
extra words and repetitions; `reading.flags` and `reading.audio_quality` warn about noisy or short
recordings.

**`explain(audio, *, ...)`**: up to 2 minutes of a child explaining their thinking. Returns their
exact words (`words`, each with `start`/`end` seconds, a 0-1 `confidence`, and `filler` /
`filler_before` / `timing_estimated` markers), `timing` (speech time, words per minute, each
`pause` with the word indexes around it), `fillers`, `self_corrections` (`repeat` or `restart`,
with the word indexes they span), `key_terms` (whether, how often and when each was said),
`low_confidence_words` and `flags`. These are features, not scores.

| Option | |
|---|---|
| `prompt` | The question asked (at most 2000 characters). Echoed back as `.prompt`; never used for transcription. |
| `key_terms` | Up to 50 words or short phrases (each at most 6 words) to listen for. Sent as one form field holding a JSON list, so a term may contain a comma. |
| `pause_threshold_ms` | Shortest silence counted as a pause, 200-5000 (default 700). |
| `count_like_as_filler` | Count "like" as a filler (default `False`). |

**`phonemes(audio)`**: heard IPA with per-symbol timings. **`transcribe(audio)`**: a word
transcript. **`g2p(text)`**: the expected IPA for text (`.expected_ipa`, `.words[i].ipa`).
**`usage()`**: your account's minutes and limits, using no minutes (see [Usage](#usage)).
**`health()`**: `status` is `"ok"`, `"loading"` or `"error"` (also returned on 503).
**`warmup()`**: `POST /v1/warmup?source=sdk`. Starts the word model (used by read, transcribe
and explain) so the first of those calls doesn't wait for a cold start. Returns at once; needs no
API key and uses no minutes. Call it when a user is about to record. `status` is `"warming"`,
`"warm"` or `"skipped"`; too many from one address raise `RateLimitError` at once (not retried).

### Buying minutes

| Call | |
|---|---|
| `pricing()` | `GET /v1/pricing`. Public prices: the packs on sale, their rates and the free minutes. Needs no API key. `.packs[i]` has `code`, `name`, `minutes`, `price_cents`, `price_usd`, `rate_usd_per_minute`, `rate_cents_per_minute`; also `currency`, `free_minutes`, `billing` and `expiry`. |
| `offers()` | `GET /v1/offers`. Your account's private custom offers that can be bought now: `.offers[i]` has `id`, `name`, `minutes`, `price_usd`, `rate_usd_per_minute`, `last_buy_on` (or `None`). |
| `purchases()` | `GET /v1/purchases`. Your recent purchases, newest first, and their state: `.purchases[i]` has `checkout_id`, `pack_code` or `offer_id`, `name`, `minutes`, `price_usd`, `status` (`PurchaseStatuses`), `created_at`, `paid_at`. |
| `checkout(*, pack=None, offer=None)` | `POST /v1/checkout`. Starts a checkout for one pack (a code from `pricing()`) or one of your custom offers (an id from `offers()`); give exactly one. Open `.checkout_url` in a browser to pay; the minutes are added once payment clears (see `purchases()`; bank transfers show as `payment_pending` until then). Never retried, so a failure can't open a second checkout. |

```python
pack = min(lv.pricing().packs, key=lambda p: p.minutes)
session = lv.checkout(pack=pack.code)
print("Pay here:", session.checkout_url)
```

Prices and rates are decimal strings (`"10.00"`, `"0.045"`), never floats: use
`decimal.Decimal(pack.price_usd)` for arithmetic. `checkout` raises `APIError` with code
`unknown_pack` / `unknown_offer` (404), `invalid_request` (422) or `billing_unavailable` (503,
buying minutes isn't open).

Options are sent only when set. Every result is a frozen dataclass with snake_case attributes
matching the API's JSON, plus `.raw` (the parsed JSON dict). Unknown fields are ignored, so newer
servers don't break older SDKs.

### Configuration

| Argument | Default | |
|---|---|---|
| `api_key` | env `LITTLEVOICE_API_KEY` | Sent as `Authorization: Bearer <key>`. With no key, no header is sent. |
| `base_url` | env `LITTLEVOICE_BASE_URL`, else `https://api.littlevoicelabs.com` | Trailing `/` is stripped. |
| `timeout` | `300` | Seconds per attempt (a 3-minute reading plus a GPU cold start). |
| `max_retries` | `2` | Retries after the first attempt, so up to 3 attempts. |
| `http_client` | — | Your own `httpx.Client` / `httpx.AsyncClient` (proxies, custom TLS). Not closed by the SDK. |
| `transport` | — | An httpx transport for the client the SDK creates. |

Use the client as a context manager (`with LittleVoice() as lv:`) or call `lv.close()`.

### Errors and retries

```
LittleVoiceError                 base of everything the SDK raises (and failed audio downloads)
├── APIConnectionError           network failure, no HTTP response
│   └── APITimeoutError          an attempt exceeded `timeout`
└── APIError                     any non-2xx response
    ├── AuthenticationError      401
    ├── InsufficientMinutesError 402
    ├── PermissionDeniedError    403
    └── RateLimitError           429
```

`APIError` has `status`, `code`, `message`, `docs_url`, `buy_url`, `retry_after` (seconds),
`usage` and `body`. Bad arguments raise `ValueError`/`TypeError` before any request is sent.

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
    result = lv.read("reading.m4a", passage)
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
errors and 500 are not retried. Failed calls are never billed, so retries are safe. The one
exception is `checkout()`, which is never retried for any error, so a failure can't open a second
checkout.

### Usage

Keyed calls carry a `usage` block:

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

To check without scoring anything, call `lv.usage()`: it returns this block on its own, uses no
minutes and works with none left. It counts as one request toward your per-minute limit.

### Named values

Fields with a fixed set of values are plain strings, so a value a newer server adds never breaks
parsing. Compare them with these constants (and treat anything else as unknown). Each constant
*is* its string: `ReadWordResults.CORRECT == "correct"`.

| Class | Values of |
|---|---|
| `ScoreModes` | `ScoreResult.mode` (and the older `score(mode=...)`): `MATCH`, `GOP` |
| `ReadWordResults` | `ReadWord.result`: `CORRECT`, `SUBSTITUTION`, `OMISSION`, `SELF_CORRECTION`, `NOT_REACHED`, `POSSIBLE_MISREAD` |
| `InsertionTypes` | `Insertion.type`: `INSERTION`, `REPETITION` |
| `ReadFlags` | `ReadResult.flags`, e.g. `NOISY_AUDIO`, `POSSIBLE_MISREAD`, `NO_TIMING` |
| `SelfCorrectionTypes` | `SelfCorrection.type`: `REPEAT`, `RESTART` |
| `ExplainFlags` | `ExplainResult.flags`: `NOISY_AUDIO`, `FORCED_CHUNK_CUT`, `NO_WORDS_RECOGNISED`, `CONFIDENCE_UNAVAILABLE` |
| `PhoneErrorTypes` | `PhoneError.type`: `SUBSTITUTION`, `DELETION`, `INSERTION` |
| `AlignmentOpTypes` | `AlignmentOp.type`: `MATCH` plus the three above |
| `HealthStatuses`, `WordServiceStatuses` | `Health.status` and `Health.word_service` |
| `WarmupStatuses` | `WarmupResult.status`: `WARMING`, `WARM`, `SKIPPED` |
| `PurchaseStatuses` | `Purchase.status`: `OPEN`, `PAYMENT_PENDING`, `PAID`, `FAILED`, `EXPIRED` |
| `ErrorCodes` | `APIError.code`, e.g. `NO_SPEECH`, `AUDIO_TOO_LONG`, `WORD_SERVICE_UNAVAILABLE`; for buying minutes `BILLING_UNAVAILABLE`, `PRICING_UNAVAILABLE`, `UNKNOWN_PACK`, `UNKNOWN_OFFER`, `INVALID_REQUEST` |

### Async

`AsyncLittleVoice` has the same arguments and methods; URL audio is downloaded asynchronously.

```python
import asyncio
from littlevoice import AsyncLittleVoice, samples

async def main() -> None:
    async with AsyncLittleVoice() as lv:
        result = await lv.score(samples.word.audio, samples.word.text)
        print(result.words[0].correct)

asyncio.run(main())
```

### Local server

A Little Voice server running on your machine needs no key:

```python
lv = LittleVoice(base_url="http://127.0.0.1:8080")
print(lv.health().status)
```

### Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
.venv/bin/mypy src tests
python examples/quickstart.py            # scores the bundled sample; or: quickstart.py ship.wav "ship"
```

The live smoke test in `tests/test_live.py` runs only when `LITTLEVOICE_LIVE_BASE_URL` is set
(plus `LITTLEVOICE_LIVE_API_KEY` if that server needs one; `LITTLEVOICE_LIVE_READ=1` adds read,
explain and transcribe, which need a word service). It uses the bundled samples.

## License

MIT. See [LICENSE](LICENSE).
