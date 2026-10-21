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
        self._stop = threading.Event()
        self._ticker: threading.Thread | None = None

    def __enter__(self) -> "Step":
        self.start = self.clock()
        self._write(f"{self.label}… ")
        if self.live:
            self._ticker = threading.Thread(target=self._tick_every_second, daemon=True)
            self._ticker.start()
        return self

    def done(self, result: str) -> None:
        self.result = result

    def tick(self) -> None:
        self._write(f"\r{self.label}… {self._elapsed()}s")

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
        self.stream.write(text)
        self.stream.flush()
