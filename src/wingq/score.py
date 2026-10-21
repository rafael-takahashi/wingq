"""Score sentences against known vocabulary."""

from wingq.tokenizer import content_tokens


def unknown_lemmas(sentence: str, known: set[str]) -> list[str]:
    """Unique unknown content lemmas, in order of first appearance.

    `known` holds normalized forms; results are dictionary forms for display.
    """
    return list(dict.fromkeys(t.lemma for t in content_tokens(sentence) if t.norm not in known))


def is_i_plus_n(sentence: str, known: set[str], n: int = 1) -> bool:
    """True if the sentence has between 1 and n unknown lemmas."""
    return 1 <= len(unknown_lemmas(sentence, known)) <= n
