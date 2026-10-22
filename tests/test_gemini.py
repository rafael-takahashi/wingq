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
    ranker = GeminiRanker(fake_client(RANKING), model="some-model")
    assert ranker("prompt") == [4, 1]


def test_sends_the_prompt_to_the_configured_model():
    client = fake_client(RANKING)
    GeminiRanker(client, model="some-model")("the prompt")
    call = client.models.calls[0]
    assert (call.model, call.contents) == ("some-model", "the prompt")


def test_requests_json_matching_the_ranking_schema():
    client = fake_client(RANKING)
    GeminiRanker(client, model="some-model")("prompt")
    config = client.models.calls[0].config
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Ranking


def test_unparseable_response_raises():
    with pytest.raises(GeminiError):
        GeminiRanker(fake_client(None), model="some-model")("prompt")


class OverloadedModels:
    def generate_content(self, **_):
        raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


def test_api_error_raises_with_a_hint_to_retry_or_switch_model():
    ranker = GeminiRanker(SimpleNamespace(models=OverloadedModels()), model="some-model")
    with pytest.raises(GeminiError) as e:
        ranker("prompt")
    assert "some-model" in str(e.value) and "--model" in str(e.value) and "high demand" in str(e.value)


def test_client_retries_failed_requests_a_few_times():
    assert http_options().retry_options.attempts >= 3


# cleaner

CORRECTIONS = Corrections.model_validate({"lines": [{"id": 0, "text": "山のてっぺんが見えます。"}]})


def test_cleaner_returns_corrections_by_id():
    assert GeminiCleaner(fake_client(CORRECTIONS), model="some-model")("prompt") == {0: "山のてっぺんが見えます。"}


def test_cleaner_requests_json_matching_the_corrections_schema():
    client = fake_client(CORRECTIONS)
    GeminiCleaner(client, model="some-model")("prompt")
    assert client.models.calls[0].config.response_schema is Corrections


def test_cleaner_unparseable_response_raises():
    with pytest.raises(GeminiError):
        GeminiCleaner(fake_client(None), model="some-model")("prompt")
