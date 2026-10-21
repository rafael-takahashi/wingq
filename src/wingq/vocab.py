"""Build the user's known vocabulary from LingQ data."""

from collections.abc import Iterable

KNOWN_LINGQ_STATUS = 3


def build_known_lemmas(known_words: Iterable[str], lingqs: Iterable[dict]) -> set[str]:
    """Dictionary forms of known words plus LingQs at status >= KNOWN_LINGQ_STATUS."""
    raise NotImplementedError
