import urllib.error

import pytest
import requests
from youtube_transcript_api import FetchedTranscriptSnippet, NoTranscriptFound
from youtube_transcript_api._errors import RequestBlocked, VideoUnavailable

from wingq.captions import Caption, CaptionsError, CaptionsNotFound, fetch_transcript, parse_video_id, video_title

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?v={VID}&list=PLxyz&index=3",
        f"https://m.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}?t=42",
        f"https://www.youtube.com/shorts/{VID}",
        f"https://www.youtube.com/embed/{VID}",
        VID,
    ],
)
def test_parse_video_id_accepts_common_url_forms(url):
    assert parse_video_id(url) == VID


@pytest.mark.parametrize("bad", ["https://example.com/watch?v=" + VID, "not a video", ""])
def test_parse_video_id_rejects_non_youtube_input(bad):
    with pytest.raises(ValueError):
        parse_video_id(bad)


# Fakes mirroring youtube_transcript_api's TranscriptList / Transcript


class FakeTrack:
    def __init__(self, snippets, is_generated):
        self._snippets = snippets
        self.is_generated = is_generated

    def fetch(self):
        return [FetchedTranscriptSnippet(text=t, start=s, duration=d) for t, s, d in self._snippets]


class FakeTrackList:
    def __init__(self, manual=None, generated=None):
        self._manual = manual
        self._generated = generated

    def find_manually_created_transcript(self, langs):
        return self._find(self._manual, langs)

    def find_generated_transcript(self, langs):
        return self._find(self._generated, langs)

    def _find(self, track, langs):
        if track is None:
            raise NoTranscriptFound(VID, langs, self)
        return track


class FakeApi:
    def __init__(self, tracks):
        self._tracks = tracks
        self.requested = None

    def list(self, video_id):
        self.requested = video_id
        return self._tracks


MANUAL = FakeTrack([("こんにちは", 0.0, 1.5), ("今日は晴れです", 1.5, 2.0)], is_generated=False)
GENERATED = FakeTrack([("こんにちわ", 0.0, 1.5)], is_generated=True)


def test_fetch_prefers_manual_captions_over_generated():
    t = fetch_transcript(VID, api=FakeApi(FakeTrackList(manual=MANUAL, generated=GENERATED)))
    assert not t.is_generated
    assert t.captions[0].text == "こんにちは"


def test_fetch_falls_back_to_generated_captions():
    t = fetch_transcript(VID, api=FakeApi(FakeTrackList(generated=GENERATED)))
    assert t.is_generated


def test_fetch_maps_snippets_to_captions_with_timing():
    t = fetch_transcript(VID, api=FakeApi(FakeTrackList(manual=MANUAL)))
    assert t.captions == [Caption("こんにちは", 0.0, 1.5), Caption("今日は晴れです", 1.5, 2.0)]
    assert t.video_id == VID


def test_fetch_without_japanese_captions_raises():
    with pytest.raises(CaptionsNotFound):
        fetch_transcript(VID, api=FakeApi(FakeTrackList()))


def test_invalid_url_is_a_captions_error():
    with pytest.raises(CaptionsError):
        fetch_transcript("not a video", api=FakeApi(FakeTrackList()))


class FailingApi:
    def __init__(self, error):
        self.error = error

    def list(self, video_id):
        raise self.error(video_id)


@pytest.mark.parametrize(
    ("error", "says"),
    [(VideoUnavailable, "no longer available"), (RequestBlocked, "blocking requests from your IP")],
)
def test_youtube_errors_become_one_line_captions_errors(error, says):
    with pytest.raises(CaptionsError) as e:
        fetch_transcript(VID, api=FailingApi(error))
    assert says in str(e.value) and VID in str(e.value) and "\n" not in str(e.value)


def test_unreachable_youtube_is_a_one_line_captions_error():
    # Regression: offline, the library raised requests' ConnectionError as a traceback
    with pytest.raises(CaptionsError) as e:
        fetch_transcript(VID, api=FailingApi(lambda _: requests.ConnectionError("Name or service not known")))
    assert "can't reach YouTube" in str(e.value)


def test_fetch_accepts_a_url():
    api = FakeApi(FakeTrackList(manual=MANUAL))
    fetch_transcript(f"https://youtu.be/{VID}", api=api)
    assert api.requested == VID


def test_video_title_comes_from_youtube_oembed():
    def get_json(url):
        assert url == f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={VID}&format=json"
        return {"title": "日本の果物を育てる一日", "author_name": "someone"}

    assert video_title(VID, get_json) == "日本の果物を育てる一日"


def test_video_title_falls_back_to_the_video_id_when_youtube_refuses():
    # oEmbed answers 401 for videos with embedding disabled, 404 for private ones
    def get_json(url):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

    assert video_title(VID, get_json) == VID
