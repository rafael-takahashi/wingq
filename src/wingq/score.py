"""Score sentences against known vocabulary."""


def unknown_lemmas(sentence: str, known: set[str]) -> list[str]:
    """Unique unknown content lemmas, in order of first appearance."""
    raise NotImplementedError


def is_i_plus_n(sentence: str, known: set[str], n: int = 1) -> bool:
    """True if the sentence has between 1 and n unknown lemmas."""
    raise NotImplementedError
