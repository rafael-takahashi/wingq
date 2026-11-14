import email.message
import io
import urllib.error
from urllib.parse import parse_qs

import pytest

from wingq import lingq
from wingq.lingq import (
    API,
    LingQError,
    NoRedirect,
    build_request,
    export_lesson,
    fetch_all,
    known_word_count,
    known_words_from,
    lesson_form,
    lesson_url,
    lingq_error,
)


def test_request_authenticates_with_token():
    assert build_request("https://x", "abc").get_header("Authorization") == "Token abc"


def test_request_does_not_use_pythons_default_user_agent():
    # LingQ answers 403 to the Python-urllib default
    ua = build_request("https://x", "abc").get_header("User-agent")
    assert ua and "Python-urllib" not in ua


def test_fetch_all_follows_next_links():
    pages = {
        "p1": {"results": [1, 2], "next": "p2"},
        "p2": {"results": [3], "next": None},
    }
    assert fetch_all("p1", pages.__getitem__) == [1, 2, 3]


def test_fetch_all_reports_progress_after_each_page():
    pages = {
        "p1": {"count": 3, "results": [1, 2], "next": "p2"},
        "p2": {"count": 3, "results": [3], "next": None},
    }
    seen = []
    fetch_all("p1", pages.__getitem__, on_page=lambda done, total: seen.append((done, total)))
    assert seen == [(2, 3), (3, 3)]


def test_known_word_count_is_the_total_lingq_reports():
    assert known_word_count("ja", lambda url: {"count": 1985, "next": "p2", "results": [{"word": "犬"}]}) == 1985


def test_known_word_count_asks_for_a_single_word():
    # Only the total matters, so the answer should be as small as possible
    urls = []
    known_word_count("ja", lambda url: urls.append(url) or {"count": 0, "next": None, "results": []})
    assert urls == [f"{lingq.API}/v2/ja/known-words/?page_size=1"]


def test_known_words_are_unique_and_sorted():
    results = [{"pk": 1, "word": "猫"}, {"pk": 2, "word": "犬"}, {"pk": 3, "word": "猫"}]
    assert known_words_from(results) == ["犬", "猫"]


# export


def test_request_with_form_data_is_an_authenticated_post():
    req = build_request("https://x", "abc", form={"title": "猫", "save": "true"})
    assert (req.get_method(), req.get_header("Authorization")) == ("POST", "Token abc")
    assert parse_qs(req.data.decode()) == {"title": ["猫"], "save": ["true"]}


def test_lesson_form_saves_a_private_lesson_in_the_course():
    assert lesson_form("タイトル", "一行目\n二行目", course=42) == {
        "title": "タイトル",
        "text": "一行目\n二行目",
        "collection": 42,
        "status": "private",
        "save": "true",
    }


class FakeLingQ:
    def __init__(self, courses):
        self.courses = courses
        self.posts = []

    def get_page(self, url):
        assert url == f"{API}/v3/ja/collections/my/"
        return {"results": self.courses, "next": None}

    def post(self, url, form):
        self.posts.append((url, form))
        return {"id": 7 if url.endswith("/collections/") else 99}


def test_export_puts_the_lesson_in_the_existing_wingq_course():
    lingq = FakeLingQ([{"id": 1, "title": "other"}, {"id": 5, "title": "wingq"}])
    export_lesson("t", "text", "ja", lingq.get_page, lingq.post)
    assert lingq.posts == [(f"{API}/v3/ja/lessons/import/", lesson_form("t", "text", course=5))]


def test_export_creates_the_wingq_course_when_missing():
    lingq = FakeLingQ([{"id": 1, "title": "other"}])
    export_lesson("t", "text", "ja", lingq.get_page, lingq.post)
    assert lingq.posts == [
        (f"{API}/v3/ja/collections/", {"title": "wingq"}),
        (f"{API}/v3/ja/lessons/import/", lesson_form("t", "text", course=7)),
    ]


def test_export_returns_the_new_lesson_id():
    assert export_lesson("t", "text", "ja", FakeLingQ([]).get_page, FakeLingQ([]).post) == 99


def test_lesson_url_opens_the_reader():
    assert lesson_url("ja", 99) == "https://www.lingq.com/learn/ja/web/reader/99"


