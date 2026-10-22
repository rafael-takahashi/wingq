# Caption texts are real excerpts from video 6URuecMTWxU (manual captions)

from wingq.captions import Caption
from wingq.sentences import Sentence, split_sentences


def split(text, start=0.0):
    return split_sentences([Caption(text, start, 1.0)])


def texts(text):
    return [(s.speaker, s.text) for s in split(text)]


def test_caption_without_end_punctuation_is_one_sentence():
    assert split("みなさん、こんにちは", start=0.79) == [Sentence("みなさん、こんにちは", 0.79)]


def test_each_caption_ends_a_sentence():
    captions = [Caption("素敵なトンネルです", 77.45, 3.6), Caption("ツタがぶら下がっています", 81.08, 8.4)]
    assert split_sentences(captions) == [
        Sentence("素敵なトンネルです", 77.45),
        Sentence("ツタがぶら下がっています", 81.08),
    ]


def test_caption_ending_in_a_comma_continues_into_the_next():
    captions = [Caption("歩くと４分だったのですが、", 63.0, 3.0), Caption("この日は雨が降っていました", 66.0, 3.0)]
    assert split_sentences(captions) == [Sentence("歩くと４分だったのですが、この日は雨が降っていました", 63.0)]


def test_turn_continued_across_captions_keeps_its_speaker():
    captions = [Caption("私「大きくなっても、", 10.0, 2.0), Caption("房がちっちゃいんですか？」", 12.0, 2.0)]
    sentences = split_sentences(captions)
    assert [(s.speaker, s.text) for s in sentences] == [("私", "大きくなっても、房がちっちゃいんですか？")]


def test_wrapped_line_is_joined():
    assert texts("日本産のぶどうを100％使って、\n日本国内で作ったワインを「日本ワイン」といいます") == [
        (None, "日本産のぶどうを100％使って、日本国内で作ったワインを「日本ワイン」といいます")
    ]


def test_end_punctuation_is_kept():
    assert texts("ぜひチェックしてみてください！") == [(None, "ぜひチェックしてみてください！")]


def test_quoted_word_is_not_a_speaker():
    assert texts("「てっぺん」というのは、いちばん高い場所のことです") == [
        (None, "「てっぺん」というのは、いちばん高い場所のことです")
    ]


def test_speaker_label_is_extracted_and_quotes_dropped():
    assert texts("私「はい、ありがとうございます」") == [("私", "はい、ありがとうございます")]


def test_speaker_change_splits_sentences():
    assert texts("佐野さん「ここからメルロー」\n私「ここからメルロー」") == [
        ("佐野さん", "ここからメルロー"),
        ("私", "ここからメルロー"),
    ]


def test_sentences_within_a_turn_split_on_end_punctuation():
    assert texts("佐野さん「そう。これがね、傘の紙を入れるエプロンで」") == [
        ("佐野さん", "そう。"),
        ("佐野さん", "これがね、傘の紙を入れるエプロンで"),
    ]


def test_turn_wrapped_mid_phrase_is_joined():
    assert texts("私「大きくなっても\n房がちっちゃいんですか？」") == [("私", "大きくなっても房がちっちゃいんですか？")]


def test_space_before_line_break_is_dropped():
    assert texts("私「ずっとこれくらい？ \nへぇ、かわいいんですね」") == [
        ("私", "ずっとこれくらい？"),
        ("私", "へぇ、かわいいんですね"),
    ]


def test_full_dialogue_caption():
    text = (
        "お手伝いの方「おはようございます」\n"
        "私「おはようございます。よろしくお願いします。\n"
        "すいません、おじゃまします」\n"
        "お手伝いの方「いやいや、僕なんかもおじゃま者」"
    )
    assert texts(text) == [
        ("お手伝いの方", "おはようございます"),
        ("私", "おはようございます。"),
        ("私", "よろしくお願いします。"),
        ("私", "すいません、おじゃまします"),
        ("お手伝いの方", "いやいや、僕なんかもおじゃま者"),
    ]


def test_sentences_get_their_caption_start_time():
    assert {s.start for s in split("佐野さん「ここからメルロー」\n私「ここからメルロー」", start=12.5)} == {12.5}


def test_blank_captions_are_skipped():
    assert split_sentences([Caption(" \n", 0.0, 1.0)]) == []
