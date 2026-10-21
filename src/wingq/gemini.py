"""Gemini adapter for the `Ranker` interface."""

from google.genai import errors, types
from pydantic import BaseModel

from wingq.select import RankedPick


class _Pick(BaseModel):
    id: int
    reason: str


class Ranking(BaseModel):
    picks: list[_Pick]


class RankerError(Exception):
    pass


def http_options() -> types.HttpOptions:
    """Retry overloads and rate limits with exponential backoff (the SDK never retries by default)."""
    return types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=5))


class GeminiRanker:
    """`client` is a `google.genai.Client`; tests pass a fake."""

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def __call__(self, prompt: str) -> list[RankedPick]:
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=Ranking,
                ),
            )
        except errors.APIError as e:
            raise RankerError(f"{self.model} failed: {e}. Try again later or pass --model (see `wingq models`)") from e
        if not isinstance(response.parsed, Ranking):
            raise RankerError(f"unparseable ranking from {self.model}: {response.text!r:.200}")
        return [RankedPick(p.id, p.reason) for p in response.parsed.picks]
