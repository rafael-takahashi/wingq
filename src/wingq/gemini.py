"""Gemini adapter for the `Ranker` interface."""

from google.genai import types
from pydantic import BaseModel

from wingq.select import RankedPick


class _Pick(BaseModel):
    id: int
    reason: str


class Ranking(BaseModel):
    picks: list[_Pick]


class RankerError(Exception):
    pass


class GeminiRanker:
    """`client` is a `google.genai.Client`; tests pass a fake."""

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def __call__(self, prompt: str) -> list[RankedPick]:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=Ranking,
            ),
        )
        if not isinstance(response.parsed, Ranking):
            raise RankerError(f"unparseable ranking from {self.model}: {response.text!r:.200}")
        return [RankedPick(p.id, p.reason) for p in response.parsed.picks]
