"""Save a video's captions as soon as they are fetched, then with the cleaned sentences,
so a rerun never fetches them again and skips cleanup once it has succeeded."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from wingq.captions import Caption, Transcript
from wingq.sentences import Sentence


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str
    is_generated: bool
    captions: list[Caption]
    sentences: list[Sentence] | None = None  # after cleanup, ready to score; None until then

    @property
    def transcript(self) -> Transcript:
        return Transcript(self.video_id, self.captions, self.is_generated)


def _path(cache: Path, video_id: str) -> Path:
    return cache / f"{video_id}.json"


def save(cache: Path, video: Video) -> None:
    """Write atomically: an interrupted save never leaves a half-written checkpoint."""
    cache.mkdir(parents=True, exist_ok=True)
    path = _path(cache, video.video_id)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(asdict(video), ensure_ascii=False))
    partial.replace(path)


def load(cache: Path, video_id: str) -> Video | None:
    """The saved video, or None if there is none or it can't be read."""
    try:
        data = json.loads(_path(cache, video_id).read_text())
        return Video(
            video_id=data["video_id"],
            title=data["title"],
            is_generated=data["is_generated"],
            # Checkpoints saved before captions were kept have only the sentences
            captions=[Caption(**c) for c in data.get("captions", [])],
            sentences=None if data["sentences"] is None else [Sentence(**s) for s in data["sentences"]],
        )
    except OSError, ValueError, KeyError, TypeError:
        return None


def delete(cache: Path, video_id: str) -> None:
    """Drop a video's checkpoint, e.g. once its lesson is in LingQ."""
    _path(cache, video_id).unlink(missing_ok=True)


def prune(cache: Path, max_age_days: int, now: float) -> None:
    """Delete checkpoints (and interrupted saves) not written in `max_age_days`."""
    if not cache.is_dir():
        return
    for path in [*cache.glob("*.json"), *cache.glob("*.partial")]:
        if now - path.stat().st_mtime > max_age_days * 24 * 60 * 60:
            path.unlink(missing_ok=True)
