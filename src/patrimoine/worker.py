"""The engine kept loaded for the app's server (``src/server/engine.ts``): one request a line, one answer a line.

A request is ``{"argv": [...], "stdin": "..."}``, its answer ``{"code", "out", "err"}``: what ``patrimoine <argv>`` would
have exited with and written. Its first line, ``{"ready": true}``, says the modules are loaded. It runs the command line itself, so an answer is the same either way; only the loading of
the modules is saved (seconds on a busy Windows computer). Private to the server of the same commit, no public contract.
It ends with its standard input, so never outlives the server.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import traceback
from typing import IO

from .cli import main


def answer(line: str) -> dict:
    """What the command line answers to one request."""
    req = json.loads(line)
    out, err, stdin = io.StringIO(), io.StringIO(), sys.stdin
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        sys.stdin = io.StringIO(req.get("stdin") or "")
        try:
            code = main(req["argv"])
        except SystemExit as e:  # argparse, on a bad flag
            code = e.code if isinstance(e.code, int) else 1
        except Exception:  # noqa: BLE001 - as an exit would: the traceback, and its last line for the page
            traceback.print_exc()
            code = 1
        finally:
            sys.stdin = stdin
    return {"code": code, "out": out.getvalue(), "err": err.getvalue()}


def serve(lines: IO[str], out: IO[str]) -> None:
    out.write('{"ready": true}\n')
    out.flush()
    while line := lines.readline():
        out.write(json.dumps(answer(line)) + "\n")
        out.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
