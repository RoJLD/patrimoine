"""The person's answers on the exchanges between their apps, for an app in Python (the kit's links/node.ts writes them).

``linked_root("garden", "kitchen", "garden/harvest")`` is the folder the exchange goes through, or None when the person did
not allow it: then nothing is written and nothing is read. Ask before each write and each read. No answer, a damaged file
and a newer format are a no. Python's own library alone; copy this file into the app as it is.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

VERSION = 1
MAX_BYTES = 1024 * 1024
APP = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TOPIC = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*")


def links_file() -> Path:
    """One place per account, however the app was started."""
    return Path(os.environ.get("BRAIN_HOME") or Path.home() / ".brain") / "app-links.json"


def _usable(a: object) -> bool:
    return (isinstance(a, dict) and all(isinstance(a.get(k), str) for k in ("from", "to", "topic", "at"))
            and bool(APP.fullmatch(a["from"])) and bool(APP.fullmatch(a["to"])) and bool(TOPIC.fullmatch(a["topic"]))
            and isinstance(a.get("allowed"), bool))


def _answers(path: Path) -> tuple[Path, dict[tuple[str, str, str], bool]] | None:
    """The folder and each exchange's answer, or None when the file is not there or cannot be believed whole."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8")) if path.stat().st_size <= MAX_BYTES else None
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(raw, dict) or type(raw.get("v")) is not int or raw["v"] != VERSION:
        return None
    links, folder = raw.get("links"), raw.get("folder")
    if not isinstance(links, list) or not all(map(_usable, links)) or not isinstance(folder, str) or not Path(folder).is_absolute():
        return None
    said = {(a["from"], a["to"], a["topic"]): a["allowed"] for a in links}
    return (Path(folder), said) if len(said) == len(links) else None  # two answers to one question: neither is believed


def linked_root(giver: str, reader: str, topic: str, file: Path | None = None) -> Path | None:
    answers = _answers(file or links_file())
    return answers[0] if answers and answers[1].get((giver, reader, topic)) else None
