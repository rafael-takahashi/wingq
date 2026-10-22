from wingq.vocab import build_known_lemmas


def test_conjugated_known_word_counts_as_its_dictionary_form():
    assert "見える" in build_known_lemmas(["見えました"])


def test_non_japanese_known_words_are_ignored():
    assert build_known_lemmas(["the", "korean", "猫"]) == {"猫"}


def test_known_words_are_stored_in_normalized_form():
    assert build_known_lemmas(["ひとり"]) == {"一人"}
