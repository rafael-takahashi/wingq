from types import SimpleNamespace

import pytest
from google.genai import errors

from wingq.gemini import Corrections, GeminiCleaner, GeminiError, GeminiRanker, Ranking, http_options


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


def test_returns_ids_in_the_models_order():
    ranker = GeminiRanker(fake_client(RANKING), models=["some-model"])
    assert ranker("prompt") == [4, 1]


def test_sends_the_prompt_to_the_configured_model():
    client = fake_client(RANKING)
    GeminiRanker(client, models=["some-model"])("the prompt")
    call = client.models.calls[0]
    assert (call.model, call.contents) == ("some-model", "the prompt")


def test_requests_json_matching_the_ranking_schema():
    client = fake_client(RANKING)
    GeminiRanker(client, models=["some-model"])("prompt")
    config = client.models.calls[0].config
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Ranking


def test_unparseable_response_raises():
    with pytest.raises(GeminiError):
        GeminiRanker(fake_client(None), models=["some-model"])("prompt")


class OverloadedModels:
    def generate_content(self, **_):
        raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


def test_api_error_raises_with_a_hint_to_retry_or_switch_model():
    ranker = GeminiRanker(SimpleNamespace(models=OverloadedModels()), models=["some-model"])
    with pytest.raises(GeminiError) as e:
        ranker("prompt")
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
    ranker = GeminiRanker(client, models=["a", "b"])
    assert ranker("prompt") == [4, 1]
    assert (ranker.used_model, client.models.calls) == ("a", ["a"])


def test_overloaded_model_falls_back_to_the_next():
    ranker = GeminiRanker(SimpleNamespace(models=FailingFor({"a"}, unavailable(503))), models=["a", "b"])
    assert ranker("prompt") == [4, 1]
    assert ranker.used_model == "b"


def test_model_out_of_quota_falls_back_too():
    ranker = GeminiRanker(SimpleNamespace(models=FailingFor({"a"}, unavailable(429))), models=["a", "b"])
    ranker("prompt")
    assert ranker.used_model == "b"


def test_other_errors_do_not_fall_back():
    # e.g. a bad key or request: another model would fail the same way
    client = SimpleNamespace(models=FailingFor({"a"}, unavailable(400)))
    with pytest.raises(GeminiError):
        GeminiRanker(client, models=["a", "b"])("prompt")
    assert client.models.calls == ["a"]


def test_all_models_unavailable_raises_naming_them():
    client = SimpleNamespace(models=FailingFor({"a", "b"}, unavailable(503)))
    with pytest.raises(GeminiError) as e:
        GeminiRanker(client, models=["a", "b"])("prompt")
    assert "a" in str(e.value) and "b" in str(e.value)


def test_cleaner_falls_back_the_same_way():
    client = SimpleNamespace(models=FailingFor({"a"}, unavailable(503), parsed=CORRECTIONS))
    cleaner = GeminiCleaner(client, models=["a", "b"])
    assert cleaner("prompt") == {0: "山のてっぺんが見えます。"}
    assert cleaner.used_model == "b"


def test_lost_connection_raises_gemini_error():
    # Regression: a connection reset mid-request escaped as an httpx traceback
    import httpx

    client = SimpleNamespace(models=FailingFor({"a"}, httpx.ReadError("[Errno 104] Connection reset by peer")))
    with pytest.raises(GeminiError) as e:
        GeminiRanker(client, models=["a", "b"])("prompt")
    assert "can't reach Gemini" in str(e.value)
    assert client.models.calls == ["a"]  # another model is just as unreachable


# connecting: with broken IPv6, each address waited ~2 minutes for the system's limit


def test_gemini_requests_give_up_connecting_after_a_few_seconds():
    # Regression: cleanup hung for 10+ minutes in SYN-SENT to an IPv6 address
    client = http_options().httpx_client
    # the SDK passes timeout=None on every request, which would disable a client default
    request = client.build_request("POST", "https://generativelanguage.googleapis.com/x", timeout=None)
    assert 3 <= request.extensions["timeout"]["connect"] <= 10


def test_gemini_answers_may_take_as_long_as_they_need():
    client = http_options().httpx_client
    request = client.build_request("POST", "https://generativelanguage.googleapis.com/x", timeout=None)
    assert request.extensions["timeout"]["read"] is None