# errors


@pytest.mark.parametrize("code", [401, 403])
def test_rejected_key_points_to_lingq_api_key(code):
    error = lingq_error(urllib.error.HTTPError("https://x", code, "Forbidden", {}, None))
    assert isinstance(error, LingQError) and "LINGQ_API_KEY" in str(error)


def test_other_http_errors_mention_the_status():
    assert "500" in str(lingq_error(urllib.error.HTTPError("https://x", 500, "Server Error", {}, None)))


def test_network_errors_say_lingq_is_unreachable():
    assert "can't reach LingQ" in str(lingq_error(urllib.error.URLError("Name or service not known")))


def test_lingq_requests_refuse_redirects_so_the_key_stays_with_lingq():
    # urllib would copy the Authorization header to wherever a redirect points
    req = build_request(f"{API}/v2/ja/known-words/", "abc")
    assert NoRedirect().redirect_request(req, None, 302, "Found", {}, "http://elsewhere.example/") is None


def test_redirect_error_says_the_request_was_not_followed():
    redirect = urllib.error.HTTPError("https://x", 302, "Found", {"Location": "http://elsewhere.example/"}, None)
    error = lingq_error(redirect)
    assert "redirect" in str(error) and "elsewhere.example" in str(error)


# network failures: every call has a limit, and fails with one line


class FakeOpen:
    """Stands in for `lingq._open`: raises `error`, or answers with an empty page."""

    def __init__(self, error=None):
        self.error, self.timeouts = error, []

    def __call__(self, request, timeout=None):
        self.timeouts.append(timeout)
        if self.error:
            raise self.error
        return io.BytesIO(b'{"results": [], "next": null}')


def test_lingq_requests_have_a_time_limit(monkeypatch):
    # Regression: a dead connection would wait forever, like Gemini's ranking did for 100 minutes
    fake = FakeOpen()
    monkeypatch.setattr(lingq, "_open", fake)
    monkeypatch.setattr(lingq.time, "sleep", lambda _: None)
    lingq.http_get_page("key")("https://www.lingq.com/api/x")
    lingq.http_post_form("key")("https://www.lingq.com/api/x", {"a": "b"})
    assert fake.timeouts == [lingq.TIMEOUT] * 2 and lingq.TIMEOUT >= 30


@pytest.mark.parametrize("error", [TimeoutError("timed out"), urllib.error.URLError(TimeoutError("timed out"))])
def test_timeouts_say_lingq_did_not_answer(monkeypatch, error):
    # Regression: a timeout while reading isn't a URLError, so it escaped as a traceback
    monkeypatch.setattr(lingq, "_open", FakeOpen(error))
    with pytest.raises(lingq.LingQError) as e:
        lingq.http_get_page("key")("https://www.lingq.com/api/x")
    assert f"no answer from LingQ in {lingq.TIMEOUT}s" in str(e.value)


def test_a_reset_connection_says_lingq_is_unreachable(monkeypatch):
    # Regression: same traceback for a connection dropped while reading
    monkeypatch.setattr(lingq, "_open", FakeOpen(ConnectionResetError("Connection reset by peer")))
    with pytest.raises(lingq.LingQError) as e:
        lingq.http_get_page("key")("https://www.lingq.com/api/x")
    assert "can't reach LingQ" in str(e.value)


def test_a_post_cut_off_by_the_network_warns_it_may_have_gone_through(monkeypatch):
    # LingQ may have created the lesson before the connection died
    monkeypatch.setattr(lingq, "_open", FakeOpen(TimeoutError("timed out")))
    with pytest.raises(lingq.LingQError) as e:
        lingq.http_post_form("key")("https://www.lingq.com/api/x", {"a": "b"})
    assert "may have gone through" in str(e.value)


def test_a_rejected_post_does_not_warn_it_may_have_gone_through(monkeypatch):
    error = urllib.error.HTTPError("https://x", 403, "Forbidden", email.message.Message(), None)
    monkeypatch.setattr(lingq, "_open", FakeOpen(error))
    with pytest.raises(lingq.LingQError) as e:
        lingq.http_post_form("key")("https://www.lingq.com/api/x", {"a": "b"})
    assert "may have gone through" not in str(e.value)
