"""Japanese tokenization via Sudachi."""

from dataclasses import dataclass
from functools import cache

from sudachipy import Dictionary, SplitMode

# Grammar and noise, not vocabulary worth scoring
_NON_CONTENT_POS = {"助詞", "助動詞", "補助記号", "記号", "空白", "感動詞"}


@dataclass(frozen=True)
class Token:
    surface: str
    lemma: str  # Sudachi dictionary form
    norm: str  # Sudachi normalized form, for matching spelling variants
    pos: str  # top-level part of speech, e.g. 名詞, 動詞, 助詞
    pos_detail: str = ""  # second level, e.g. 固有名詞


@cache
def _tokenizer():
    return Dictionary(dict="core").tokenizer(mode=SplitMode.C)


def tokenize(text: str) -> list[Token]:
    if not text:
        return []
    return [
        Token(m.surface(), m.dictionary_form(), m.normalized_form(), m.part_of_speech()[0], m.part_of_speech()[1])
        for m in _tokenizer().tokenize(text)
    ]


def is_content(token: Token) -> bool:
    """Not a particle, auxiliary, punctuation or interjection."""
    return token.pos not in _NON_CONTENT_POS


def content_tokens(text: str) -> list[Token]:
    """Content-word tokens in order."""
    return [t for t in tokenize(text) if is_content(t)]


def content_lemmas(text: str) -> list[str]:
    return [t.lemma for t in content_tokens(text)]
