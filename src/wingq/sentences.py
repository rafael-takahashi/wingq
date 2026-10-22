"""Split manually created captions into sentences."""

import re
from dataclasses import dataclass

from wingq.captions import Caption

# `name「` at the start of a line opens a speaker turn; a bare `「` is a quoted word
_TURN_START = re.compile(r"^([^\s「」、。？！?!]+)「", re.MULTILINE)
# A sentence runs up to and including its end punctuation, or to the end of the text
_SENTENCE = re.compile(r"[^。？！?!]+[。？！?!]*|[。？！?!]+")


@dataclass(frozen=True)
class Sentence:
    text: str
    start: float  # start of the caption it came from, in seconds
    speaker: str | None = None  # from a `name「…」` label; None for narration


def split_sentences(captions: list[Caption]) -> list[Sentence]:
    return [
        Sentence(text, c.start, speaker)
        for c in captions
        for speaker, turn in _turns(c.text)
        for text in _split_turn(turn)
    ]


def _turns(text: str) -> list[tuple[str | None, str]]:
    """(speaker, text) per turn; text before the first label is narration."""
    starts = _real_turn_starts(text)
    turns: list[tuple[str | None, str]] = []
    if not starts or starts[0].start() > 0:
        turns.append((None, text[: starts[0].start()] if starts else text))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[m.end() : end].rstrip()
        turns.append((m.group(1), body.removesuffix("」")))
    return turns


def _real_turn_starts(text: str) -> list[re.Match]:
    """Label matches whose turn closes with 」, so a wrapped line like
    `ワインを「日本ワイン」といいます` is not mistaken for speaker `ワインを`."""
    candidates = list(_TURN_START.finditer(text))
    ends = [m.start() for m in candidates[1:]] + [len(text)]
    # Not strict: with no candidates, `ends` still holds len(text) and is dropped
    return [m for m, end in zip(candidates, ends, strict=False) if text[m.end() : end].rstrip().endswith("」")]


def _split_turn(turn: str) -> list[str]:
    joined = re.sub(r"\s*\n\s*", "", turn).strip()
    return [s.strip() for s in _SENTENCE.findall(joined) if s.strip()]
