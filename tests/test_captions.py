import json
import urllib.error

import pytest
import requests
from youtube_transcript_api import FetchedTranscriptSnippet, NoTranscriptFound
from youtube_transcript_api._errors import RequestBlocked, VideoUnavailable

from wingq.captions import (
    CONNECT_TIMEOUT,
    READ_TIMEOUT,
    Caption,
    CaptionsError,
    CaptionsNotFound,
    fetch_transcript,
    parse_copied,
    parse_video_id,
    video_title,
    youtube_session,
)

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


# timeouts: a fetch takes about a second; without a limit a dead connection hangs for minutes


class RecordingAdapter(requests.adapters.BaseAdapter):
    def __init__(self):
        super().__init__()
        self.timeouts = []

    def send(self, request, timeout=None, **kwargs):
        self.timeouts.append(timeout)
        response = requests.Response()
        response.status_code = 200
        return response

    def close(self):
        pass


def test_youtube_requests_have_a_timeout():
    session = youtube_session()
    adapter = RecordingAdapter()
    session.mount("https://", adapter)
    session.get("https://www.youtube.com/watch?v=x")
    session.post("https://www.youtube.com/youtubei/v1/player", json={})
    assert adapter.timeouts == [(CONNECT_TIMEOUT, READ_TIMEOUT)] * 2


def test_connecting_has_a_short_limit_since_each_address_is_tried_in_turn():
    # Regression: broken IPv6 cost a full timeout per IPv6 address, 4 minutes in all
    assert 3 <= CONNECT_TIMEOUT <= 10


def test_waiting_for_an_answer_has_a_generous_limit():
    assert READ_TIMEOUT >= 20


def test_timed_out_fetch_says_youtube_did_not_answer():
    # Regression: with broken IPv6, fetching captions hung for 10 minutes
    with pytest.raises(CaptionsError) as e:
        fetch_transcript(VID, api=FailingApi(lambda _: requests.ConnectTimeout("timed out")))
    assert "can't reach YouTube" in str(e.value) and "no answer" in str(e.value)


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


# transcripts copied by the bookmarklet


def copied(**overrides):
    fields = {"video_id": VID, "title": "尾道", "generated": False, "captions": [["0:03", "こんにちは"]]}
    return json.dumps(fields | overrides, ensure_ascii=False)


def test_a_copied_transcript_carries_its_video_and_title():
    transcript, title = parse_copied(copied())
    assert transcript.video_id == VID
    assert title == "尾道"


def test_a_copied_transcript_keeps_its_caption_type():
    assert parse_copied(copied(generated=True))[0].is_generated is True
    assert parse_copied(copied(generated=False))[0].is_generated is False


def test_a_copied_transcript_of_unknown_type_is_treated_as_auto_generated():
    # The bookmarklet can't tell when the panel has no language menu; cleanup is the safe side
    assert parse_copied(copied(generated=None))[0].is_generated is True


@pytest.mark.parametrize(
    ("stamp", "seconds"),
    [("0:03", 3.0), ("1:16", 76.0), ("19:40", 1180.0), ("1:02:03", 3723.0)],
)
def test_a_copied_timestamp_becomes_seconds(stamp, seconds):
    transcript, _ = parse_copied(copied(captions=[[stamp, "こんにちは"]]))
    assert transcript.captions[0].start == seconds


def test_a_copied_caption_lasts_until_the_next_one():
    transcript, _ = parse_copied(copied(captions=[["0:03", "一"], ["0:05", "二"]]))
    assert transcript.captions == [Caption("一", 3.0, 2.0), Caption("二", 5.0, 0.0)]


@pytest.mark.parametrize(
    "text",
    [
        '{"video_id": "cut off',
        copied(captions=[]),
        copied(captions=[["soon", "こんにちは"]]),
        copied(captions=[["0:03"]]),
        copied(captions="こんにちは"),
        '{"title": "no video"}',
        "[]",
    ],
)
def test_a_damaged_copied_transcript_is_refused(text):
    with pytest.raises(CaptionsError, match="transcript"):
        parse_copied(text)


def test_a_copied_video_id_that_could_escape_the_cache_is_refused():
    # The id names the checkpoint file
    with pytest.raises(CaptionsError):
        parse_copied(copied(video_id="../../secrets"))


def test_a_copied_transcript_without_a_title_is_named_after_its_video():
    assert parse_copied(copied(title=""))[1] == VID
