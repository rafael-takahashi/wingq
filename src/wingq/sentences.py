"""Split captions into sentences: manual ones per caption, auto-generated ones across chunks."""

import re
from bisect import bisect_right
from dataclasses import dataclass

from wingq.captions import Caption

# `name「` at the start of a line opens a speaker turn; a bare `「` is a quoted word
_TURN_START = re.compile(r"^([^\s「」、。？！?!]+)「", re.MULTILINE)
# A sentence runs up to and including its end punctuation, or to the end of the text
_SENTENCE = re.compile(r"[^。？！?!]+[。？！?!]*|[。？！?!]+")
_END_PUNCTUATION = "。？！?!"
# ASR annotations such as [笑い] or [音楽]
_ANNOTATION = re.compile(r"\[[^\]]*\]")


@dataclass(frozen=True)
class Sentence:
    text: str
    start: float  # start of the caption it came from, in seconds
    speaker: str | None = None  # from a `name「…」` label; None for narration


def split_sentences(captions: list[Caption]) -> list[Sentence]:
    return [
        Sentence(text, c.start, speaker)
        for c in _join_continued(captions)
        for speaker, turn in _turns(c.text)
        for text in split_text(turn)
    ]


def _join_continued(captions: list[Caption]) -> list[Caption]:
    """Merge a caption ending in 、 with the next one: the sentence continues there.

    Joined with a line break, so wrapped-line and speaker handling apply as within
    one caption. The merged caption keeps the first one's start.
    """
    joined: list[Caption] = []
    for c in captions:
        if joined and joined[-1].text.rstrip().endswith("、"):
            prev = joined[-1]
            joined[-1] = Caption(f"{prev.text.rstrip()}\n{c.text}", prev.start, c.start + c.duration - prev.start)
        else:
            joined.append(c)
    return joined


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


def split_text(text: str) -> list[str]:
    """Sentences in `text`, split after end punctuation; line breaks are joined."""
    joined = re.sub(r"\s*\n\s*", "", text).strip()
    return [s.strip() for s in _SENTENCE.findall(joined) if s.strip()]


def segment_generated(captions: list[Caption]) -> list[Sentence]:
    """Sentences from auto-generated chunks, which split speech at arbitrary points.

    Chunks are joined and split at end punctuation; each sentence gets the start of
    the chunk it begins in. Annotations and stray punctuation-only chunks are dropped.
    """
    text = ""
    offsets: list[int] = []  # where each kept chunk begins in `text`
    times: list[float] = []
    for c in captions:
        chunk = re.sub(r"\s+", "", _ANNOTATION.sub("", c.text))
        if not chunk.strip(_END_PUNCTUATION) and (not text or text.endswith(tuple(_END_PUNCTUATION))):
            continue  # nothing to say, or a stray 。 after an already closed sentence
        offsets.append(len(text))
        times.append(c.start)
        text += chunk
    return [
        Sentence(m.group(), times[bisect_right(offsets, m.start()) - 1])
        for m in _SENTENCE.finditer(text)
        if m.group().strip(_END_PUNCTUATION)
    ]
