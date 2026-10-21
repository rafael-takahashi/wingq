from wingq.vocab import build_known_lemmas


def test_conjugated_known_word_counts_as_its_dictionary_form():
    assert "見える" in build_known_lemmas(["見えました"], [])


def test_learned_lingq_counts_as_known():
    assert build_known_lemmas([], [{"term": "風", "status": 3}]) == {"風"}


def test_lingqs_below_learned_are_not_known():
    lingqs = [{"term": t, "status": s} for t, s in [("猫", 0), ("犬", 1), ("鳥", 2)]]
    assert build_known_lemmas([], lingqs) == set()


def test_non_japanese_known_words_are_ignored():
    assert build_known_lemmas(["the", "korean", "猫"], []) == {"猫"}


def test_known_words_are_stored_in_normalized_form():
    assert build_known_lemmas(["ひとり"], []) == {"一人"}
