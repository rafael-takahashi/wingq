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
