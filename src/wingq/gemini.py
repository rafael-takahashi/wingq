"""Gemini adapters for the `Ranker` and `Cleaner` interfaces."""

import httpx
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


# Connecting takes milliseconds, but each of a host's addresses is tried in turn: with
# broken IPv6 and no limit, every IPv6 address waited ~2 minutes. Answers have no limit:
# a long cleanup can take minutes.
CONNECT_TIMEOUT = 5


class _ConnectTimeoutClient(httpx.Client):
    """The SDK passes timeout=None on every request; keep a connect limit anyway."""

    def build_request(self, *args, **kwargs) -> httpx.Request:  # type: ignore[override]
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = httpx.Timeout(None, connect=CONNECT_TIMEOUT)
        return super().build_request(*args, **kwargs)


def http_options() -> types.HttpOptions:
    """Retry overloads and rate limits with exponential backoff (the SDK never retries by default)."""
    return types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=5),
        httpx_client=_ConnectTimeoutClient(follow_redirects=True),  # the SDK's own client follows them
    )


class _Unavailable(GeminiError):
    """Overloaded, out of quota or a server error: another model may still answer."""


def _generate[T: BaseModel](client, model: str, prompt: str, schema: type[T]) -> T:
    """Ask `model` for JSON matching `schema`; GeminiError on API errors or a bad response."""
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema),
        )
    except errors.APIError as e:
        error = _Unavailable if e.code == 429 or e.code >= 500 else GeminiError
        raise error(f"{model} failed: {e}") from e
    except httpx.TransportError as e:  # the SDK already retried it
        raise GeminiError(f"can't reach Gemini: {type(e).__name__} {e}. Check your connection") from e
    if not isinstance(response.parsed, schema):
        raise GeminiError(f"unparseable {schema.__name__} from {model}: {response.text!r:.200}")
    return response.parsed


class _Gemini:
    """Tries `models` in order, moving on only when one is unavailable.

    `client` is a `google.genai.Client`; tests pass a fake. After a call,
    `used_model` is the model that answered.
    """

    def __init__(self, client, models: list[str]):
        self.client = client
        self.models = models
        self.used_model: str | None = None

    def _ask[T: BaseModel](self, prompt: str, schema: type[T]) -> T:
        failures = []
        for model in self.models:
            try:
                parsed = _generate(self.client, model, prompt, schema)
            except _Unavailable as e:
                failures.append(str(e))
                continue
            self.used_model = model
            return parsed
        raise GeminiError("; ".join(failures) + ". Try again later or pass --model (see `wingq models`)")


class GeminiRanker(_Gemini):
    def __call__(self, prompt: str) -> list[int]:
        return self._ask(prompt, Ranking).ids


class GeminiCleaner(_Gemini):
    def __call__(self, prompt: str) -> dict[int, str]:
        return {line.id: line.text for line in self._ask(prompt, Corrections).lines}
