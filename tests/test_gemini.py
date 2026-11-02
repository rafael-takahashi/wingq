import socket
from types import SimpleNamespace

import httpx
import pytest
from google import genai
from google.genai import errors

from wingq.gemini import (
    ANSWER_TIMEOUT,
    NETWORK_ATTEMPTS,
    Corrections,
    GeminiCleaner,
    GeminiError,
    GeminiRanker,
    Ranking,
    http_options,
)
from wingq.rank_prompt import Learner, build_prompt
from wingq.select import Candidate
from wingq.sentences import Sentence


class FakeModels:
    def __init__(self, parsed):
        self.parsed = parsed
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        return SimpleNamespace(parsed=self.parsed, text="not json")


def fake_client(parsed):
    return SimpleNamespace(models=FakeModels(parsed))


RANKING = Ranking(ids=[4, 1])
SENTENCES = [Sentence("犬が好きです", 0.0)]
CANDIDATES = [Candidate(0, SENTENCES[0], ["犬"])]
LEARNER = Learner("Beginner 1")


def make_ranker(client, models, **options):
    return GeminiRanker(client, models, SENTENCES, LEARNER, target=2, **options)


def test_returns_ids_in_the_models_order():
    ranker = make_ranker(fake_client(RANKING), models=["some-model"])
    assert ranker(CANDIDATES) == [4, 1]


def test_sends_the_prompt_to_the_configured_model():
    client = fake_client(RANKING)
    make_ranker(client, models=["some-model"])(CANDIDATES)
    call = client.models.calls[0]
    assert (call.model, call.contents) == ("some-model", build_prompt(SENTENCES, CANDIDATES, LEARNER, 2))


def test_requests_json_matching_the_ranking_schema():
    client = fake_client(RANKING)
    make_ranker(client, models=["some-model"])(CANDIDATES)
    config = client.models.calls[0].config
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Ranking


def test_unparseable_response_raises():
    with pytest.raises(GeminiError):
        make_ranker(fake_client(None), models=["some-model"])(CANDIDATES)


class OverloadedModels:
    def generate_content(self, **_):
        raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


def test_api_error_raises_with_a_hint_to_retry_or_switch_model():
    ranker = make_ranker(SimpleNamespace(models=OverloadedModels()), models=["some-model"])
    with pytest.raises(GeminiError) as e:
        ranker(CANDIDATES)
    assert "some-model" in str(e.value) and "--model" in str(e.value) and "high demand" in str(e.value)


def test_client_retries_failed_requests_a_few_times():
    assert http_options().retry_options.attempts >= 3


# cleaner

CORRECTIONS = Corrections.model_validate({"lines": [{"id": 0, "text": "山のてっぺんが見えます。"}]})


def test_cleaner_returns_corrections_by_id():
    assert GeminiCleaner(fake_client(CORRECTIONS), models=["some-model"])("prompt") == {0: "山のてっぺんが見えます。"}


def test_cleaner_requests_json_matching_the_corrections_schema():
    client = fake_client(CORRECTIONS)
    GeminiCleaner(client, models=["some-model"])("prompt")
    assert client.models.calls[0].config.response_schema is Corrections


def test_cleaner_unparseable_response_raises():
    with pytest.raises(GeminiError):
        GeminiCleaner(fake_client(None), models=["some-model"])("prompt")


# fallback across models


def unavailable(code):
    status = {429: "RESOURCE_EXHAUSTED", 503: "UNAVAILABLE"}.get(code, "INVALID_ARGUMENT")
    error = errors.ServerError if code >= 500 else errors.ClientError
    return error(code, {"error": {"code": code, "message": "nope", "status": status}})


class FailingFor:
    """Raises `error` for the listed models, answers with `parsed` for the rest."""

    def __init__(self, failing, error, parsed=RANKING):
        self.failing, self.error, self.parsed = failing, error, parsed
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append(model)
        if model in self.failing:
            raise self.error
        return SimpleNamespace(parsed=self.parsed, text="")


def test_first_model_is_used_when_available():
    client = SimpleNamespace(models=FailingFor(set(), unavailable(503)))
    ranker = make_ranker(client, models=["a", "b"])
    assert ranker(CANDIDATES) == [4, 1]
    assert (ranker.used_model, client.models.calls) == ("a", ["a"])


def test_overloaded_model_falls_back_to_the_next():
    ranker = make_ranker(SimpleNamespace(models=FailingFor({"a"}, unavailable(503))), models=["a", "b"])
    assert ranker(CANDIDATES) == [4, 1]
    assert ranker.used_model == "b"


def test_model_out_of_quota_falls_back_too():
    ranker = make_ranker(SimpleNamespace(models=FailingFor({"a"}, unavailable(429))), models=["a", "b"])
    ranker(CANDIDATES)
    assert ranker.used_model == "b"


