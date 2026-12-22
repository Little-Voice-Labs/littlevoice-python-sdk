"""Score a recording against the words the child meant to say.

    python examples/quickstart.py                              # the bundled sample
    python examples/quickstart.py path/to/clip.wav "ship red"  # your own path or https:// URL

Reads LITTLEVOICE_API_KEY (and LITTLEVOICE_BASE_URL, e.g. http://127.0.0.1:8080 for a local
server, which needs no key).

Scores support a teacher's judgment; they are not a diagnosis or placement decision.
"""

import sys

from littlevoice import AudioInput, LittleVoice, LittleVoiceError, samples


def main() -> int:
    audio: AudioInput
    if len(sys.argv) == 3:
        audio, text = sys.argv[1], sys.argv[2]
    elif len(sys.argv) == 1:
        audio, text = samples.word.audio, samples.word.text
    else:
        print(f"usage: {sys.argv[0]} [AUDIO_PATH_OR_URL TEXT]", file=sys.stderr)
        return 2

    try:
        with LittleVoice() as lv:
            result = lv.score(audio, text, scores=True)
    except LittleVoiceError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    print(f"expected: {result.expected_ipa}")
    print(f"heard:    {result.heard_ipa}")
    print(f"phone error rate: {result.phone_error_rate:.2f}  mean score: {result.mean_score}")
    for word in result.words:
        mark = "ok " if word.correct else "-- "
        sounds = " ".join(f"{p.phone}:{p.score}" for p in word.phone_scores or [])
        print(f"  {mark}{word.word:<12} score {word.score}  {sounds}")
    if result.usage is not None:
        u = result.usage
        print(f"cost ${u.this_call_cost_usd}  remaining {u.minutes_remaining} min")
    print("Scores support a teacher's judgment; they are not a diagnosis or placement decision.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
