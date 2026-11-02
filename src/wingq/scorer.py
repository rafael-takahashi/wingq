"""Rank candidates without an LLM: a `select.Ranker` built on word frequency.

Common new words pay off most, and one new word per sentence is true i+1. Sentences
that can't stand alone are left out or pushed back, by rough rules: judging that
properly is what `gemini.GeminiRanker` is for.
"""

import math
import re
from collections.abc import Callable
from functools import cache

from wingq.select import Candidate
from wingq.tokenizer import Token, is_content, tokenize

MIN_LENGTH = 8  # shorter ones are mostly reactions and fragments
MAX_LENGTH = 70
LONG_LENGTH = 45
RARE_ZIPF = 2.5  # Zipf scale: 行く is 5.5, 水しぶき 2.6
MISSING_ZIPF = 3.5  # the list splits words differently from Sudachi: missing doesn't mean rare

EXTRA_WORD_PENALTY = 0.7
LEANING_PENALTY = 0.8
UNFINISHED_PENALTY = 0.8
LONG_PENALTY = 0.3

# Openings that lean on the previous sentence, or are speech filler
_LEANING = (
    "それ", "これ", "そこ", "ここ", "あれ", "あの", "その", "この",
    "そして", "でも", "だから", "なので", "しかし",
    "で、", "ま、", "え、", "あ、", "はい",
)  # fmt: skip
_FINISHED = re.compile(r"[。？！?!]$")


class FrequencyRanker:
    """`frequency` gives a word's Zipf frequency, or None if unlisted."""

    def __init__(self, frequency: Callable[[str], float | None]) -> None:
        self.frequency = frequency

    def __call__(self, candidates: list[Candidate]) -> list[int]:
        """Ids of the suitable candidates: best first, sentences teaching new words before repeats."""
        scored = [(score, c) for c in candidates if (score := self._score(c)) is not None]
        by_score = [c for _, c in sorted(scored, key=lambda pair: -pair[0])]  # stable: ties keep video order
        fresh: list[Candidate] = []
        repeats: list[Candidate] = []
        covered: set[str] = set()
        for c in by_score:
            (repeats if covered.intersection(c.unknown) else fresh).append(c)
            covered.update(c.unknown)
        return [c.id for c in fresh + repeats]

    def _score(self, c: Candidate) -> float | None:
        """Higher is better; None if the candidate shouldn't be studied at all."""
        text = c.sentence.text
        tokens = tokenize(text)
        if not MIN_LENGTH <= len(text) <= MAX_LENGTH or tokens[0].pos == "助詞":
            return None
        zipfs = []
        for word in c.unknown:
            token = next((t for t in tokens if t.lemma == word and is_content(t)), None)
            if token and token.pos_detail == "固有名詞":
                return None
            zipf = self._zipf(token, word)
            if zipf is None and len(word) == 1:
                return None
            if zipf is not None and zipf < RARE_ZIPF:
                return None
            zipfs.append(MISSING_ZIPF if zipf is None else zipf)
        score = sum(zipfs) / len(zipfs) - EXTRA_WORD_PENALTY * (len(zipfs) - 1)
        if text.startswith(_LEANING):
            score -= LEANING_PENALTY
        if not _FINISHED.search(text):
            score -= UNFINISHED_PENALTY
        if len(text) > LONG_LENGTH:
            score -= LONG_PENALTY
        return score

    def _zipf(self, token: Token | None, word: str) -> float | None:
        forms = (token.lemma, token.norm, token.surface) if token else (word,)
        return max((z for f in forms if (z := self.frequency(f)) is not None), default=None)


@cache
def zipf_lookup() -> Callable[[str], float | None]:
    """Zipf frequencies of Japanese words, from `wordfreq`'s data (bundled with it, no network)."""
    import wordfreq

    frequencies = wordfreq.get_frequency_dict("ja")

    def zipf(word: str) -> float | None:
        frequency = frequencies.get(word)
        return math.log10(frequency * 1e9) if frequency else None

    return zipf
