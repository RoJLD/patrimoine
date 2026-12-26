"""Where the real data live: outside the repo (spec-patrimoine-app-v1 §5, PA-4).

``--data`` names any folder (the tests' fixtures); without it, ``PATRIMOINE_DATA``; without it,
``<BRAIN_HOME>/app-data/patrimoine`` (``BRAIN_HOME`` else ``~/.brain``), the brain's ``app-data`` store
(class confidential, sealed backups). The repo itself never holds real figures.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

ENV = "PATRIMOINE_DATA"


def data_home(explicit: str | Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    """The data folder: ``explicit``, else ``$PATRIMOINE_DATA``, else ``<BRAIN_HOME>/app-data/patrimoine``."""
    if explicit:
        return Path(explicit)
    env = os.environ if env is None else env
    if env.get(ENV):
        return Path(env[ENV])
    brain_home = Path(env["BRAIN_HOME"]) if env.get("BRAIN_HOME") else Path.home() / ".brain"
    return brain_home / "app-data" / "patrimoine"


def write_atomic(path: Path, text: str, private: bool = False) -> None:
    """Write ``text`` to ``path`` through a temporary file and a rename: a reader never sees half a file. ``private``:
    readable by its owner alone, from its first byte (Linux and macOS; Windows keeps the folder's rights)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    if private:
        tmp.unlink(missing_ok=True)
        tmp.touch(mode=0o600)
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
