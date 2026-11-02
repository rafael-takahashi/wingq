from wingq.select import find_candidates, select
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


def ranker_returning(*ids):
    calls = []

    def ranker(candidates):
        calls.append(candidates)
        return list(ids)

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


# select

CANDIDATES = find_candidates(SENTENCES, KNOWN)


def test_select_returns_the_ranked_candidates():
    picks = select(CANDIDATES, ranker_returning(4))
    assert picks == [CANDIDATES[2]]


def test_select_returns_picks_in_video_order():
    picks = select(CANDIDATES, ranker_returning(4, 1, 2))
    assert [c.id for c in picks] == [1, 2, 4]


def test_select_ignores_ids_that_are_not_candidates():
    # 0 is fully known, 3 has too many unknowns, 99 doesn't exist
    picks = select(CANDIDATES, ranker_returning(0, 3, 99, 1))
    assert [c.id for c in picks] == [1]


def test_select_keeps_duplicate_ids_once():
    picks = select(CANDIDATES, ranker_returning(1, 1))
    assert [c.id for c in picks] == [1]


def test_select_keeps_the_highest_priority_picks_when_over_target():
    picks = select(CANDIDATES, ranker_returning(4, 2, 1), target=2)
    assert [c.id for c in picks] == [2, 4]


def test_select_hands_the_ranker_the_candidates():
    ranker = ranker_returning(1)
    select(CANDIDATES, ranker)
    assert ranker.calls == [CANDIDATES]


def test_select_without_candidates_skips_the_ranker():
    ranker = ranker_returning()
    assert select(find_candidates([SENTENCES[0]], KNOWN), ranker) == []
    assert ranker.calls == []
