"""Read the system clipboard."""

import subprocess

TIMEOUT = 5


class ClipboardError(Exception):
    pass


def read_clipboard(run=subprocess.run) -> str:
    """The clipboard's text, empty if it holds none. Needs wl-paste (Wayland)."""
    try:
        result = run(
            ["wl-paste", "--type", "text"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
        )
    except FileNotFoundError:
        raise ClipboardError("can't read the clipboard: wl-paste is not installed. Pass a video URL") from None
    except subprocess.TimeoutExpired:
        raise ClipboardError("can't read the clipboard: wl-paste gave no answer") from None
    return result.stdout if result.returncode == 0 else ""
