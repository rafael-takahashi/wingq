from wingq.checkpoint import Video, load, save
from wingq.sentences import Sentence

VIDEO = Video(
    video_id="6URuecMTWxU",
    title="ぶどう畑の一日",
    is_generated=True,
    sentences=[Sentence("山のてっぺんが見えます。", 96.4), Sentence("はい。", 212.04, speaker="田中")],
)


def test_a_saved_video_loads_back_the_same(tmp_path):
    save(tmp_path, VIDEO)
    assert load(tmp_path, "6URuecMTWxU") == VIDEO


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
