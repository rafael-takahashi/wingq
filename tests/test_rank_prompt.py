import pytest

from wingq.rank_prompt import Learner, build_prompt
from wingq.select import find_candidates
from wingq.sentences import Sentence

KNOWN = {"猫", "好き", "見る", "今日", "天気", "良い"}
SENTENCES = [
    Sentence("猫が好きです", 0.0),  # 0 unknown
    Sentence("犬が好きです", 5.0),  # 1 unknown: 犬
    Sentence("犬と鳥を見ました", 10.0, "私"),  # 2 unknown: 犬, 鳥
    Sentence("犬と鳥と魚", 15.0),  # 3 unknown
    Sentence("鳥を見ました", 20.0),  # 1 unknown: 鳥
]
CANDIDATES = find_candidates(SENTENCES, KNOWN)
LEARNER = Learner(level="Beginner 1", notes="likes cooking videos")


@pytest.fixture
def prompt():
    return build_prompt(SENTENCES, CANDIDATES, LEARNER, target=2)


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


def test_prompt_asks_only_for_ranked_ids(prompt):
    # The lesson is just the sentences; explanations would be unused tokens
    assert "Return only the candidate ids" in prompt
    assert "reason" not in prompt and "gloss" not in prompt
