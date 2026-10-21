"""Build the user's known vocabulary from LingQ data."""

import re
from collections.abc import Iterable

from wingq.tokenizer import content_lemmas

KNOWN_LINGQ_STATUS = 3

# Hiragana, katakana (incl. ー) and CJK ideographs
_JAPANESE = re.compile(r"[぀-ヿ㐀-鿿]")


def build_known_lemmas(known_words: Iterable[str], lingqs: Iterable[dict]) -> set[str]:
    """Dictionary forms of known words plus LingQs at status >= KNOWN_LINGQ_STATUS."""
    terms = [*known_words, *(c["term"] for c in lingqs if c["status"] >= KNOWN_LINGQ_STATUS)]
    return {
        lemma
        for term in terms
        if _JAPANESE.search(term)
        for lemma in content_lemmas(term)
    }
