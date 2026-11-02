"""Pick the most useful i+1 sentences for a lesson.

Candidate filtering happens here; judging usefulness is delegated to a `Ranker`,
whose output is validated here. See `scorer.FrequencyRanker` and `gemini.GeminiRanker`.
"""

from collections.abc import Callable
from dataclasses import dataclass

from wingq.score import unknown_lemmas
from wingq.sentences import Sentence


@dataclass(frozen=True)
class Candidate:
    id: int  # index of the sentence in the transcript
    sentence: Sentence
    unknown: list[str]  # dictionary forms


# Takes the candidates, returns their ids in priority order (most useful first). A
# ranker may leave out candidates it finds unsuitable.
Ranker = Callable[[list[Candidate]], list[int]]


def find_candidates(sentences: list[Sentence], known: set[str], max_unknown: int = 2) -> list[Candidate]:
    """Sentences with 1..max_unknown unknown words."""
    candidates = []
    for i, s in enumerate(sentences):
        unknown = unknown_lemmas(s.text, known)
        if 1 <= len(unknown) <= max_unknown:
            candidates.append(Candidate(i, s, unknown))
    return candidates


def select(candidates: list[Candidate], ranker: Ranker, target: int = 30) -> list[Candidate]:
    """Up to `target` of the candidates, as ranked by `ranker`, in video order."""
    if not candidates:
        return []
    by_id = {c.id: c for c in candidates}
    picked: set[int] = set()
    for i in ranker(candidates):
        if i in by_id:
            picked.add(i)
        if len(picked) == target:
            break
    return [by_id[i] for i in sorted(picked)]
