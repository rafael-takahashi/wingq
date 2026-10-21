"""Score sentences against known vocabulary."""

from wingq.tokenizer import content_tokens, is_content, tokenize


def unknown_lemmas(sentence: str, known: set[str]) -> list[str]:
    """Unique unknown content lemmas, in order of first appearance.

    `known` holds normalized forms; results are dictionary forms for display.
    """
    return list(dict.fromkeys(t.lemma for t in content_tokens(sentence) if t.norm not in known))


def is_i_plus_n(sentence: str, known: set[str], n: int = 1) -> bool:
    """True if the sentence has between 1 and n unknown lemmas."""
    return 1 <= len(unknown_lemmas(sentence, known)) <= n


def mark_unknown(sentence: str, unknown: list[str]) -> list[tuple[str, bool]]:
    """The sentence as (text, is_unknown) segments, for highlighting.

    `unknown` holds dictionary forms (as in `Candidate.unknown`); adjacent
    segments with the same flag are merged.
    """
    segments: list[tuple[str, bool]] = []
    for t in tokenize(sentence):
        flag = t.lemma in unknown and is_content(t)
        if segments and segments[-1][1] == flag:
            segments[-1] = (segments[-1][0] + t.surface, flag)
        else:
            segments.append((t.surface, flag))
    return segments
