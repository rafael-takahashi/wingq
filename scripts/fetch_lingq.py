"""Fetch known words and LingQs (cards) for a language from the LingQ API.

Usage: python3 scripts/fetch_lingq.py [lang]   (default: ja)
Writes data/known_words.json and data/lingqs.json.
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load_key():
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("LINGQ_API_KEY="):
            return line.split("=", 1)[1].strip()
    sys.exit("LINGQ_API_KEY missing from .env")


def fetch_all(url, key):
    results = []
    while url:
        # The default Python-urllib User-Agent gets a 403
        req = urllib.request.Request(
            url, headers={"Authorization": f"Token {key}", "User-Agent": "Mozilla/5.0 wing-q"}
        )
        with urllib.request.urlopen(req) as resp:
            page = json.load(resp)
        results.extend(page["results"])
        print(f"  {len(results)}/{page['count']}", end="\r")
        url = page["next"]
        time.sleep(0.2)  # be polite to the API
    print()
    return results


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "ja"
    key = load_key()
    DATA.mkdir(exist_ok=True)

    print("known words:")
    known = fetch_all(f"https://www.lingq.com/api/v2/{lang}/known-words/?page_size=200", key)
    words = sorted({k["word"] for k in known})
    (DATA / "known_words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))

    print("lingqs:")
    cards = fetch_all(f"https://www.lingq.com/api/v3/{lang}/cards/?page_size=200", key)
    lingqs = [
        {
            "term": c["term"],
            "status": c["status"],
            "hint": c["hints"][0]["text"] if c.get("hints") else None,
            "fragment": c.get("fragment"),
        }
        for c in cards
    ]
    (DATA / "lingqs.json").write_text(json.dumps(lingqs, ensure_ascii=False, indent=1))

    print(f"saved {len(words)} known words, {len(lingqs)} lingqs to {DATA}")


if __name__ == "__main__":
    main()
