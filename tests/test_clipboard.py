import subprocess

import pytest

from wingq.clipboard import ClipboardError, read_clipboard


def done(stdout="", returncode=0):
    return lambda *a, **kw: subprocess.CompletedProcess(a, returncode, stdout=stdout, stderr="")


def test_reads_the_text_on_the_clipboard():
    assert read_clipboard(done("字幕\n")) == "字幕\n"


def test_an_empty_clipboard_reads_as_empty_text():
    # wl-paste fails with "Nothing is copied" when the clipboard is empty
    assert read_clipboard(done(returncode=1)) == ""


def test_a_missing_clipboard_tool_is_explained():
    def missing(*a, **kw):
        raise FileNotFoundError("wl-paste")

    with pytest.raises(ClipboardError, match="wl-paste"):
        read_clipboard(missing)


def test_a_clipboard_tool_that_hangs_is_given_up_on():
    def hangs(*a, **kw):
        raise subprocess.TimeoutExpired("wl-paste", kw["timeout"])

    with pytest.raises(ClipboardError, match="wl-paste"):
        read_clipboard(hangs)
