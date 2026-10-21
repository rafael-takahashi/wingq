"""Score sentences against known vocabulary."""

from wingq.tokenizer import content_lemmas


def unknown_lemmas(sentence: str, known: set[str]) -> list[str]:
    """Unique unknown content lemmas, in order of first appearance."""
    return list(dict.fromkeys(l for l in content_lemmas(sentence) if l not in known))


def is_i_plus_n(sentence: str, known: set[str], n: int = 1) -> bool:
    """True if the sentence has between 1 and n unknown lemmas."""
    return 1 <= len(unknown_lemmas(sentence, known)) <= n
