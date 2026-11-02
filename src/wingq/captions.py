"""Fetch Japanese captions and the title of a YouTube video."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import requests
from youtube_transcript_api import CouldNotRetrieveTranscript, NoTranscriptFound, YouTubeTranscriptApi

_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_TIMESTAMP = re.compile(r"\d+(:\d{2}){1,2}")


# A fetch normally takes about a second; without limits a dead connection (e.g. broken
# IPv6) hangs for minutes. Connecting takes milliseconds, but each of a host's addresses
# is tried in turn, so its limit is short. The read limit is between bytes of the answer.
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 30


class _TimeoutSession(requests.Session):
    def request(self, *args, **kwargs):  # type: ignore[override]
        kwargs.setdefault("timeout", (CONNECT_TIMEOUT, READ_TIMEOUT))
        return super().request(*args, **kwargs)


def youtube_session() -> requests.Session:
    """A session whose requests give up on a dead connection instead of hanging."""
    return _TimeoutSession()


@dataclass(frozen=True)
class Caption:
    text: str
    start: float  # seconds
    duration: float


@dataclass(frozen=True)
class Transcript:
    video_id: str
    captions: list[Caption]
    is_generated: bool  # auto-generated (ASR) captions are noisier


class CaptionsError(Exception):
    pass


class CaptionsNotFound(CaptionsError):
    pass


class InvalidVideoUrl(CaptionsError, ValueError):
    pass


def parse_video_id(url_or_id: str) -> str:
    """Video id from a watch, youtu.be, shorts or embed URL, or a bare id."""
    if _VIDEO_ID.fullmatch(url_or_id):
        return url_or_id
    url = urlparse(url_or_id)
    host = url.hostname or ""
    if host == "youtu.be":
        candidate = url.path.lstrip("/")
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if url.path == "/watch":
            candidate = parse_qs(url.query).get("v", [""])[0]
        else:
            parts = url.path.strip("/").split("/")
            candidate = parts[1] if len(parts) == 2 and parts[0] in ("shorts", "embed") else ""
    else:
        candidate = ""
    if not _VIDEO_ID.fullmatch(candidate):
        raise InvalidVideoUrl(f"not a YouTube video URL or id: {url_or_id!r}")
    return candidate


def fetch_transcript(video_id: str, api=None, lang: str = "ja") -> Transcript:
    """Captions in `lang`, preferring manually created over auto-generated.

    `api` is a YouTubeTranscriptApi instance; tests pass a fake.
    `video_id` may also be a URL.
    """
    video_id = parse_video_id(video_id)
    try:
        tracks = (api or YouTubeTranscriptApi(http_client=youtube_session())).list(video_id)
        for find in (tracks.find_manually_created_transcript, tracks.find_generated_transcript):
            try:
                track = find([lang])
            except NoTranscriptFound:
                continue
            captions = [Caption(s.text, s.start, s.duration) for s in track.fetch()]
            return Transcript(video_id, captions, track.is_generated)
    except CouldNotRetrieveTranscript as e:
        # The library's message is a multi-line essay; its first sentence is enough
        reason = e.cause.splitlines()[0].split(". ")[0].rstrip(".:")
        raise CaptionsError(f"can't get captions for {video_id}: {reason}") from e
    except requests.Timeout as e:
        raise CaptionsError("can't reach YouTube: no answer, check your connection") from e
    except requests.RequestException as e:  # offline, DNS, proxy: not wrapped by the library
        raise CaptionsError(f"can't reach YouTube: {type(e).__name__}") from e
    raise CaptionsNotFound(f"no {lang} captions for {video_id}")


def video_title(video_id: str, get_json: Callable[[str], dict]) -> str:
    """The video's title, from YouTube's oEmbed endpoint (no API key needed).

    Falls back to the video id when oEmbed refuses (embedding disabled, private video).
    """
    try:
        url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
        return get_json(url)["title"]
    except OSError, ValueError, KeyError:  # HTTP and network errors are OSErrors
        return video_id


def looks_copied(text: str) -> bool:
    """Whether `text` is meant as a copied transcript, not a URL or a video id."""
    return text.lstrip().startswith("{")


def parse_copied(text: str) -> tuple[Transcript, str]:
    """The transcript and title in what the bookmarklet copied (see bookmarklet.txt).

    The bookmarklet reports `generated` as null when the page doesn't show the caption
    type; those are treated as auto-generated, as cleanup is harmless to good captions.
    """
    try:
        data = json.loads(text)
        video_id = data["video_id"]
        rows = [(_seconds(stamp), line) for stamp, line in data["captions"]]
        if not rows or not all(isinstance(line, str) for _, line in rows):
            raise ValueError
    except ValueError, KeyError, TypeError:
        raise CaptionsError("the copied transcript is damaged: click the wingq bookmark again") from None
    video_id = parse_video_id(str(video_id))
    ends = [start for start, _ in rows[1:]] + [rows[-1][0]]
    captions = [Caption(line, start, end - start) for (start, line), end in zip(rows, ends, strict=True)]
    return Transcript(video_id, captions, data.get("generated") is not False), str(data.get("title") or video_id)


def _seconds(stamp: str) -> float:
    """Seconds in a timestamp like 1:16 or 1:02:03."""
    if not _TIMESTAMP.fullmatch(stamp):
        raise ValueError(stamp)
    seconds = 0
    for part in stamp.split(":"):
        seconds = seconds * 60 + int(part)
    return float(seconds)
