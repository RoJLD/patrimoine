"""Fixtures of the tests: the invented group (model.synthetic_group) and the harness of the brain's project template:
a virtual clock, fault injection and the fixtures of the old formats. The code under test takes its clock and its I/O
as parameters, so that a test sets them: no test sleeps, reads the real time or needs a real failure."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import aqueduc
import pytest

from patrimoine.model import synthetic_group as _synthetic_group


class Web:
    """The price sites, invented: ``answers`` holds an answer by a piece of its address. Nothing else is reachable."""

    def __init__(self):
        self.answers: dict[str, bytes] = {}
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        for piece, answer in self.answers.items():
            if piece in url:
                return answer
        raise OSError("no network in a test")

    def pair(self, symbol: str, price: float) -> None:
        now = int(dt.datetime.now(dt.UTC).timestamp() * 1000)
        self.answers[f"symbol={symbol}"] = json.dumps({"symbol": symbol, "lastPrice": str(price), "closeTime": now}).encode()

    def ecb(self, day: dt.date, **per_euro: float) -> None:
        rows = [f"{cur},{day.isoformat()},{rate}" for cur, rate in per_euro.items()]
        self.answers["data-api.ecb.europa.eu"] = "\n".join(["CURRENCY,TIME_PERIOD,OBS_VALUE", *rows]).encode()


@pytest.fixture(autouse=True)
def web(monkeypatch) -> Web:
    """No test reaches a price site: the readers get invented answers, or none."""
    site = Web()
    monkeypatch.setattr("patrimoine.sources.embedded.WEB", aqueduc.Direct(get=site, sleep=lambda _: None))
    return site


@pytest.fixture(autouse=True)
def brain_home(tmp_path_factory, monkeypatch) -> Path:
    """The folder of the owner's answers to the apps, empty: no test reads the ones of the computer it runs on."""
    home = tmp_path_factory.mktemp("brain")
    monkeypatch.setenv("BRAIN_HOME", str(home))
    return home


@pytest.fixture
def allow(brain_home):
    """The owner's answers as the kit writes them: ``allow(folder, (giver, reader, topic), ...)`` says yes to these alone."""
    def write(folder, *links, allowed: bool = True) -> None:
        said = [{"from": a, "to": b, "topic": t, "allowed": allowed, "at": "2027-01-02T09:00:00.000Z"} for a, b, t in links]
        (brain_home / "app-links.json").write_text(json.dumps({"v": 1, "folder": str(folder), "links": said}), encoding="utf-8")
    return write


@pytest.fixture
def synthetic_group():
    return _synthetic_group()


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class Clock:
    """A virtual clock: it moves only when a test moves it."""

    def __init__(self, start: dt.datetime):
        self._now = start

    def now(self) -> dt.datetime:
        return self._now

    def advance(self, **delta) -> dt.datetime:
        """Move it by ``delta`` (``hours=1``, ``days=2``...), and return the new time."""
        self._now += dt.timedelta(**delta)
        return self._now


@pytest.fixture
def clock() -> Clock:
    """2026-01-01 00:00 UTC, moved by ``clock.advance(...)``."""
    return Clock(dt.datetime(2026, 1, 1, tzinfo=dt.UTC))


class Faults:
    """Fault injection: a function of a module or an object fails, at once or after some calls, for one test."""

    def __init__(self, monkeypatch):
        self._mp = monkeypatch

    def fail(self, owner, attr: str, error: BaseException | None = None, after: int = 0) -> None:
        """``owner.attr`` raises ``error`` (an OSError by default) from its call number ``after + 1`` on."""
        real, calls = getattr(owner, attr), [0]
        error = error or OSError(f"injected fault: {attr}")

        def faulty(*args, **kwargs):
            calls[0] += 1
            if calls[0] > after:
                raise error
            return real(*args, **kwargs)

        self._mp.setattr(owner, attr, faulty)


@pytest.fixture
def faults(monkeypatch) -> Faults:
    return Faults(monkeypatch)


def old_formats(fmt: str) -> list[Path]:
    """The files the older writers of a format left (``fixtures/formats/<format>/v<N>/older.*``), for its reader."""
    return sorted((FIXTURES / "formats" / fmt).glob("v*/older.*"))
