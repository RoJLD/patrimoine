"""The months the budget app writes in the common folder. Invented data only."""

import json

import pytest

from patrimoine.budget import FILE, savings


@pytest.fixture
def hub(tmp_path, allow):
    allow(tmp_path, ("budget", "patrimoine", "budget/mois"))
    return tmp_path


def month(name, saved, **kw):
    return {"month": name, "compartment": "perso", "currency": "EUR", "income": 1000 + saved, "expenses": 1000, "net": saved, "complete": True} | kw


def put(hub, *records, **kw):
    path = hub / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"v": 1, "topic": "budget/mois", "owner": "budget", "usage": "personal",
                                "written_at": "2027-01-02T08:00:00Z", "records": list(records), **kw}), encoding="utf-8")


def test_nothing_without_the_budget_app(hub):
    assert savings() is None


def test_nothing_is_read_without_a_yes(hub, brain_home, allow):
    put(hub, month("2026-11", 100))
    assert savings()["average_net_eur"] == 100.0
    allow(hub, ("budget", "patrimoine", "budget/mois"), allowed=False)
    assert savings() is None
    (brain_home / "app-links.json").unlink()
    assert savings() is None


def test_the_last_six_complete_personal_months_are_averaged(hub):
    put(hub, *[month(f"2026-{m:02d}", m * 10) for m in range(5, 12)], month("2026-12", 9999, complete=False),
        month("2026-11", 5000, compartment="business"))
    s = savings()
    assert (s["problem"], s["averaged"], s["average_net_eur"], s["average_expenses_eur"]) == (
        None, [f"2026-{m:02d}" for m in range(11, 5, -1)], 85.0, 1000.0)
    assert (s["months"][0]["month"], len(s["months"])) == ("2026-12", 8)


def test_no_complete_month_gives_no_average(hub):
    put(hub, month("2026-12", 1, complete=False))
    assert savings()["average_net_eur"] is None


@pytest.mark.parametrize(("records", "change", "why"), [
    ([month("2026-11", 1)], {"v": 2}, "newer-format"), ([month("2026-11", 1)], {"owner": "etl"}, "invalid"),
    ([month("2026-13", 1)], {}, "invalid"), ([month("2026-11", 1, currency="USD")], {}, "invalid"),
    ([month("2026-11", 1, net="1")], {}, "invalid"), (["x"], {}, "invalid"),
    ([month("2026-11", 1), month("2026-11", 2)], {}, "invalid")])
def test_a_file_that_cannot_be_used_says_why_and_gives_nothing(hub, records, change, why):
    put(hub, *records, **change)
    s = savings()
    assert (s["problem"], s["months"], s["average_net_eur"]) == (why, [], None)
