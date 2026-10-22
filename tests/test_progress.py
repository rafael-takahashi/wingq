import io

import pytest

from wingq.progress import Step


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_step_writes_its_label_then_result_and_duration():
    out, clock = io.StringIO(), FakeClock()
    with Step("Ranking", out, clock) as step:
        clock.now = 12.4
        step.done("30 picks")
    assert out.getvalue() == "Ranking… 30 picks (12s)\n"


def test_quick_step_omits_the_duration():
    out = io.StringIO()
    with Step("Fetching captions", out, FakeClock()) as step:
        step.done("198 sentences")
    assert out.getvalue() == "Fetching captions… 198 sentences\n"


def test_failed_step_ends_its_line_and_lets_the_error_through():
    out = io.StringIO()
    with pytest.raises(RuntimeError), Step("Exporting", out, FakeClock()):
        raise RuntimeError("boom")
    assert out.getvalue() == "Exporting… failed\n"


def test_tick_rewrites_the_line_with_elapsed_seconds():
    out, clock = io.StringIO(), FakeClock()
    with Step("Ranking", out, clock) as step:
        clock.now = 7.0
        step.tick()
        assert out.getvalue().endswith("\rRanking… 7s")
        step.done("30 picks")


def test_update_shows_progress_and_elapsed_on_a_live_line():
    out, clock = io.StringIO(), FakeClock()
    with Step("Downloading LingQs", out, clock, live=True) as step:
        clock.now = 4.0
        step.update("1,200/3,937")
        assert out.getvalue().endswith("\rDownloading LingQs… 1,200/3,937 (4s)")
        step.done("3,937 LingQs")


def test_update_writes_nothing_when_not_live():
    # Piped output gets only the final line, not every page
    out = io.StringIO()
    with Step("Downloading LingQs", out, FakeClock()) as step:
        step.update("1,200/3,937")
        step.done("3,937 LingQs")
    assert out.getvalue() == "Downloading LingQs… 3,937 LingQs\n"
