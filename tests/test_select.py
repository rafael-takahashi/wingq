import pytest

from wingq.select import Learner, RankedPick, build_prompt, find_candidates, select
from wingq.sentences import Sentence

# known: everything except 犬, 鳥, 魚
KNOWN = {"猫", "好き", "見る", "今日", "天気", "良い"}
SENTENCES = [
    Sentence("猫が好きです", 0.0),  # 0 unknown
    Sentence("犬が好きです", 5.0),  # 1 unknown: 犬
    Sentence("犬と鳥を見ました", 10.0, "私"),  # 2 unknown: 犬, 鳥
    Sentence("犬と鳥と魚", 15.0),  # 3 unknown
    Sentence("鳥を見ました", 20.0),  # 1 unknown: 鳥
]
LEARNER = Learner(level="Beginner 1", notes="likes cooking videos")


def ranker_returning(*ids):
    calls = []

    def ranker(prompt):
        calls.append(prompt)
        return [RankedPick(i, f"reason {i}") for i in ids]

    ranker.calls = calls
    return ranker


# find_candidates


def test_candidates_have_between_one_and_max_unknown_words():
    assert [c.id for c in find_candidates(SENTENCES, KNOWN, max_unknown=2)] == [1, 2, 4]


def test_candidates_respect_a_stricter_max_unknown():
    assert [c.id for c in find_candidates(SENTENCES, KNOWN, max_unknown=1)] == [1, 4]


def test_candidate_carries_its_sentence_and_unknown_words():
    c = find_candidates(SENTENCES, KNOWN)[1]
    assert c.sentence == SENTENCES[2]
    assert c.unknown == ["犬", "鳥"]


# build_prompt


@pytest.fixture
def prompt():
    return build_prompt(SENTENCES, find_candidates(SENTENCES, KNOWN), LEARNER, target=2)


def test_prompt_includes_full_transcript_for_context(prompt):
    # non-candidates too: the learner has watched the whole video
    for s in SENTENCES:
        assert s.text in prompt


def test_prompt_lists_candidate_ids_with_their_unknown_words(prompt):
    assert "[2]" in prompt and "犬、鳥" in prompt


def test_prompt_includes_speaker_labels(prompt):
    assert "私：犬と鳥を見ました" in prompt


def test_prompt_includes_learner_profile_and_target(prompt):
    assert "Beginner 1" in prompt
    assert "likes cooking videos" in prompt
    assert "2" in prompt


def test_prompt_asks_for_terse_glosses_instead_of_full_sentences(prompt):
    # The note is shown under the sentence in the terminal; "Teaches ..." prose is noise
    assert "歩く walk · 〜と conditional" in prompt
    assert "one-line reason" not in prompt


# select

CANDIDATES = find_candidates(SENTENCES, KNOWN)


def test_select_returns_ranked_picks_with_reasons():
    picks = select(SENTENCES, CANDIDATES, LEARNER, ranker_returning(4))
    assert [(p.candidate.id, p.reason) for p in picks] == [(4, "reason 4")]


def test_select_returns_picks_in_video_order():
    picks = select(SENTENCES, CANDIDATES, LEARNER, ranker_returning(4, 1, 2))
    assert [p.candidate.id for p in picks] == [1, 2, 4]


def test_select_ignores_ids_that_are_not_candidates():
    # 0 is fully known, 3 has too many unknowns, 99 doesn't exist
    picks = select(SENTENCES, CANDIDATES, LEARNER, ranker_returning(0, 3, 99, 1))
    assert [p.candidate.id for p in picks] == [1]


def test_select_keeps_duplicate_ids_once():
    picks = select(SENTENCES, CANDIDATES, LEARNER, ranker_returning(1, 1))
    assert [p.candidate.id for p in picks] == [1]


def test_select_keeps_the_highest_priority_picks_when_over_target():
    picks = select(SENTENCES, CANDIDATES, LEARNER, ranker_returning(4, 2, 1), target=2)
    assert [p.candidate.id for p in picks] == [2, 4]


def test_select_without_candidates_skips_the_ranker():
    ranker = ranker_returning()
    assert select([SENTENCES[0]], find_candidates([SENTENCES[0]], KNOWN), LEARNER, ranker) == []
    assert ranker.calls == []
