"""Build the user's known vocabulary from LingQ data."""

import re
from collections.abc import Iterable

from wingq.tokenizer import content_tokens

KNOWN_LINGQ_STATUS = 3

# Hiragana, katakana (incl. ー) and CJK ideographs
_JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


def build_known_lemmas(known_words: Iterable[str], lingqs: Iterable[dict]) -> set[str]:
    """Normalized forms of known words plus LingQs at status >= KNOWN_LINGQ_STATUS."""
    terms = [*known_words, *(c["term"] for c in lingqs if c["status"] >= KNOWN_LINGQ_STATUS)]
    return {
        token.norm
        for term in terms
        if _JAPANESE.search(term)
        for token in content_tokens(term)
    }
