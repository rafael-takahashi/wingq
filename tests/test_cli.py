import io

import pytest

from wingq.cli import (
    DEFAULT_MODELS,
    HIGHLIGHT,
    build_parser,
    format_picks,
    lesson_text,
    lesson_title,
    main,
    resolve_level,
    resolve_models,
    via,
)
from wingq.select import Candidate
from wingq.sentences import Sentence


def parse(*argv):
    return build_parser().parse_args(argv)


# parser


def test_a_command_is_required():
    with pytest.raises(SystemExit):
        parse()


def test_lesson_takes_a_url():
    args = parse("lesson", "https://youtu.be/6URuecMTWxU")
    assert (args.command, args.url) == ("lesson", "https://youtu.be/6URuecMTWxU")


def test_lesson_defaults_to_30_sentences_and_no_explicit_model():
    args = parse("lesson", "URL")
    assert (args.target, args.model, args.level) == (30, None, None)


def test_lesson_accepts_overrides():
    args = parse("lesson", "URL", "--model", "m", "--target", "10", "--level", "Beginner 2")
    assert (args.model, args.target, args.level) == ("m", 10, "Beginner 2")


def test_lesson_exports_to_lingq_unless_told_not_to():
    assert (parse("lesson", "URL").no_export, parse("lesson", "URL", "--no-export").no_export) == (False, True)


def test_vocab_defaults_to_japanese():
    assert parse("vocab").lang == "ja"


def test_setup_takes_no_arguments():
    assert parse("setup").command == "setup"


def test_models_takes_no_arguments():
    assert parse("models").command == "models"


# settings


def test_model_flag_wins_over_env():
    assert resolve_models("flag-model", {"GEMINI_MODEL": "env-model"}) == ["flag-model"]


def test_model_falls_back_to_env():
    assert resolve_models(None, {"GEMINI_MODEL": "env-model"}) == ["env-model"]


def test_default_is_a_list_of_flash_models_to_fall_back_through():
    assert resolve_models(None, {}) == list(DEFAULT_MODELS)
    assert DEFAULT_MODELS == ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash")


def test_first_model_answering_needs_no_mention():
    assert via(["a", "b"], used="a") == ""


def test_fallback_model_is_named_with_the_ones_skipped():
    assert via(["a", "b", "c"], used="c") == " via c (a, b unavailable)"


def test_level_flag_wins_over_known_word_count():
    assert resolve_level("Beginner 2", known_words=1850) == "Beginner 2"


def test_level_without_flag_describes_the_known_word_count():
    assert resolve_level(None, known_words=1850) == "knows 1,850 Japanese words"


# output


SENTENCE = Sentence("これがシャルドネです。", 125.0, "佐野さん")
PICK = Candidate(3, SENTENCE, ["シャルドネ"])
OTHER = Candidate(9, Sentence("袋をお願いします。", 300.0, None), ["袋"])


def test_output_is_just_the_picks():
    assert format_picks([PICK]).startswith("02:05")


def test_output_shows_timestamp_speaker_and_sentence():
    assert "02:05  佐野さん：これがシャルドネです。" in format_picks([PICK])


def test_output_is_one_line_per_pick_without_notes():
    assert format_picks([PICK, OTHER]) == "02:05  佐野さん：これがシャルドネです。\n\n05:00  袋をお願いします。"


def test_plain_output_has_no_escape_codes():
    assert "\x1b" not in format_picks([PICK])


def test_color_output_highlights_the_new_words_in_the_sentence():
    out = format_picks([PICK], color=True)
    assert f"{HIGHLIGHT}シャルドネ" in out and "これが" in out


def test_lesson_text_is_one_sentence_per_line_without_speakers():
    assert lesson_text([PICK, OTHER]) == "これがシャルドネです。\n袋をお願いします。"


def test_lesson_title_marks_the_video_title_as_wingq():
    # Distinct from the plain title a full import (e.g. the LingQ extension) would use
    assert lesson_title("An Inaka Day in a Vineyard") == "An Inaka Day in a Vineyard | wingq"


# setup


def test_setup_without_a_terminal_exits_with_a_hint(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))  # e.g. piped or run by a tool
    with pytest.raises(SystemExit) as e:
        main(["setup"])
    assert "interactive terminal" in str(e.value)
    assert not (tmp_path / "wingq" / ".env").exists()
