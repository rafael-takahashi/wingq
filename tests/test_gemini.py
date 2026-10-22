from types import SimpleNamespace

import pytest
from google.genai import errors

from wingq.gemini import GeminiRanker, RankerError, Ranking, http_options
from wingq.select import RankedPick


class FakeModels:
    def __init__(self, parsed):
        self.parsed = parsed
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        return SimpleNamespace(parsed=self.parsed, text="not json")


def fake_client(parsed):
    return SimpleNamespace(models=FakeModels(parsed))


RANKING = Ranking.model_validate({"picks": [{"id": 4, "reason": "teaches 着く"}, {"id": 1, "reason": "大事"}]})


def test_returns_picks_in_the_models_order():
    ranker = GeminiRanker(fake_client(RANKING), model="some-model")
    assert ranker("prompt") == [RankedPick(4, "teaches 着く"), RankedPick(1, "大事")]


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
    with pytest.raises(RankerError):
        GeminiRanker(fake_client(None), model="some-model")("prompt")


class OverloadedModels:
    def generate_content(self, **_):
        raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


def test_api_error_raises_with_a_hint_to_retry_or_switch_model():
    ranker = GeminiRanker(SimpleNamespace(models=OverloadedModels()), model="some-model")
    with pytest.raises(RankerError) as e:
        ranker("prompt")
    assert "some-model" in str(e.value) and "--model" in str(e.value) and "high demand" in str(e.value)


def test_client_retries_failed_requests_a_few_times():
    assert http_options().retry_options.attempts >= 3
