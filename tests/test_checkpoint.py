import json
import os
from dataclasses import replace

from wingq.captions import Caption
from wingq.checkpoint import Video, delete, load, prune, save
from wingq.sentences import Sentence

VIDEO = Video(
    video_id="6URuecMTWxU",
    title="ぶどう畑の一日",
    is_generated=True,
    captions=[Caption("山のてっぺんが見えます", 96.4, 3.1), Caption("はい", 212.04, 0.8)],
    sentences=[Sentence("山のてっぺんが見えます。", 96.4), Sentence("はい。", 212.04, speaker="田中")],
)


def test_a_saved_video_loads_back_the_same(tmp_path):
    save(tmp_path, VIDEO)
    assert load(tmp_path, "6URuecMTWxU") == VIDEO


def test_a_video_saved_before_cleanup_loads_back_without_sentences(tmp_path):
    # Fetched captions are saved first, so a failed cleanup doesn't cost a new fetch
    fetched = replace(VIDEO, sentences=None)
    save(tmp_path, fetched)
    assert load(tmp_path, "6URuecMTWxU") == fetched


def test_a_checkpoint_from_before_captions_were_saved_still_loads(tmp_path):
    old = {k: v for k, v in json.loads(json.dumps(VIDEO, default=vars)).items() if k != "captions"}
    (tmp_path / "6URuecMTWxU.json").write_text(json.dumps(old, ensure_ascii=False))
    assert load(tmp_path, "6URuecMTWxU") == replace(VIDEO, captions=[])


def test_an_unseen_video_has_no_checkpoint(tmp_path):
    assert load(tmp_path, "6URuecMTWxU") is None


def test_save_creates_the_cache_dir(tmp_path):
    save(tmp_path / "missing", VIDEO)
    assert load(tmp_path / "missing", "6URuecMTWxU") == VIDEO


def test_a_corrupt_checkpoint_is_ignored(tmp_path):
    save(tmp_path, VIDEO)
    (tmp_path / "6URuecMTWxU.json").write_text('{"video_id": "6URu')  # e.g. cut off mid-write
    assert load(tmp_path, "6URuecMTWxU") is None


def test_a_checkpoint_in_an_old_format_is_ignored(tmp_path):
    (tmp_path / "6URuecMTWxU.json").write_text('{"video_id": "6URuecMTWxU"}')
    assert load(tmp_path, "6URuecMTWxU") is None


def test_saving_leaves_no_partial_file_behind(tmp_path):
    save(tmp_path, VIDEO)
    assert [p.name for p in tmp_path.iterdir()] == ["6URuecMTWxU.json"]


def test_a_deleted_checkpoint_is_gone(tmp_path):
    save(tmp_path, VIDEO)
    delete(tmp_path, "6URuecMTWxU")
    assert load(tmp_path, "6URuecMTWxU") is None


def test_deleting_a_missing_checkpoint_is_fine(tmp_path):
    delete(tmp_path, "6URuecMTWxU")


DAY = 24 * 60 * 60


def saved_days_ago(cache, video_id, days, now):
    save(cache, Video(video_id, "t", False, []))
    os.utime(cache / f"{video_id}.json", (now - days * DAY, now - days * DAY))


def test_prune_deletes_only_checkpoints_older_than_max_age(tmp_path):
    now = 1_800_000_000
    saved_days_ago(tmp_path, "oldvideo000", 31, now)
    saved_days_ago(tmp_path, "newvideo000", 29, now)
    prune(tmp_path, max_age_days=30, now=now)
    assert [p.name for p in tmp_path.iterdir()] == ["newvideo000.json"]


def test_prune_also_deletes_old_partial_saves(tmp_path):
    now = 1_800_000_000
    partial = tmp_path / "oldvideo000.partial"
    partial.write_text("{")
    os.utime(partial, (now - 31 * DAY, now - 31 * DAY))
    prune(tmp_path, max_age_days=30, now=now)
    assert list(tmp_path.iterdir()) == []


def test_prune_without_a_cache_dir_is_fine(tmp_path):
    prune(tmp_path / "missing", max_age_days=30, now=1_800_000_000)
