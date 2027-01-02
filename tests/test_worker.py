"""The engine kept loaded (patrimoine.worker) answers as the command line does, one request after another."""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

from patrimoine.cli import main
from patrimoine.worker import serve

FIXTURES = Path(__file__).parent / "fixtures"


def ask(*requests: dict) -> list[dict]:
    out = io.StringIO()
    serve(io.StringIO("".join(json.dumps(r) + "\n" for r in requests)), out)
    ready, *answers = [json.loads(x) for x in out.getvalue().splitlines()]
    assert ready == {"ready": True}
    return answers


def test_same_answers_as_the_command_line_then_the_next_request(tmp_path, capsys):
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    argv = ["api", "summary", "--data", str(tmp_path), "--offline", "--at", "2026-06-30"]
    assert main(argv) == 0
    alone = capsys.readouterr().out
    goal = {"id": "g1", "label": "Été", "target_net_worth_eur": 200000, "by": "2030-12-31"}
    stdin = sys.stdin
    bad_flag, missing, write, read, summary = ask(
        {"argv": ["api", "no-such-verb"]},
        {"argv": ["api", "goals", "--data", str(tmp_path / "none"), "--offline"]},
        {"argv": ["api", "goal-set", "--data", str(tmp_path)], "stdin": json.dumps(goal)},
        {"argv": ["api", "goals", "--data", str(tmp_path), "--offline"]},
        {"argv": argv},
    )
    assert bad_flag["code"] == 2 and "no-such-verb" in bad_flag["err"]
    assert missing["code"] == 2 and "missing file" in missing["err"] and missing["out"] == ""
    assert write["code"] == 0
    assert "Été" in read["out"]  # the file just written is read again: nothing is kept between two requests
    assert summary == {"code": 0, "out": alone, "err": ""}
    assert sys.stdin is stdin


def test_an_unforeseen_error_is_answered_and_the_worker_goes_on(monkeypatch):
    def broken(argv):
        raise RuntimeError("broken")

    monkeypatch.setattr("patrimoine.worker.main", broken)
    first, second = ask({"argv": []}, {"argv": []})
    assert first["code"] == second["code"] == 1
    assert first["err"].strip().endswith("RuntimeError: broken")
