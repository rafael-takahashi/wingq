"""Where wingq keeps its settings and data, and the `wingq setup` flow."""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import platformdirs

# Asked by `wingq setup`, in order
KEYS = ("LINGQ_API_KEY", "GEMINI_API_KEY")


@dataclass(frozen=True)
class Paths:
    env_file: Path  # API keys and optional settings, KEY=value lines
    data: Path  # vocabulary downloaded by `wingq vocab`
    cache: Path  # per-video checkpoints, safe to delete

    @classmethod
    def default(cls) -> Paths:
        """Per-user dirs (~/.config/wingq, ~/.local/share/wingq, ~/.cache/wingq on Linux)."""
        return cls(
            env_file=Path(platformdirs.user_config_dir("wingq")) / ".env",
            data=Path(platformdirs.user_data_dir("wingq")),
            cache=Path(platformdirs.user_cache_dir("wingq")),
        )


def run_setup(env_file: Path, ask: Callable[[str, bool], str]) -> None:
    """Ask for each of KEYS and save the answers to `env_file`, readable only by the user.

    `ask(key, has_current)` returns the new value, or "" to keep the saved one.
    Other lines in the file are kept as they are.
    """
    lines = env_file.read_text().splitlines() if env_file.exists() else []
    for key in KEYS:
        index = next((i for i, line in enumerate(lines) if line.startswith(f"{key}=")), None)
        value = ask(key, index is not None and lines[index] != f"{key}=").strip()
        if not value:
            continue
        if index is None:
            lines.append(f"{key}={value}")
        else:
            lines[index] = f"{key}={value}"
    env_file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("".join(f"{line}\n" for line in lines))
    env_file.chmod(0o600)  # an existing file keeps its old mode through os.open
