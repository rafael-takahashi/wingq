"""The `wingq` command."""

import argparse
import json
import os
import sys
from collections.abc import Mapping

from wingq.config import Paths, run_setup
from wingq.select import Candidate

DEFAULT_MODELS = ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash")
CHECKPOINT_MAX_AGE_DAYS = 30

HIGHLIGHT = "\x1b[1;33m"  # bold yellow
DIM = "\x1b[2m"
RESET = "\x1b[0m"

# Shown by `wingq setup`
KEY_HELP = {
    "LINGQ_API_KEY": "LingQ API key (https://www.lingq.com/accounts/apikey/)",
    "GEMINI_API_KEY": "Gemini API key (https://aistudio.google.com/apikey)",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wingq", description="Curated LingQ lessons from Japanese YouTube videos.")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("setup", help="save your LingQ and Gemini API keys")

    vocab = commands.add_parser("vocab", help="download your known words from LingQ")
    vocab.add_argument("--lang", default="ja")

    commands.add_parser("models", help="list Gemini models available to your key")

    commands.add_parser("bookmarklet", help="open a page to install the browser bookmark that copies transcripts")

    lesson = commands.add_parser("lesson", help="pick the most useful sentences from a video")
    lesson.add_argument("url", nargs="?", help="video URL (default: read a transcript or URL from the clipboard)")
    lesson.add_argument("--model", help=f"Gemini model (default: GEMINI_MODEL, else {', then '.join(DEFAULT_MODELS)})")
    lesson.add_argument("--target", type=int, default=30, help="max sentences to pick")
    lesson.add_argument(
        "--ranker",
        choices=("scorer", "gemini"),
        default="gemini",
        help="how to choose the sentences: by asking Gemini, or instantly by word frequency",
    )
    lesson.add_argument("--level", help="with --ranker gemini: learner level (default: your known-word count)")
    lesson.add_argument("--notes", default="", help="with --ranker gemini: free-form notes about you")
    lesson.add_argument("--no-export", action="store_true", help="only print the picks, don't create a LingQ lesson")
    lesson.add_argument(
        "--no-refresh", action="store_true", help="use the saved vocabulary instead of downloading it from LingQ first"
    )
    return parser


def resolve_models(flag: str | None, env: Mapping[str, str]) -> list[str]:
    """--model, else GEMINI_MODEL, else DEFAULT_MODELS to fall back through.

    A model you chose is used alone: no silent switch to another one.
    """
    chosen = flag or env.get("GEMINI_MODEL")
    return [chosen] if chosen else list(DEFAULT_MODELS)


def via(models: list[str], used: str) -> str:
    """How to report the model that answered: nothing if it was the first choice."""
    if used == models[0]:
        return ""
    skipped = models[: models.index(used)]
    return f" via {used} ({', '.join(skipped)} unavailable)"


def resolve_level(flag: str | None, known_words: int) -> str:
    """--level, else a description of the known vocabulary size."""
    return flag or f"knows {known_words:,} Japanese words"


def format_picks(picks: list[Candidate], color: bool = False) -> str:
    """Each pick as its timestamped sentence; ANSI colors if `color`."""
    from wingq.score import mark_unknown

    def paint(text: str, code: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    blocks = []
    for p in picks:
        s = p.sentence
        m, sec = divmod(int(s.start), 60)
        who = f"{s.speaker}：" if s.speaker else ""
        text = "".join(paint(seg, HIGHLIGHT) if new else seg for seg, new in mark_unknown(s.text, p.unknown))
        blocks.append(f"{paint(f'{m:02}:{sec:02}', DIM)}  {who}{text}")
    return "\n\n".join(blocks)


def lesson_title(video_title: str) -> str:
    """Suffixed so it doesn't clash with a full import of the same video."""
    return f"{video_title} | wingq"


def lesson_text(picks: list[Candidate]) -> str:
    """The LingQ lesson body: the picked sentences, one per line."""
    return "\n".join(p.sentence.text for p in picks)


def _require(env: Mapping[str, str], name: str) -> str:
    if not env.get(name):
        sys.exit(f"{name} is not set: run `wingq setup`")
    return env[name]


def _vocab(args, env):
    _download_vocab(args.lang, env)
    print(f"saved to {Paths.default().data}")


def _download_vocab(lang, env):
    """Download the known words from LingQ and save them."""
    from wingq import lingq

    get_page = lingq.http_get_page(_require(env, "LINGQ_API_KEY"))
    data = Paths.default().data
    data.mkdir(parents=True, exist_ok=True)
    with _step("Downloading known words") as step:
        known = lingq.known_words_from(
            lingq.fetch_all(f"{lingq.API}/v2/{lang}/known-words/?page_size=200", get_page, _page_progress(step))
        )
        step.done(f"{len(known):,} words")
    (data / "known_words.json").write_text(json.dumps(known, ensure_ascii=False, indent=1))


def _setup(args, env):
    import getpass

    from dotenv import load_dotenv

    def ask(key, has_current):
        hint = " [Enter keeps the saved one]" if has_current else ""
        while True:
            value = getpass.getpass(f"{KEY_HELP[key]}{hint}: ")  # not echoed
            if value.strip() or has_current:
                return value

    if not sys.stdin.isatty():
        sys.exit("wingq setup needs an interactive terminal to ask for your keys: run it in one")
    env_file = Paths.default().env_file
    run_setup(env_file, ask)
    print(f"saved to {env_file}")
    if input("Download your LingQ vocabulary now? [Y/n] ").strip().lower() in ("", "y", "yes"):
        load_dotenv(env_file, override=True)
        _vocab(argparse.Namespace(lang="ja"), os.environ)


def _gemini_client(env):
    from google import genai

    from wingq.gemini import http_options

    return genai.Client(api_key=_require(env, "GEMINI_API_KEY"), http_options=http_options())


def _models(args, env):
    client = _gemini_client(env)  # keep a reference: the pager needs the client open while iterating
    for m in client.models.list():
        if "generateContent" in (m.supported_actions or []):
            print(m.name.removeprefix("models/"))


def _bookmarklet(args, env):
    import webbrowser

    from wingq.bookmarklet import install_page

    cache = Paths.default().cache
    cache.mkdir(parents=True, exist_ok=True)
    page = cache / "bookmarklet.html"
    page.write_text(install_page(), encoding="utf-8")
    print(f"install page: {page}")
    if not webbrowser.open(page.as_uri()):
        print("couldn't open a browser: open that file in Firefox")


def _lesson(args, env):
    import time
    from dataclasses import replace

    from wingq import checkpoint
    from wingq.captions import looks_copied, parse_copied, parse_video_id
    from wingq.select import find_candidates, select
    from wingq.vocab import build_known_lemmas

    if args.ranker != "gemini" and (args.level or args.notes):
        sys.exit("--level and --notes only work with --ranker gemini")
    models = resolve_models(args.model, env)
    paths = Paths.default()
    if not args.no_refresh:
        _refresh_vocab(paths, env)
    try:
        known = build_known_lemmas(json.loads((paths.data / "known_words.json").read_text()))
    except FileNotFoundError:
        sys.exit("no vocabulary yet: run `wingq vocab` first")
    source = args.url or _from_clipboard()
    copied = parse_copied(source) if looks_copied(source) else None
    video_id = copied[0].video_id if copied else parse_video_id(source)
    checkpoint.prune(paths.cache, CHECKPOINT_MAX_AGE_DAYS, time.time())
    video = checkpoint.load(paths.cache, video_id)
    if video is None:
        transcript, title = copied or _fetch(source)
        video = checkpoint.Video(transcript.video_id, title, transcript.is_generated, transcript.captions)
        checkpoint.save(paths.cache, video)  # before cleanup, which can fail: never fetch twice
    if video.sentences is None:
        video = replace(video, sentences=_sentences(video, env, models))
        checkpoint.save(paths.cache, video)
    else:
        with _step("Using saved captions") as step:
            step.done(f"{len(video.sentences)} sentences")
    candidates = find_candidates(video.sentences, known)
    if args.ranker == "gemini":
        picks = _rank_with_gemini(args, env, models, video.sentences, candidates, len(known))
    else:
        from wingq.scorer import FrequencyRanker, zipf_lookup

        with _step(f"Ranking {len(candidates)} candidates") as step:
            picks = select(candidates, FrequencyRanker(zipf_lookup()), target=args.target)
            step.done(f"{len(picks)} picks")
    print()
    print(format_picks(picks, color=sys.stdout.isatty()))
    if picks and not args.no_export:
        _export(lesson_title(video.title), lesson_text(picks), env)
        checkpoint.delete(paths.cache, video.video_id)  # done: a rerun would only duplicate the lesson


def _refresh_vocab(paths, env):
    """Download the known words unless LingQ has as many as the saved list.

    If LingQ fails, go on with the saved ones, if any.
    """
    from wingq import lingq

    try:
        with _step("Checking known words") as step:
            count = lingq.known_word_count("ja", lingq.http_get_page(_require(env, "LINGQ_API_KEY")))
            unchanged = count == _saved_word_count(paths)
            step.done(f"{count:,}, unchanged" if unchanged else f"{count:,}")
        if not unchanged:
            _download_vocab("ja", env)
    except lingq.LingQError as e:
        if not (paths.data / "known_words.json").exists():
            raise
        print(f"wingq: {e}: using your saved vocabulary", file=sys.stderr)


def _saved_word_count(paths):
    try:
        return len(json.loads((paths.data / "known_words.json").read_text()))
    except OSError, ValueError, TypeError:
        return None


def _rank_with_gemini(args, env, models, sentences, candidates, known_words):
    from wingq.gemini import GeminiRanker
    from wingq.rank_prompt import Learner
    from wingq.select import select

    learner = Learner(resolve_level(args.level, known_words), args.notes)
    ranker = GeminiRanker(_gemini_client(env), models, sentences, learner, args.target)
    with _step(f"Ranking {len(candidates)} candidates with {models[0]}") as step:
        picks = select(candidates, ranker, target=args.target)
        used = via(models, ranker.used_model) if ranker.used_model else ""
        step.done(f"{len(picks)} picks{used}")
    return picks


def _from_clipboard():
    from wingq.captions import InvalidVideoUrl, looks_copied, parse_video_id
    from wingq.clipboard import read_clipboard

    text = read_clipboard().strip()
    if not looks_copied(text):
        try:
            parse_video_id(text)
        except InvalidVideoUrl:  # its message would print the clipboard, which could be private
            sys.exit("wingq: no transcript or video URL on the clipboard: click the wingq bookmark on the video")
    return text


def _fetch(url):
    from wingq.captions import fetch_transcript, video_title

    with _step("Fetching captions") as step:
        transcript = fetch_transcript(url)
        title = video_title(transcript.video_id, _get_json)
        step.done("auto-generated" if transcript.is_generated else "manual")
    return transcript, title


def _sentences(video, env, models):
    """Turn the captions into clean sentences (the slow part, checkpointed)."""
    from wingq.clean import transcript_sentences
    from wingq.gemini import GeminiCleaner

    transcript = video.transcript

    cleaner = GeminiCleaner(_gemini_client(env), models) if transcript.is_generated else None  # needs a key
    label = f"Cleaning auto-generated captions with {models[0]}" if transcript.is_generated else "Splitting sentences"
    with _step(label) as step:
        sentences = transcript_sentences(transcript, cleaner)
        used = via(models, cleaner.used_model) if cleaner and cleaner.used_model else ""
        step.done(f"{len(sentences)} sentences{used}")
    return sentences


def _step(label):
    import time

    from wingq.progress import Step

    return Step(label, sys.stderr, time.monotonic, live=sys.stderr.isatty())


def _page_progress(step):
    return lambda fetched, total: step.update(f"{fetched:,}/{total:,}")


def _get_json(url):
    import urllib.request

    from wingq.captions import CONNECT_TIMEOUT

    # urllib has one limit for connecting and reading; a title is small, so keep it short
    with urllib.request.urlopen(url, timeout=CONNECT_TIMEOUT) as resp:
        return json.load(resp)


def _export(title, text, env):
    from wingq import lingq

    key = _require(env, "LINGQ_API_KEY")
    print(file=sys.stderr)
    with _step("Exporting to LingQ") as step:
        try:
            lesson_id = lingq.export_lesson(title, text, "ja", lingq.http_get_page(key), lingq.http_post_form(key))
        except lingq.LingQError as e:
            sys.exit(f"wingq: export failed: {e}")
        step.done("done")
    print(f"LingQ lesson: {lingq.lesson_url('ja', lesson_id)}")


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    args = build_parser().parse_args(argv)
    load_dotenv(Paths.default().env_file)
    from wingq.captions import CaptionsError
    from wingq.clipboard import ClipboardError
    from wingq.gemini import GeminiError
    from wingq.lingq import LingQError

    try:
        handlers = {
            "setup": _setup,
            "vocab": _vocab,
            "models": _models,
            "bookmarklet": _bookmarklet,
            "lesson": _lesson,
        }
        handlers[args.command](args, os.environ)
    except (CaptionsError, ClipboardError, GeminiError, LingQError) as e:
        sys.exit(f"wingq: {e}")