def test_other_errors_do_not_fall_back():
    # e.g. a bad key or request: another model would fail the same way
    client = SimpleNamespace(models=FailingFor({"a"}, unavailable(400)))
    with pytest.raises(GeminiError):
        make_ranker(client, models=["a", "b"])(CANDIDATES)
    assert client.models.calls == ["a"]


def test_all_models_unavailable_raises_naming_them():
    client = SimpleNamespace(models=FailingFor({"a", "b"}, unavailable(503)))
    with pytest.raises(GeminiError) as e:
        make_ranker(client, models=["a", "b"])(CANDIDATES)
    assert "a" in str(e.value) and "b" in str(e.value)


def test_cleaner_falls_back_the_same_way():
    client = SimpleNamespace(models=FailingFor({"a"}, unavailable(503), parsed=CORRECTIONS))
    cleaner = GeminiCleaner(client, models=["a", "b"])
    assert cleaner("prompt") == {0: "山のてっぺんが見えます。"}
    assert cleaner.used_model == "b"


def test_lost_connection_raises_gemini_error():
    # Regression: a connection reset mid-request escaped as an httpx traceback
    client = SimpleNamespace(models=FailingFor({"a"}, httpx.ReadError("[Errno 104] Connection reset by peer")))
    with pytest.raises(GeminiError) as e:
        make_ranker(client, models=["a", "b"], sleep=lambda _: None)(CANDIDATES)
    assert "can't reach Gemini" in str(e.value)
    assert set(client.models.calls) == {"a"}  # another model is just as unreachable


# connecting: with broken IPv6, each address waited ~2 minutes for the system's limit


def test_gemini_requests_give_up_connecting_after_a_few_seconds():
    # Regression: cleanup hung for 10+ minutes in SYN-SENT to an IPv6 address
    client = http_options().httpx_client
    # the SDK passes timeout=None on every request, which would disable a client default
    request = client.build_request("POST", "https://generativelanguage.googleapis.com/x", timeout=None)
    assert 3 <= request.extensions["timeout"]["connect"] <= 10


def test_gemini_answers_have_a_generous_limit():
    # Regression: ranking waited 100 minutes on a connection that never answered
    client = http_options().httpx_client
    request = client.build_request("POST", "https://generativelanguage.googleapis.com/x", timeout=None)
    assert request.extensions["timeout"]["read"] == ANSWER_TIMEOUT
    assert ANSWER_TIMEOUT >= 300  # the longest real answer so far took about 335s


def test_dead_connections_are_noticed_within_about_two_minutes():
    # Regression: without keepalive, a silently dead connection looks open forever
    options = http_options().httpx_client._transport._pool._socket_options
    assert (socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1) in options
    values = {name: value for level, name, value in options if level == socket.IPPROTO_TCP}
    detect = values[socket.TCP_KEEPIDLE] + values[socket.TCP_KEEPINTVL] * values[socket.TCP_KEEPCNT]
    assert detect <= 180


# network failures, through the real SDK with a fake network: its retries matter here

ANSWER = {"candidates": [{"content": {"parts": [{"text": '{"ids": [4, 1]}'}]}}]}


def ranker_over(outcomes, models):
    """A real SDK client whose requests get `outcomes` in turn: exceptions or JSON bodies."""
    requested = []

    def handle(request):
        requested.append(request.url.path.split("/")[-1].split(":")[0])
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(200, json=outcome)

    client = genai.Client(api_key="test", http_options=http_options(transport=httpx.MockTransport(handle)))
    ranker = make_ranker(client, models, sleep=lambda _: None)
    ranker.requested = requested
    return ranker


def test_a_dropped_connection_is_retried():
    # Regression: the SDK doesn't retry a reset, so one network blip ended the whole run
    ranker = ranker_over([httpx.ReadError("Connection reset by peer"), ANSWER], ["a", "b"])
    assert ranker(CANDIDATES) == [4, 1]
    assert ranker.requested == ["a", "a"]


def test_a_connection_that_keeps_dropping_gives_up():
    ranker = ranker_over([httpx.ReadError("reset") for _ in range(10)], ["a", "b"])
    with pytest.raises(GeminiError) as e:
        ranker(CANDIDATES)
    assert "can't reach Gemini" in str(e.value)
    assert ranker.requested == ["a"] * NETWORK_ATTEMPTS


def test_a_model_that_gives_no_answer_falls_back_without_retrying():
    # The SDK would retry a timeout 5 times: 50 minutes per model
    ranker = ranker_over([httpx.ReadTimeout("timed out"), ANSWER], ["a", "b"])
    assert ranker(CANDIDATES) == [4, 1]
    assert (ranker.requested, ranker.used_model) == (["a", "b"], "b")


def test_every_model_giving_no_answer_raises_naming_them():
    ranker = ranker_over([httpx.ReadTimeout("timed out") for _ in range(2)], ["a", "b"])
    with pytest.raises(GeminiError) as e:
        ranker(CANDIDATES)
    assert "a gave no answer" in str(e.value) and "b gave no answer" in str(e.value)
