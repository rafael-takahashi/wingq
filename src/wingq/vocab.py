"""Build the user's known vocabulary from LingQ data."""

import re
from collections.abc import Iterable

from wingq.tokenizer import content_tokens

# Hiragana, katakana (incl. ー) and CJK ideographs
_JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


def build_known_lemmas(known_words: Iterable[str]) -> set[str]:
    """Normalized forms of the known words.

    LingQ's known words already include learned (status 3) LingQs.
    """
    return {
        token.norm
        for term in known_words
        if _JAPANESE.search(term)
        for token in content_tokens(term)
    }
