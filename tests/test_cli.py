import io
import json

import pytest

from wingq.captions import Caption, Transcript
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


def test_lesson_ranks_with_gemini_by_default():
    assert parse("lesson", "URL").ranker == "gemini"


def test_lesson_can_rank_with_the_scorer():
    assert parse("lesson", "URL", "--ranker", "scorer").ranker == "scorer"


def test_lesson_updates_the_vocabulary_first_unless_told_not_to():
    assert (parse("lesson", "URL").no_refresh, parse("lesson", "URL", "--no-refresh").no_refresh) == (False, True)


def test_lesson_rejects_an_unknown_ranker():
    with pytest.raises(SystemExit):
        parse("lesson", "URL", "--ranker", "dice")


@pytest.mark.parametrize("flag", ["--notes", "--level"])
def test_flags_only_the_llm_reads_are_refused_with_the_scorer(flag, capsys, monkeypatch, tmp_path):
    # Silently ignoring them would look like they had an effect
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(SystemExit) as e:
        main(["lesson", "URL", "--ranker", "scorer", flag, "x"])
    assert "--ranker gemini" in str(e.value)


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


# the whole lesson command, over fakes

VIDEO_ID = "6URuecMTWxU"


@pytest.fixture
def home(monkeypatch, tmp_path):
    """Empty per-user dirs holding a small vocabulary, a fake LingQ with the same
    vocabulary, and no Gemini key."""
    for name in ("CONFIG", "DATA", "CACHE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("LINGQ_API_KEY", "fake")
    data = tmp_path / "DATA" / "wingq"
    data.mkdir(parents=True)
    (data / "known_words.json").write_text(json.dumps(["公園", "見る"], ensure_ascii=False))
    lingq_knows(monkeypatch, ["公園", "見る"])
    monkeypatch.setattr("wingq.cli._get_json", lambda url: {"title": "A video"})
    return tmp_path


def lingq_knows(monkeypatch, words):
    """A fake LingQ with these known words; returns the URLs asked for."""
    asked = []
    page = {"results": [{"word": w} for w in words], "count": len(words), "next": None}
    monkeypatch.setattr("wingq.lingq.http_get_page", lambda key: lambda url: asked.append(url) or page)
    return asked


def lingq_fails(monkeypatch):
    from wingq.lingq import LingQError

    def get_page(url):
        raise LingQError("can't reach LingQ: ConnectionRefusedError")

    monkeypatch.setattr("wingq.lingq.http_get_page", lambda key: get_page)


def saved_vocabulary(home):
    return json.loads((home / "DATA" / "wingq" / "known_words.json").read_text())


def fetching(monkeypatch, is_generated):
    captions = [Caption("公園で犬を見ました。", 1.0, 2.0)]
    monkeypatch.setattr("wingq.captions.fetch_transcript", lambda url: Transcript(VIDEO_ID, captions, is_generated))


def test_manual_captions_with_the_scorer_need_no_gemini_key(home, monkeypatch, capsys):
    fetching(monkeypatch, is_generated=False)
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" in capsys.readouterr().out


def test_auto_generated_captions_still_need_a_gemini_key(home, monkeypatch):
    fetching(monkeypatch, is_generated=True)
    with pytest.raises(SystemExit) as e:
        main(["lesson", VIDEO_ID, "--no-export"])
    assert "GEMINI_API_KEY" in str(e.value)


def test_ranking_by_default_needs_a_gemini_key(home, monkeypatch):
    fetching(monkeypatch, is_generated=False)
    with pytest.raises(SystemExit) as e:
        main(["lesson", VIDEO_ID, "--no-export"])
    assert "GEMINI_API_KEY" in str(e.value)


def test_ranking_with_gemini_needs_a_gemini_key(home, monkeypatch):
    fetching(monkeypatch, is_generated=False)
    with pytest.raises(SystemExit) as e:
        main(["lesson", VIDEO_ID, "--no-export", "--ranker", "gemini"])
    assert "GEMINI_API_KEY" in str(e.value)


# a transcript copied by the bookmarklet instead of a fetch


def copied(generated=False):
    return json.dumps(
        {"video_id": VIDEO_ID, "title": "尾道", "generated": generated, "captions": [["0:03", "公園で犬を見ました。"]]},
        ensure_ascii=False,
    )


def on_clipboard(monkeypatch, text):
    monkeypatch.setattr("wingq.clipboard.read_clipboard", lambda: text)


def no_fetching(monkeypatch):
    def fetch(url):
        raise AssertionError("should not fetch")

    monkeypatch.setattr("wingq.captions.fetch_transcript", fetch)


def test_lesson_without_a_url_uses_the_transcript_on_the_clipboard(home, monkeypatch, capsys):
    no_fetching(monkeypatch)
    on_clipboard(monkeypatch, copied())
    main(["lesson", "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" in capsys.readouterr().out


def test_a_copied_transcript_needs_no_request_for_the_title(home, monkeypatch):
    def get_json(url):
        raise AssertionError("should not ask YouTube")

    monkeypatch.setattr("wingq.cli._get_json", get_json)
    no_fetching(monkeypatch)
    on_clipboard(monkeypatch, copied())
    main(["lesson", "--no-export", "--ranker", "scorer"])


def test_a_copied_transcript_is_checkpointed(home, monkeypatch):
    no_fetching(monkeypatch)
    on_clipboard(monkeypatch, copied())
    main(["lesson", "--no-export", "--ranker", "scorer"])
    assert json.loads((home / "CACHE" / "wingq" / f"{VIDEO_ID}.json").read_text())["title"] == "尾道"


def test_a_copied_transcript_exports_under_its_own_title(home, monkeypatch):
    exported = []
    monkeypatch.setattr("wingq.cli._export", lambda title, text, env: exported.append(title))
    no_fetching(monkeypatch)
    on_clipboard(monkeypatch, copied())
    main(["lesson", "--ranker", "scorer"])
    assert exported == ["尾道 | wingq"]


def test_auto_generated_copied_captions_still_need_a_gemini_key(home, monkeypatch):
    on_clipboard(monkeypatch, copied(generated=True))
    with pytest.raises(SystemExit) as e:
        main(["lesson", "--no-export"])
    assert "GEMINI_API_KEY" in str(e.value)


def test_lesson_without_a_url_also_takes_a_url_from_the_clipboard(home, monkeypatch, capsys):
    fetching(monkeypatch, is_generated=False)
    on_clipboard(monkeypatch, f"https://youtu.be/{VIDEO_ID}\n")
    main(["lesson", "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" in capsys.readouterr().out


def test_a_transcript_passed_as_the_argument_is_recognized(home, monkeypatch, capsys):
    no_fetching(monkeypatch)
    main(["lesson", copied(), "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" in capsys.readouterr().out


def test_unusable_clipboard_text_is_not_echoed(home, monkeypatch):
    # Whatever was last copied could be private, and wingq must not print it
    on_clipboard(monkeypatch, "my private password")
    with pytest.raises(SystemExit) as e:
        main(["lesson", "--no-export"])
    assert "clipboard" in str(e.value)
    assert "password" not in str(e.value)


def test_an_empty_clipboard_says_so(home, monkeypatch):
    on_clipboard(monkeypatch, "")
    with pytest.raises(SystemExit) as e:
        main(["lesson", "--no-export"])
    assert "clipboard" in str(e.value)


def test_a_clipboard_failure_is_one_line(home, monkeypatch):
    from wingq.clipboard import ClipboardError

    def fails():
        raise ClipboardError("can't read the clipboard: wl-paste is not installed")

    monkeypatch.setattr("wingq.clipboard.read_clipboard", fails)
    with pytest.raises(SystemExit) as e:
        main(["lesson", "--no-export"])
    assert "wl-paste" in str(e.value)


# bookmarklet


def test_bookmarklet_opens_the_install_page_in_the_browser(home, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    main(["bookmarklet"])
    page = home / "CACHE" / "wingq" / "bookmarklet.html"
    assert opened == [page.as_uri()]
    assert "javascript:" in page.read_text()


def test_bookmarklet_says_where_the_page_is_when_no_browser_opens(home, monkeypatch, capsys):
    monkeypatch.setattr("webbrowser.open", lambda url: False)
    main(["bookmarklet"])
    assert "bookmarklet.html" in capsys.readouterr().out


# the vocabulary is updated before each lesson


def test_a_lesson_downloads_the_vocabulary_first(home, monkeypatch):
    fetching(monkeypatch, is_generated=False)
    lingq_knows(monkeypatch, ["公園", "犬", "見る"])
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert saved_vocabulary(home) == ["公園", "犬", "見る"]


def test_a_lesson_ranks_against_the_downloaded_vocabulary(home, monkeypatch, capsys):
    fetching(monkeypatch, is_generated=False)
    lingq_knows(monkeypatch, ["公園", "犬", "見る"])  # no new word left in the only sentence
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" not in capsys.readouterr().out


def test_no_refresh_uses_the_saved_vocabulary_without_asking_lingq(home, monkeypatch, capsys):
    def no_lingq(key):
        raise AssertionError("should not ask LingQ")

    monkeypatch.setattr("wingq.lingq.http_get_page", no_lingq)
    fetching(monkeypatch, is_generated=False)
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer", "--no-refresh"])
    assert "公園で犬を見ました。" in capsys.readouterr().out


def test_a_failed_vocabulary_download_falls_back_to_the_saved_one(home, monkeypatch, capsys):
    fetching(monkeypatch, is_generated=False)
    lingq_fails(monkeypatch)
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    out, err = capsys.readouterr()
    assert "公園で犬を見ました。" in out
    assert "saved vocabulary" in err
    assert saved_vocabulary(home) == ["公園", "見る"]


def test_a_failed_vocabulary_download_with_none_saved_stops_the_lesson(home, monkeypatch):
    (home / "DATA" / "wingq" / "known_words.json").unlink()
    fetching(monkeypatch, is_generated=False)
    lingq_fails(monkeypatch)
    with pytest.raises(SystemExit) as e:
        main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert "can't reach LingQ" in str(e.value)


def test_an_unchanged_vocabulary_is_not_downloaded_again(home, monkeypatch):
    fetching(monkeypatch, is_generated=False)
    asked = lingq_knows(monkeypatch, ["公園", "見る"])  # as many words as the saved list
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert len(asked) == 1
    assert "page_size=1" in asked[0]


def test_an_unreadable_saved_vocabulary_is_downloaded_again(home, monkeypatch):
    (home / "DATA" / "wingq" / "known_words.json").write_text("{broken")
    fetching(monkeypatch, is_generated=False)
    lingq_knows(monkeypatch, ["公園", "見る"])
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert saved_vocabulary(home) == ["公園", "見る"]


# captions are saved as soon as they are fetched, then again with the cleaned sentences


def saved_checkpoint(home):
    return json.loads((home / "CACHE" / "wingq" / f"{VIDEO_ID}.json").read_text())


def cleaning_works(monkeypatch):
    class Cleaner:
        used_model = None

        def __init__(self, client, models):
            pass

        def __call__(self, prompt):
            return {}

    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr("wingq.cli._gemini_client", lambda env: None)
    monkeypatch.setattr("wingq.gemini.GeminiCleaner", Cleaner)


def test_fetched_captions_are_saved_before_cleanup(home, monkeypatch):
    # Regression: a failed cleanup lost the fetched captions, so a rerun asked YouTube again
    fetching(monkeypatch, is_generated=True)
    with pytest.raises(SystemExit):  # cleanup fails: no Gemini key
        main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    saved = saved_checkpoint(home)
    assert saved["captions"] == [{"text": "公園で犬を見ました。", "start": 1.0, "duration": 2.0}]
    assert saved["sentences"] is None


def test_copied_captions_are_saved_before_cleanup(home, monkeypatch):
    on_clipboard(monkeypatch, copied(generated=True))
    with pytest.raises(SystemExit):
        main(["lesson", "--no-export", "--ranker", "scorer"])
    assert saved_checkpoint(home)["captions"]


def test_a_rerun_after_a_failed_cleanup_only_cleans(home, monkeypatch, capsys):
    fetching(monkeypatch, is_generated=True)
    with pytest.raises(SystemExit):
        main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    no_fetching(monkeypatch)
    cleaning_works(monkeypatch)
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    assert "公園で犬を見ました。" in capsys.readouterr().out
    assert saved_checkpoint(home)["sentences"]


def test_the_cleaned_checkpoint_keeps_the_fetched_captions(home, monkeypatch):
    fetching(monkeypatch, is_generated=True)
    cleaning_works(monkeypatch)
    main(["lesson", VIDEO_ID, "--no-export", "--ranker", "scorer"])
    saved = saved_checkpoint(home)
    assert saved["captions"] and saved["sentences"]
