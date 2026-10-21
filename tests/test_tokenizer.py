from wingq.tokenizer import content_lemmas, tokenize


def test_tokenize_gives_dictionary_form_of_conjugated_verb():
    assert tokenize("見えました")[0].lemma == "見える"


def test_tokenize_keeps_surface_form():
    assert tokenize("見えました")[0].surface == "見え"


def test_content_lemmas_drop_particles_auxiliaries_and_punctuation():
    assert content_lemmas("猫が好きです。") == ["猫", "好き"]


def test_content_lemmas_normalize_conjugated_verbs():
    assert content_lemmas("友達と映画を見に行きました") == ["友達", "映画", "見る", "行く"]


def test_content_lemmas_drop_interjections():
    assert content_lemmas("えーと、スマホを買った") == ["スマホ", "買う"]


def test_content_lemmas_of_empty_text_is_empty():
    assert content_lemmas("") == []
