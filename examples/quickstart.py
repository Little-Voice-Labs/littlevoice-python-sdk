"""Score a recording against the words the child meant to say.

    python examples/quickstart.py path/to/clip.wav "ship red"

Reads LITTLEVOICE_API_KEY (and LITTLEVOICE_BASE_URL, e.g. http://127.0.0.1:8080 for a local
server, which needs no key).

Scores support a teacher's judgment; they are not a diagnosis or placement decision.
"""

import sys

from littlevoice import LittleVoice, LittleVoiceError


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} AUDIO_PATH TEXT", file=sys.stderr)
        return 2
    path, text = sys.argv[1], sys.argv[2]

    try:
        with LittleVoice() as lv:
            result = lv.score(audio=path, text=text, mode="gop")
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
        left = "unlimited" if u.minutes_unlimited else f"{u.minutes_remaining} min"
        print(f"cost ${u.this_call_cost_usd}  remaining {left}")
    print("Scores support a teacher's judgment; they are not a diagnosis or placement decision.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
