"""The `wingq` command."""

import argparse
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from wingq.select import Pick

DEFAULT_LEVEL = "Beginner 1"

# Editable install: src/wingq/cli.py -> repo root, where .env and data/ live
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wingq", description="Curated LingQ lessons from Japanese YouTube videos.")
    commands = parser.add_subparsers(dest="command", required=True)

    vocab = commands.add_parser("vocab", help="download known words and LingQs into data/")
    vocab.add_argument("--lang", default="ja")

    commands.add_parser("models", help="list Gemini models available to your key")

    lesson = commands.add_parser("lesson", help="pick the most useful sentences from a video")
    lesson.add_argument("url")
    lesson.add_argument("--model", help="Gemini model (default: GEMINI_MODEL)")
    lesson.add_argument("--target", type=int, default=30, help="max sentences to pick")
    lesson.add_argument("--level", help=f"learner level (default: WINGQ_LEVEL or {DEFAULT_LEVEL!r})")
    lesson.add_argument("--notes", default="", help="free-form notes about you for the LLM")
    return parser


def resolve_model(flag: str | None, env: Mapping[str, str]) -> str:
    """--model, else GEMINI_MODEL; exits with a hint when neither is set."""
    model = flag or env.get("GEMINI_MODEL")
    if not model:
        sys.exit("no Gemini model: pass --model or set GEMINI_MODEL in .env (see `wingq models`)")
    return model


def resolve_level(flag: str | None, env: Mapping[str, str]) -> str:
    """--level, else WINGQ_LEVEL, else DEFAULT_LEVEL."""
    return flag or env.get("WINGQ_LEVEL") or DEFAULT_LEVEL


def format_picks(picks: list[Pick], total: int) -> str:
    lines = [f"{total} sentences -> {len(picks)} picks"]
    for p in picks:
        s = p.candidate.sentence
        m, sec = divmod(int(s.start), 60)
        who = f"{s.speaker}：" if s.speaker else ""
        lines += ["", f"{m:02}:{sec:02}  {who}{s.text}", f"       new: {'、'.join(p.candidate.unknown)} | {p.reason}"]
    return "\n".join(lines)


def _require(env: Mapping[str, str], name: str) -> str:
    if not env.get(name):
        sys.exit(f"{name} is not set: add it to {ROOT / '.env'} (see .env.example)")
    return env[name]


def _vocab(args, env):
    from wingq import lingq

    get_page = lingq.http_get_page(_require(env, "LINGQ_API_KEY"))
    DATA.mkdir(exist_ok=True)
    known = lingq.known_words_from(
        lingq.fetch_all(f"{lingq.API}/v2/{args.lang}/known-words/?page_size=200", get_page)
    )
    cards = lingq.lingqs_from(lingq.fetch_all(f"{lingq.API}/v3/{args.lang}/cards/?page_size=200", get_page))
    (DATA / "known_words.json").write_text(json.dumps(known, ensure_ascii=False, indent=1))
    (DATA / "lingqs.json").write_text(json.dumps(cards, ensure_ascii=False, indent=1))
    print(f"saved {len(known)} known words, {len(cards)} lingqs to {DATA}")


def _gemini_client(env):
    from google import genai

    return genai.Client(api_key=_require(env, "GEMINI_API_KEY"))


def _models(args, env):
    client = _gemini_client(env)  # keep a reference: the pager needs the client open while iterating
    for m in client.models.list():
        if "generateContent" in (m.supported_actions or []):
            print(m.name.removeprefix("models/"))


def _lesson(args, env):
    from wingq.captions import fetch_transcript
    from wingq.gemini import GeminiRanker
    from wingq.select import Learner, select
    from wingq.sentences import split_sentences
    from wingq.vocab import build_known_lemmas

    model = resolve_model(args.model, env)
    try:
        known = build_known_lemmas(
            json.loads((DATA / "known_words.json").read_text()),
            json.loads((DATA / "lingqs.json").read_text()),
        )
    except FileNotFoundError:
        sys.exit("no vocabulary yet: run `wingq vocab` first")
    sentences = split_sentences(fetch_transcript(args.url).captions)
    learner = Learner(resolve_level(args.level, env), args.notes)
    picks = select(sentences, known, learner, GeminiRanker(_gemini_client(env), model), target=args.target)
    print(format_picks(picks, len(sentences)))


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    args = build_parser().parse_args(argv)
    load_dotenv(ROOT / ".env")
    {"vocab": _vocab, "models": _models, "lesson": _lesson}[args.command](args, os.environ)
