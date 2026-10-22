"""Gemini adapter for the `Ranker` interface."""

from google.genai import errors, types
from pydantic import BaseModel


class Ranking(BaseModel):
    ids: list[int]  # candidate ids, most useful first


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

    def __call__(self, prompt: str) -> list[int]:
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
        return response.parsed.ids
