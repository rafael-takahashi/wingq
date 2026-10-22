"""Clean up auto-generated captions with an LLM.

Speech recognition mishears words (ブド畑 for ぶどう畑) and runs sentences together.
Deterministic segmentation (`sentences.segment_generated`) comes first; the LLM only
corrects the text of each numbered sentence, so timestamps stay put.
"""

from collections.abc import Callable
from dataclasses import replace

from wingq.captions import Transcript
from wingq.sentences import Sentence, segment_generated, split_sentences, split_text

# Takes the prompt, returns {sentence id: corrected text} for the changed sentences
Cleaner = Callable[[str], dict[int, str]]


def build_cleanup_prompt(sentences: list[Sentence]) -> str:
    numbered = "\n".join(f"[{i}] {s.text}" for i, s in enumerate(sentences))
    return f"""\
The numbered lines below are the sentences of one Japanese YouTube video, from
YouTube's automatic captions. Speech recognition makes mistakes. A learner will
study some of these sentences, so they must be correct Japanese.

Correct each line:
- Fix words that were clearly misheard, using the context of the whole video: a word
  that makes no sense where a similar-sounding word fits (e.g. ブド畑 → ぶどう畑).
- Add missing punctuation (、 and 。), and where a line runs several sentences
  together, separate them with 。.
- Drop leftover recognition noise, but keep the speaker's own words, fillers and
  style. Do not rephrase, translate, summarize or add anything.

Return only the lines you changed, each as its id and the corrected text.

## Lines
{numbered}
"""


def clean(sentences: list[Sentence], cleaner: Cleaner) -> list[Sentence]:
    """The sentences with the cleaner's corrections applied, in order.

    A correction may split a sentence in several (all keep its start time). Missing,
    empty or unknown-id corrections are ignored, so nothing is silently dropped.
    """
    if not sentences:
        return []
    corrections = cleaner(build_cleanup_prompt(sentences))
    cleaned = []
    for i, s in enumerate(sentences):
        parts = split_text(corrections.get(i, ""))
        cleaned += [replace(s, text=part) for part in parts] if parts else [s]
    return cleaned


def transcript_sentences(transcript: Transcript, cleaner: Cleaner) -> list[Sentence]:
    """Manual captions are split as they are; auto-generated ones are segmented, then cleaned."""
    if not transcript.is_generated:
        return split_sentences(transcript.captions)
    return clean(segment_generated(transcript.captions), cleaner)
