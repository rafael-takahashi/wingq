"""Run the pipeline on a video and print the selected sentences.

Usage:
  .venv/bin/python scripts/lesson.py <youtube-url>                 # lists Gemini models
  .venv/bin/python scripts/lesson.py <youtube-url> --model <name> [--target 30]
Needs GEMINI_API_KEY in .env and data/ from scripts/fetch_lingq.py.
"""

import argparse
import json
import sys
from pathlib import Path

from google import genai

from wingq.captions import fetch_transcript
from wingq.gemini import GeminiRanker
from wingq.select import Learner, select
from wingq.sentences import split_sentences
from wingq.vocab import build_known_lemmas

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def env(name):
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip()
    sys.exit(f"{name} missing from .env")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--model")
    ap.add_argument("--target", type=int, default=30)
    ap.add_argument("--level", default="Beginner 1")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()

    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    if not args.model:
        print("pick one with --model:")
        for m in client.models.list():
            if "generateContent" in (m.supported_actions or []):
                print("  ", m.name.removeprefix("models/"))
        return

    transcript = fetch_transcript(args.url)
    sentences = split_sentences(transcript.captions)
    known = build_known_lemmas(
        json.loads((DATA / "known_words.json").read_text()),
        json.loads((DATA / "lingqs.json").read_text()),
    )
    picks = select(
        sentences,
        known,
        Learner(args.level, args.notes),
        GeminiRanker(client, args.model),
        target=args.target,
    )

    print(f"{len(sentences)} sentences -> {len(picks)} picks\n")
    for p in picks:
        s = p.candidate.sentence
        m, sec = divmod(int(s.start), 60)
        who = f"{s.speaker}：" if s.speaker else ""
        print(f"{m:02}:{sec:02}  {who}{s.text}")
        print(f"       new: {'、'.join(p.candidate.unknown)} | {p.reason}\n")


if __name__ == "__main__":
    main()
