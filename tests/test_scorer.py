from wingq.scorer import FrequencyRanker, zipf_lookup
from wingq.select import Candidate
from wingq.sentences import Sentence

FREQUENCY = {"犬": 5.0, "鳥": 4.0, "魚": 3.0, "水しぶき": 2.0}.get


def candidate(id, text, *unknown):
    return Candidate(id, Sentence(text, float(id)), list(unknown))


def rank(*candidates):
    return FrequencyRanker(FREQUENCY)(list(candidates))


# what gets left out


def test_a_proper_noun_is_left_out():
    assert rank(candidate(0, "今私は岐阜県に来ました。", "岐阜県")) == []


def test_a_very_rare_word_is_left_out():
    assert rank(candidate(0, "水しぶきがとても綺麗です。", "水しぶき")) == []


def test_a_word_missing_from_the_frequency_list_is_not_treated_as_rare():
    # The list splits words differently from Sudachi: 一人 is missing from it
    assert rank(candidate(0, "公園で一人で歩きました。", "一人")) == [0]


def test_a_one_letter_word_missing_from_the_list_is_a_fragment():
    assert rank(candidate(0, "公園で亀を見ました。", "亀")) == []


def test_a_very_short_sentence_is_left_out():
    assert rank(candidate(0, "犬だね。", "犬")) == []


def test_a_very_long_sentence_is_left_out():
    assert rank(candidate(0, "犬が" + "とても" * 30 + "好きです。", "犬")) == []


def test_a_sentence_opening_with_a_particle_is_left_out():
    # Cut off at the start, e.g. の滝までね、あと20分ぐらい。
    assert rank(candidate(0, "の犬までね、あと20分ぐらい。", "犬")) == []


# order


def test_more_common_new_words_come_first():
    assert rank(candidate(0, "公園で魚を見ました。", "魚"), candidate(1, "公園で犬を見ました。", "犬")) == [1, 0]


def test_one_new_word_beats_two_of_the_same_frequency():
    two = candidate(0, "公園で犬と鳥を見ました。", "犬", "鳥")
    one = candidate(1, "公園で鳥を見ました。", "鳥")
    assert rank(two, one) == [1, 0]


def test_a_sentence_leaning_on_the_previous_one_comes_later():
    leaning = candidate(0, "それで公園で鳥を見ました。", "鳥")
    standalone = candidate(1, "公園で鳥を見ました。", "鳥")
    assert rank(leaning, standalone) == [1, 0]


def test_a_sentence_without_end_punctuation_comes_later():
    unfinished = candidate(0, "公園で鳥を見ましたけど", "鳥")
    finished = candidate(1, "公園で鳥を見ました。", "鳥")
    assert rank(unfinished, finished) == [1, 0]


def test_a_long_sentence_comes_later():
    long = candidate(
        0, "昨日は友達と一緒に朝から公園まで歩いて行って、そこで本当に綺麗な鳥をたくさん見ることができました。", "鳥"
    )
    short = candidate(1, "公園で鳥を見ました。", "鳥")
    assert rank(long, short) == [1, 0]


def test_ties_keep_video_order():
    assert rank(candidate(0, "公園で犬を見ました。", "犬"), candidate(1, "公園で犬を見たいです。", "犬")) == [0, 1]


# coverage


def test_sentences_teaching_new_words_come_before_repeats():
    first = candidate(0, "公園で犬を見ました。", "犬")
    repeat = candidate(1, "公園で犬を見たいです。", "犬")
    other = candidate(2, "公園で魚を見ました。", "魚")
    assert rank(first, repeat, other) == [0, 2, 1]


# the real frequency list


def test_zipf_lookup_rates_common_words_above_rare_ones():
    lookup = zipf_lookup()
    assert lookup("行く") > lookup("水しぶき")


def test_zipf_lookup_has_nothing_for_unlisted_words():
    assert zipf_lookup()("ずんどこべろんちょ") is None
