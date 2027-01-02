"""The exchanges with the owner's other apps: the engine and the server ask the same questions. Invented data only."""

import re
from pathlib import Path

from patrimoine import budget, positions


def test_the_server_declares_the_exchanges_the_engine_makes():
    source = (Path(__file__).resolve().parents[1] / "src" / "server" / "links.ts").read_text(encoding="utf-8")
    declared = re.findall(r'from: (?:"([^"]+)"|APP), to: (?:"([^"]+)"|APP), topic: "([^"]+)"', source)
    assert {(a or "patrimoine", b or "patrimoine", t) for a, b, t in declared} == {
        ("budget", "patrimoine", budget.TOPIC),
        ("patrimoine", positions.READER, positions.TOPIC),
        ("patrimoine", positions.READER, positions.HOLDINGS_TOPIC)}
