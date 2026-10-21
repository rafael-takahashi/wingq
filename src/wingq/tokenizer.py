"""Japanese tokenization via Sudachi."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    surface: str
    lemma: str  # Sudachi dictionary form
    pos: str  # top-level part of speech, e.g. 名詞, 動詞, 助詞


def tokenize(text: str) -> list[Token]:
    raise NotImplementedError


def content_lemmas(text: str) -> list[str]:
    """Lemmas of content words in order, without particles, auxiliaries,
    punctuation or interjections."""
    raise NotImplementedError
