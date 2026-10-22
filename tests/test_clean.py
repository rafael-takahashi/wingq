# Sentences are real excerpts from the generated track of 6URuecMTWxU
from wingq.captions import Caption, Transcript
from wingq.clean import build_cleanup_prompt, clean, transcript_sentences
from wingq.sentences import Sentence

SENTENCES = [
    Sentence("山のてぺが雲の上から出ています。", 96.4),
    Sentence("いやいや僕なんかも邪魔物お手伝いの方がもう1人来ました。", 140.12),
    Sentence("はい。", 212.04),
]


def cleaner_returning(corrections):
    calls = []

    def cleaner(prompt):
        calls.append(prompt)
        return corrections

    cleaner.calls = calls
    return cleaner


def test_correction_replaces_the_sentence_and_keeps_its_time():
    cleaned = clean(SENTENCES, cleaner_returning({0: "山のてっぺんが雲の上から出ています。"}))
    assert cleaned[0] == Sentence("山のてっぺんが雲の上から出ています。", 96.4)


def test_correction_with_several_sentences_is_split():
    fixed = "いやいや、僕なんかもおじゃま者。お手伝いの方がもう1人来ました。"
    cleaned = clean(SENTENCES, cleaner_returning({1: fixed}))
    assert cleaned[1:3] == [
        Sentence("いやいや、僕なんかもおじゃま者。", 140.12),
        Sentence("お手伝いの方がもう1人来ました。", 140.12),
    ]


def test_missing_or_empty_correction_keeps_the_original():
    # The LLM must not be able to drop content silently
    assert clean(SENTENCES, cleaner_returning({2: " "})) == SENTENCES


def test_unknown_ids_are_ignored():
    assert clean(SENTENCES, cleaner_returning({99: "余計な文。"})) == SENTENCES


def test_prompt_numbers_every_sentence():
    prompt = build_cleanup_prompt(SENTENCES)
    assert "[0] 山のてぺが雲の上から出ています。" in prompt and "[2] はい。" in prompt


def test_nothing_to_clean_skips_the_cleaner():
    cleaner = cleaner_returning({})
    assert clean([], cleaner) == []
    assert cleaner.calls == []


# transcript_sentences


def test_manual_captions_are_split_without_the_cleaner():
    cleaner = cleaner_returning({})
    transcript = Transcript("vid", [Caption("素敵なトンネルです", 77.45, 3.6)], is_generated=False)
    assert transcript_sentences(transcript, cleaner) == [Sentence("素敵なトンネルです", 77.45)]
    assert cleaner.calls == []


def test_generated_captions_are_segmented_then_cleaned():
    chunks = [Caption("山のてぺが雲の上から", 96.4, 3.0), Caption("出ています。", 99.4, 3.0)]
    cleaner = cleaner_returning({0: "山のてっぺんが雲の上から出ています。"})
    transcript = Transcript("vid", chunks, is_generated=True)
    assert transcript_sentences(transcript, cleaner) == [Sentence("山のてっぺんが雲の上から出ています。", 96.4)]
