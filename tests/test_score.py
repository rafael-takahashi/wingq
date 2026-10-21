from wingq.score import is_i_plus_n, mark_unknown, unknown_lemmas


def test_fully_known_sentence_has_no_unknowns():
    assert unknown_lemmas("猫が好きです", {"猫", "好き"}) == []


def test_reports_the_unknown_word():
    assert unknown_lemmas("猫と犬が好きです", {"猫", "好き"}) == ["犬"]


def test_unknown_conjugated_word_is_reported_as_dictionary_form():
    assert unknown_lemmas("映画を見ました", {"映画"}) == ["見る"]


def test_repeated_unknown_is_reported_once():
    assert unknown_lemmas("犬と犬が好き", {"好き"}) == ["犬"]


def test_one_unknown_is_i_plus_one():
    assert is_i_plus_n("猫と犬が好きです", {"猫", "好き"})


def test_fully_known_sentence_is_not_i_plus_one():
    assert not is_i_plus_n("猫が好きです", {"猫", "好き"})


def test_too_many_unknowns_is_not_i_plus_n():
    assert not is_i_plus_n("猫と犬と鳥が好き", {"好き"}, n=2)


def test_unknowns_up_to_n_is_i_plus_n():
    assert is_i_plus_n("猫と犬が好き", {"好き"}, n=2)


def test_spelling_variant_of_known_word_is_known():
    assert unknown_lemmas("すてきなトンネル", {"素敵", "トンネル"}) == []


def test_unknown_word_is_reported_in_dictionary_form_not_normalized_form():
    assert unknown_lemmas("すてきなトンネル", {"トンネル"}) == ["すてき"]


# mark_unknown


def test_marks_a_conjugated_unknown_word_where_it_appears():
    assert mark_unknown("雨が降っていた", ["降る"]) == [("雨が", False), ("降っ", True), ("ていた", False)]


def test_marked_segments_rebuild_the_sentence():
    text = "全部で7冊出る予定です"
    assert "".join(seg for seg, _ in mark_unknown(text, ["冊"])) == text


def test_adjacent_unknown_tokens_merge_into_one_segment():
    assert mark_unknown("全部で7冊出る", ["7", "冊"]) == [("全部で", False), ("7冊", True), ("出る", False)]
