"""LingQ API: fetch known words, export lessons."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

API = "https://www.lingq.com/api"
# The default Python-urllib User-Agent gets a 403
_USER_AGENT = "Mozilla/5.0 wingq"
# urllib has one limit, for connecting and for each read. Calls normally take seconds.
TIMEOUT = 60


class LingQError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects: urllib would forward the Authorization header to any host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib then raises the 3xx as an HTTPError


_open = urllib.request.build_opener(NoRedirect).open


def lingq_error(e: OSError) -> LingQError:
    """A one-line LingQError for a failed request."""
    if isinstance(e, urllib.error.HTTPError):
        if 300 <= e.code < 400:
            return LingQError(f"LingQ redirected to {e.headers.get('Location')}; not following it with your key")
        if e.code in (401, 403):
            return LingQError(f"LingQ rejected the request ({e.code}): check LINGQ_API_KEY in .env")
        return LingQError(f"LingQ answered {e.code} {e.reason} for {e.url}")
    # Failing to connect is a URLError; failing while reading is a plain OSError
    reason = e.reason if isinstance(e, urllib.error.URLError) else e
    if isinstance(reason, TimeoutError):
        return LingQError(f"no answer from LingQ in {TIMEOUT}s")
    return LingQError(f"can't reach LingQ: {reason}")


def build_request(url: str, key: str, form: dict | None = None) -> urllib.request.Request:
    """GET, or a form-encoded POST when `form` is given."""
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    return urllib.request.Request(url, data=data, headers={"Authorization": f"Token {key}", "User-Agent": _USER_AGENT})


def fetch_all(
    url: str,
    get_page: Callable[[str], dict],
    on_page: Callable[[int, int], None] | None = None,
) -> list:
    """Results from every page, following `next` links.

    `on_page(fetched, total)` is called after each page, for progress display.
    """
    results = []
    while url:
        page = get_page(url)
        results.extend(page["results"])
        if on_page:
            on_page(len(results), page.get("count", len(results)))
        url = page["next"]
    return results


def known_word_count(lang: str, get_page: Callable[[str], dict]) -> int:
    """How many known words LingQ has, from a one-word page: a cheap check for changes."""
    return get_page(f"{API}/v2/{lang}/known-words/?page_size=1")["count"]


def known_words_from(results: list[dict]) -> list[str]:
    return sorted({r["word"] for r in results})


def http_get_page(key: str) -> Callable[[str], dict]:
    def get_page(url: str) -> dict:
        try:
            with _open(build_request(url, key), timeout=TIMEOUT) as resp:
                page = json.load(resp)
        except OSError as e:
            raise lingq_error(e) from e
        time.sleep(0.2)  # be polite to the API
        return page

    return get_page


def http_post_form(key: str) -> Callable[[str, dict], dict]:
    def post(url: str, form: dict) -> dict:
        try:
            with _open(build_request(url, key, form), timeout=TIMEOUT) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            raise lingq_error(e) from e
        except OSError as e:
            raise LingQError(f"{lingq_error(e)}. It may have gone through: check LingQ before rerunning") from e

    return post


COURSE = "wingq"


def lesson_form(title: str, text: str, course: int) -> dict:
    return {"title": title, "text": text, "collection": course, "status": "private", "save": "true"}


def export_lesson(
    title: str,
    text: str,
    lang: str,
    get_page: Callable[[str], dict],
    post: Callable[[str, dict], dict],
) -> int:
    """Import a private lesson into the COURSE course, creating it if needed. Returns the lesson id."""
    courses = fetch_all(f"{API}/v3/{lang}/collections/my/", get_page)
    course = next((c["id"] for c in courses if c["title"] == COURSE), None)
    if course is None:
        course = post(f"{API}/v3/{lang}/collections/", {"title": COURSE})["id"]
    return post(f"{API}/v3/{lang}/lessons/import/", lesson_form(title, text, course))["id"]


def lesson_url(lang: str, lesson_id: int) -> str:
    return f"https://www.lingq.com/learn/{lang}/web/reader/{lesson_id}"
