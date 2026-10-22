"""Progress lines for slow steps, so a long wait doesn't look like a hang."""

import threading
from collections.abc import Callable
from typing import TextIO


class Step:
    """Context manager printing `label… result (Ns)` on one line.

    When `live` (a terminal), a background thread rewrites the line every second
    with the elapsed time until the step ends.
    """

    def __init__(self, label: str, stream: TextIO, clock: Callable[[], float], live: bool = False):
        self.label = label
        self.stream = stream
        self.clock = clock
        self.live = live
        self.result = ""
        self.status = ""
        self._stop = threading.Event()
        self._ticker: threading.Thread | None = None
        self._lock = threading.Lock()  # the ticker thread and update() both write

    def __enter__(self) -> "Step":
        self.start = self.clock()
        self._write(f"{self.label}… ")
        if self.live:
            self._ticker = threading.Thread(target=self._tick_every_second, daemon=True)
            self._ticker.start()
        return self

    def done(self, result: str) -> None:
        self.result = result

    def update(self, status: str) -> None:
        """Show `status` (e.g. "1,200/3,937") before the elapsed time on a live line."""
        self.status = status
        if self.live:
            self.tick()

    def tick(self) -> None:
        elapsed = f"{self.status} ({self._elapsed()}s)" if self.status else f"{self._elapsed()}s"
        self._write(f"\r{self.label}… {elapsed}")

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        if self._ticker:
            self._ticker.join()
        if self.live:
            self._write(f"\r\x1b[K{self.label}… ")
        if exc_type is not None:
            self._write("failed\n")
            return
        seconds = self._elapsed()
        self._write(f"{self.result} ({seconds}s)\n" if seconds >= 1 else f"{self.result}\n")

    def _elapsed(self) -> int:
        return int(self.clock() - self.start)

    def _tick_every_second(self) -> None:
        while not self._stop.wait(1):
            self.tick()

    def _write(self, text: str) -> None:
        with self._lock:
            self.stream.write(text)
            self.stream.flush()
