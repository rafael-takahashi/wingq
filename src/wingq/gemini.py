"""Gemini adapters for the `select.Ranker` and `clean.Cleaner` interfaces."""

import socket
import time
from collections.abc import Callable

import httpx
from google.genai import errors, types
from pydantic import BaseModel

from wingq.rank_prompt import Learner, build_prompt
from wingq.select import Candidate
from wingq.sentences import Sentence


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
# broken IPv6 and no limit, every IPv6 address waited ~2 minutes.
CONNECT_TIMEOUT = 5
# Answers arrive all at once, so this is the wait for the whole answer. The longest real
# one so far took about 335s; with no limit, a connection that never answered hung for
# 100 minutes.
ANSWER_TIMEOUT = 600
# A reset connection (which the SDK doesn't retry) gets this many tries
NETWORK_ATTEMPTS = 3
# Notice a silently dead connection in about 2 minutes, however long the answer takes
_KEEPALIVE = [(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)] + [
    (socket.IPPROTO_TCP, getattr(socket, name), value)
    for name, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 15), ("TCP_KEEPCNT", 4))
    if hasattr(socket, name)  # not on every OS
]


class _NoAnswer(Exception):
    """Not an httpx timeout, which the SDK would retry 5 times: 50 minutes per model."""


class _Client(httpx.Client):
    """The SDK passes timeout=None on every request; keep our limits anyway."""

    def build_request(self, *args, **kwargs) -> httpx.Request:  # type: ignore[override]
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = httpx.Timeout(None, connect=CONNECT_TIMEOUT, read=ANSWER_TIMEOUT)
        return super().build_request(*args, **kwargs)

    def send(self, *args, **kwargs) -> httpx.Response:  # type: ignore[override]
        try:
            return super().send(*args, **kwargs)
        except httpx.ReadTimeout as e:
            raise _NoAnswer from e


def http_options(transport: httpx.BaseTransport | None = None) -> types.HttpOptions:
    """Retry overloads and rate limits with exponential backoff (the SDK never retries by default).

    `transport` replaces the network in tests.
    """
    return types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=5),
        httpx_client=_Client(  # the SDK's own client follows redirects
            follow_redirects=True, transport=transport or httpx.HTTPTransport(socket_options=_KEEPALIVE)
        ),
    )


class _Unavailable(GeminiError):
    """Overloaded, out of quota, a server error or no answer: another model may still answer."""


class _ConnectionLost(GeminiError):
    """Dropped mid-request: worth another try."""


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
    except _NoAnswer as e:
        raise _Unavailable(f"{model} gave no answer in {ANSWER_TIMEOUT // 60} minutes") from e
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:  # the SDK already retried these
        raise GeminiError(f"can't reach Gemini: {type(e).__name__} {e}. Check your connection") from e
    except httpx.TransportError as e:
        raise _ConnectionLost(f"can't reach Gemini: {type(e).__name__} {e}. Check your connection") from e
    if not isinstance(response.parsed, schema):
        raise GeminiError(f"unparseable {schema.__name__} from {model}: {response.text!r:.200}")
    return response.parsed


class _Gemini:
    """Tries `models` in order, moving on only when one is unavailable.

    `client` is a `google.genai.Client`; tests pass a fake. After a call,
    `used_model` is the model that answered.
    """

    def __init__(self, client, models: list[str], sleep: Callable[[float], None] = time.sleep):
        self.client = client
        self.models = models
        self.sleep = sleep
        self.used_model: str | None = None

    def _attempt[T: BaseModel](self, model: str, prompt: str, schema: type[T]) -> T:
        for attempt in range(1, NETWORK_ATTEMPTS):
            try:
                return _generate(self.client, model, prompt, schema)
            except _ConnectionLost:
                self.sleep(2**attempt)
        return _generate(self.client, model, prompt, schema)

    def _ask[T: BaseModel](self, prompt: str, schema: type[T]) -> T:
        failures = []
        for model in self.models:
            try:
                parsed = self._attempt(model, prompt, schema)
            except _Unavailable as e:
                failures.append(str(e))
                continue
            self.used_model = model
            return parsed
        raise GeminiError("; ".join(failures) + ". Try again later or pass --model (see `wingq models`)")


class GeminiRanker(_Gemini):
    def __init__(
        self,
        client,
        models: list[str],
        sentences: list[Sentence],
        learner: Learner,
        target: int,
        sleep: Callable[[float], None] = time.sleep,
    ):
        super().__init__(client, models, sleep)
        self.sentences = sentences
        self.learner = learner
        self.target = target

    def __call__(self, candidates: list[Candidate]) -> list[int]:
        return self._ask(build_prompt(self.sentences, candidates, self.learner, self.target), Ranking).ids


class GeminiCleaner(_Gemini):
    def __call__(self, prompt: str) -> dict[int, str]:
        return {line.id: line.text for line in self._ask(prompt, Corrections).lines}
