"""LingQ API: fetch known words and LingQs (cards)."""

import json
import time
import urllib.request
from collections.abc import Callable

API = "https://www.lingq.com/api"
# The default Python-urllib User-Agent gets a 403
_USER_AGENT = "Mozilla/5.0 wing-q"


def build_request(url: str, key: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"Authorization": f"Token {key}", "User-Agent": _USER_AGENT})


def fetch_all(url: str, get_page: Callable[[str], dict]) -> list:
    """Results from every page, following `next` links."""
    results = []
    while url:
        page = get_page(url)
        results.extend(page["results"])
        url = page["next"]
    return results


def known_words_from(results: list[dict]) -> list[str]:
    return sorted({r["word"] for r in results})


def lingqs_from(cards: list[dict]) -> list[dict]:
    return [
        {
            "term": c["term"],
            "status": c["status"],
            "hint": c["hints"][0]["text"] if c.get("hints") else None,
            "fragment": c.get("fragment"),
        }
        for c in cards
    ]


def http_get_page(key: str) -> Callable[[str], dict]:
    def get_page(url: str) -> dict:
        with urllib.request.urlopen(build_request(url, key)) as resp:
            page = json.load(resp)
        time.sleep(0.2)  # be polite to the API
        return page

    return get_page
