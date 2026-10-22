"""Gemini adapters for the `Ranker` and `Cleaner` interfaces."""

from google.genai import errors, types
from pydantic import BaseModel


class Ranking(BaseModel):
    ids: list[int]  # candidate ids, most useful first


class _Line(BaseModel):
    id: int
    text: str


class Corrections(BaseModel):
    lines: list[_Line]  # only the changed sentences


class GeminiError(Exception):
    pass


def http_options() -> types.HttpOptions:
    """Retry overloads and rate limits with exponential backoff (the SDK never retries by default)."""
    return types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=5))


def _generate[T: BaseModel](client, model: str, prompt: str, schema: type[T]) -> T:
    """Ask `model` for JSON matching `schema`; GeminiError on API errors or a bad response."""
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema),
        )
    except errors.APIError as e:
        raise GeminiError(f"{model} failed: {e}. Try again later or pass --model (see `wingq models`)") from e
    if not isinstance(response.parsed, schema):
        raise GeminiError(f"unparseable {schema.__name__} from {model}: {response.text!r:.200}")
    return response.parsed


class GeminiRanker:
    """`client` is a `google.genai.Client`; tests pass a fake."""

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def __call__(self, prompt: str) -> list[int]:
        return _generate(self.client, self.model, prompt, Ranking).ids


class GeminiCleaner:
    """`client` is a `google.genai.Client`; tests pass a fake."""

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def __call__(self, prompt: str) -> dict[int, str]:
        return {line.id: line.text for line in _generate(self.client, self.model, prompt, Corrections).lines}
