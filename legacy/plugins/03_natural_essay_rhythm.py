"""Natural Essay Rhythm - human pauses, paragraph breaths and word bursts.

Synced with the REALISM checkbox (TOGGLE = "realism").

* Cognitive micro-pauses after sentence punctuation and commas.
* Longer breaths after paragraph breaks (two consecutive newlines).
* Common short words are typed in slightly faster bursts (small negative
  extra delay, bounded by the typing engine).
"""

import random
import time

NAME = "Natural Essay Rhythm"
DESCRIPTION = "Human micro-pauses, paragraph breaths and word bursts"
VERSION = "1.0.0"
DEFAULT_ENABLED = True
TOGGLE = "realism"

COMMON_SHORT_WORDS = frozenset(
    {
        "a", "an", "i", "is", "it", "to", "of", "in", "on", "at", "by", "or",
        "be", "do", "so", "if", "as", "we", "he", "my", "no", "up", "us",
        "the", "and", "for", "are", "but", "not", "you", "all", "can", "has",
        "had", "was", "one", "our", "out", "his", "her", "who", "how", "why",
        "its", "may", "new", "now", "see", "way", "use", "two", "man", "day",
        "that", "this", "with", "have", "from", "they", "will", "your", "when",
        "what", "into", "than", "them", "then", "some", "time", "very", "just",
    }
)


def _rng(context):
    rng = context.get("_rhythm_rng")
    if rng is None:
        rng = random.Random(context.get("seed", time.time_ns()))
        context["_rhythm_rng"] = rng
    return rng


def _word_around(text, index):
    start = index
    while start > 0 and (text[start - 1].isalpha() or text[start - 1] == "'"):
        start -= 1
    end = index + 1
    while end < len(text) and (text[end].isalpha() or text[end] == "'"):
        end += 1
    return start, end, text[start:end].lower()


def transform_text(text, context):
    return text


def _pause_after(char, index, text, rng):
    next_char = text[index + 1] if index + 1 < len(text) else ""
    at_boundary = next_char == "" or next_char.isspace()
    prev_char = text[index - 1] if index > 0 else ""

    if char == "\n":
        if prev_char == "\n":
            return rng.uniform(0.28, 0.42)      # paragraph breath
        return rng.uniform(0.05, 0.09)          # single line break
    if char in ".!?" and at_boundary:
        base = 0.16 if char == "." else 0.18
        return rng.uniform(base, base + 0.09)   # end of sentence
    if char == ",":
        return rng.uniform(0.055, 0.10)
    if char in ";:":
        return rng.uniform(0.075, 0.12)
    if char == "\u2014" or char == "\u2013":   # em / en dash
        return rng.uniform(0.07, 0.11)
    return 0.0


def on_keystroke(char, index, text, context):
    rng = _rng(context)

    if char.isalpha():
        start, end, word = _word_around(text, index)
        if word in COMMON_SHORT_WORDS:
            # A tiny speed-up inside familiar short words creates bursts.
            return rng.uniform(-0.018, -0.010)

    if char in ".!?,\n;:\u2014\u2013":
        return _pause_after(char, index, text, rng)
    return None
