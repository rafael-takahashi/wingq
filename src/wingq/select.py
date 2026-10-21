"""Pick the most useful i+1 sentences for a lesson.

Candidate filtering is deterministic; judging usefulness is delegated to a
`Ranker` (an LLM adapter), whose output is validated here.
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


@dataclass(frozen=True)
class RankedPick:
    id: int
    reason: str


@dataclass(frozen=True)
class Pick:
    candidate: Candidate
    reason: str


@dataclass(frozen=True)
class Learner:
    level: str  # e.g. "knows 1,850 Japanese words" or "Beginner 1"
    notes: str = ""  # free-form: interests, goals, known weak spots


# Takes the prompt, returns picks in priority order (most useful first)
Ranker = Callable[[str], list[RankedPick]]


def find_candidates(sentences: list[Sentence], known: set[str], max_unknown: int = 2) -> list[Candidate]:
    """Sentences with 1..max_unknown unknown words."""
    candidates = []
    for i, s in enumerate(sentences):
        unknown = unknown_lemmas(s.text, known)
        if 1 <= len(unknown) <= max_unknown:
            candidates.append(Candidate(i, s, unknown))
    return candidates


def build_prompt(sentences: list[Sentence], candidates: list[Candidate], learner: Learner, target: int) -> str:
    transcript = "\n".join(f"[{i}] {_line(s)}" for i, s in enumerate(sentences))
    listed = "\n".join(f"[{c.id}] {_line(c.sentence)}  (unknown: {'、'.join(c.unknown)})" for c in candidates)
    return f"""\
You are helping a Japanese learner turn a YouTube video into a short study lesson.
They have already watched the whole video, so they know what it is about. They will
now study a handful of its sentences in LingQ instead of the full transcript, and
their time is limited.

Learner level: {learner.level}
Learner notes: {learner.notes or "none"}

Below is the full transcript for context, then the candidate sentences: the ones
containing only one or two words the learner does not know yet (listed per
sentence). Choose up to {target} candidates most worth studying. Good picks teach
words and grammar that come up often in everyday Japanese, use natural phrasing the
learner could reuse, and make sense on their own. Skip candidates whose unknown word
is a proper noun, a one-off technical term, or a mis-tokenized fragment, and skip
filler or greetings with little to learn.

Return the candidate ids in priority order, most useful first, each with a terse
English note of what the sentence teaches: each unknown word with a short gloss, then
the grammar point worth noticing if there is one, separated by " · ". No full
sentences, no "Teaches", at most about 10 words. For example:
  歩く walk · 〜と conditional
  冊 counter for books
  閉まる close (intransitive) · 〜たかったのですが unfulfilled wish

## Transcript
{transcript}

## Candidates
{listed}
"""


def _line(s: Sentence) -> str:
    return f"{s.speaker}：{s.text}" if s.speaker else s.text


def select(
    sentences: list[Sentence],
    candidates: list[Candidate],
    learner: Learner,
    ranker: Ranker,
    target: int = 30,
) -> list[Pick]:
    """Up to `target` of the candidates, as ranked by `ranker`, in video order."""
    if not candidates:
        return []
    by_id = {c.id: c for c in candidates}
    reasons: dict[int, str] = {}
    for r in ranker(build_prompt(sentences, candidates, learner, target)):
        if r.id in by_id and r.id not in reasons:
            reasons[r.id] = r.reason
        if len(reasons) == target:
            break
    return [Pick(by_id[i], reasons[i]) for i in sorted(reasons)]
