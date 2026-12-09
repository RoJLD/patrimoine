"""The v1 engine (spec-patrimoine-app-v1 §6): data home, snapshots and history, currency split, loans, income,
goals and the JSON API. Invented data only."""

import datetime as dt
import io
import json
import os
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import old_formats
from patrimoine.api import run
from patrimoine.cli import main
from patrimoine.consolidate import consolidate
from patrimoine.datahome import data_home, write_atomic
from patrimoine.formats import FormatTooNew
from patrimoine.income import Goal, IncomeRecord, load_goals, load_income, monthly, progress
from patrimoine.loans import Loan, add_months, load_loans
from patrimoine.model import Liability
from patrimoine.snapshots import (
    capture,
    history,
    load_snapshot,
    load_snapshots,
    save_snapshot,
    value,
)
from patrimoine.valuation import DictPriceSource, Money, StaticFx

FIXTURES = Path(__file__).parent / "fixtures"
PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_A": Money(300000.0, "EUR"),
})
DAY = dt.date(2026, 6, 30)


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        shutil.copy(FIXTURES / name, d / name)
    return d


def _loan(**kw):
    base = {"id": "sci_loan", "entity_id": "sci", "label": "Prêt", "principal": 100000.0,
            "annual_rate": 0.03, "months": 240, "start": dt.date(2026, 1, 15)}
    return Loan(**{**base, **kw})


# --- data home ---------------------------------------------------------------------------------------------------

def test_data_home_takes_the_flag_then_the_env_then_the_brain_home(tmp_path):
    assert data_home(tmp_path / "x", env={"PATRIMOINE_DATA": "y"}) == tmp_path / "x"
    assert data_home(None, env={"PATRIMOINE_DATA": "y"}) == Path("y")
    assert data_home(None, env={"BRAIN_HOME": "b"}) == Path("b") / "app-data" / "patrimoine"
    assert data_home(None, env={}) == Path.home() / ".brain" / "app-data" / "patrimoine"


def test_an_atomic_write_that_fails_keeps_the_old_file(tmp_path, faults):
    target = tmp_path / "f.yaml"
    write_atomic(target, "old")
    faults.fail(os, "replace")
    with pytest.raises(OSError):
        write_atomic(target, "new")
    assert target.read_text(encoding="utf-8") == "old"


# --- loans -------------------------------------------------------------------------------------------------------

def test_add_months_clamps_to_the_months_last_day():
    assert add_months(dt.date(2026, 1, 31), 1) == dt.date(2026, 2, 28)
    assert add_months(dt.date(2026, 11, 15), 3) == dt.date(2027, 2, 15)


def test_a_loan_pays_a_constant_amount_and_its_schedule_ends_at_zero():
    loan = _loan()
    assert loan.payment() == pytest.approx(554.60, abs=0.01)
    rows = loan.schedule()
    assert len(rows) == 240 and rows[-1]["remaining"] == 0.0
    assert sum(r["principal"] for r in rows) == pytest.approx(100000.0, abs=0.5)   # 240 roundings
    assert rows[0]["date"] == "2026-02-15"


def test_the_principal_left_follows_the_payments_due():
    loan = _loan()
    assert loan.remaining(dt.date(2026, 2, 14)) == 100000.0           # no payment due yet
    assert loan.payments_made(dt.date(2026, 2, 15)) == 1
    assert loan.remaining(dt.date(2027, 1, 20)) == pytest.approx(loan.schedule()[11]["remaining"], abs=0.05)
    assert loan.remaining(dt.date(2046, 1, 15)) == 0.0
    flat = _loan(annual_rate=0.0, months=10, principal=1000.0)
    assert flat.remaining(dt.date(2026, 6, 15)) == 500.0


def test_a_loan_refuses_a_rate_given_in_percent():
    with pytest.raises(ValueError):
        _loan(annual_rate=3.0)


def test_loans_yaml_of_a_newer_format_is_refused(tmp_path):
    p = tmp_path / "loans.yaml"
    p.write_text("v: 2\nloans: []\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        load_loans(p)
    assert load_loans(tmp_path / "absent.yaml") == []


# --- snapshots and history ---------------------------------------------------------------------------------------

def test_a_snapshot_freezes_the_prices_it_was_taken_with(synthetic_group):
    snap = capture(synthetic_group, DAY, PRICES, {})
    assert {ln.instrument: ln.price for ln in snap.lines}["BTC"] == 60000.0
    assert all(ln.price_date == DAY and ln.price_source == "manuel" for ln in snap.lines)
    assert value(synthetic_group, snap, "alex").net_worth_eur == pytest.approx(151000.0)


def test_history_never_moves_when_todays_prices_do(synthetic_group):
    first = capture(synthetic_group, DAY, PRICES, {})
    later_prices = DictPriceSource({**PRICES.prices, "BTC": Money(30000.0, "EUR")})
    second = capture(synthetic_group, dt.date(2026, 7, 31), later_prices, {})
    points = history(synthetic_group, [second, first], "alex")
    assert [p["date"] for p in points] == ["2026-06-30", "2026-07-31"]
    assert points[0]["net_worth_eur"] == 151000.0
    assert points[1]["net_worth_eur"] == 151000.0 - 0.5 * 30000.0


def test_a_snapshot_freezes_the_groups_liabilities_unless_given_its_own(synthetic_group):
    assert [x.id for x in capture(synthetic_group, DAY, PRICES, {}).liabilities] == ["sci_loan"]
    assert capture(synthetic_group, DAY, PRICES, {}, liabilities=[]).liabilities == []


def test_a_loan_becomes_the_snapshots_liability_unless_listed(synthetic_group):
    snap = capture(synthetic_group, DAY, PRICES, {}, liabilities=[])
    loan = _loan(id="sci_loan2")
    with_loan = value(synthetic_group, snap, "alex", [loan])
    assert with_loan.liabilities_eur == pytest.approx(0.6 * loan.remaining(DAY))
    listed = snap.model_copy(update={"liabilities": [Liability(id="sci_loan2", entity_id="sci", label="x",
                                                                amount=1000.0)]})
    assert value(synthetic_group, listed, "alex", [loan]).liabilities_eur == pytest.approx(600.0)


def test_snapshots_round_trip_and_a_newer_file_is_never_overwritten(synthetic_group, tmp_path):
    snap = capture(synthetic_group, DAY, PRICES, {})
    path = save_snapshot(tmp_path, snap)
    assert path.name == "2026-06-30.yaml"
    assert load_snapshot(path) == snap
    assert [s.date for s in load_snapshots(tmp_path)] == [DAY]
    path.write_text("v: 2\ndate: 2026-06-30\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        save_snapshot(tmp_path, snap)
    assert "v: 2" in path.read_text(encoding="utf-8")


def test_capture_fails_loud_on_an_unknown_account_or_a_missing_fx_rate(synthetic_group):
    with pytest.raises(ValueError, match="unknown account"):
        capture(synthetic_group, DAY, PRICES, {}, lines=[{"account_id": "ghost", "instrument": "EUR",
                                                          "quantity": 1.0, "asset_class": "cash"}])
    usd = [{"account_id": "holding_cto", "instrument": "MSFT", "quantity": 1.0, "asset_class": "equity",
            "price": 400.0, "currency": "USD"}]
    with pytest.raises(KeyError, match="USD"):
        capture(synthetic_group, DAY, PRICES, {}, lines=usd)
    snap = capture(synthetic_group, DAY, PRICES, {"USD": 0.9}, lines=usd)
    assert snap.fx == {"USD": 0.9} and snap.lines[0].price_source == "manuel"


def test_the_consolidated_split_by_currency(synthetic_group):
    prices = DictPriceSource({**PRICES.prices, "AAPL": Money(200.0, "USD")})
    r = consolidate(synthetic_group, "alex", prices, StaticFx({"USD": 0.9}))
    assert r.by_currency["USD"] == pytest.approx(50 * 200.0 * 0.9)
    assert sum(r.by_currency.values()) == pytest.approx(r.gross_assets_eur)


# --- income and goals --------------------------------------------------------------------------------------------

def test_income_is_weighted_by_ownership_by_month(synthetic_group):
    recs = [IncomeRecord(date=dt.date(2026, 3, 5), entity_id="sci", kind="rent", amount=1000.0),
            IncomeRecord(date=dt.date(2026, 3, 20), entity_id="alex", kind="dividend", amount=50.0, currency="USD"),
            IncomeRecord(date=dt.date(2026, 4, 1), entity_id="alex", kind="interest", amount=10.0)]
    months = monthly(recs, synthetic_group, "alex", StaticFx({"USD": 0.9}))
    assert [m["month"] for m in months] == ["2026-03", "2026-04"]
    assert months[0]["total_eur"] == pytest.approx(600.0 + 45.0)
    assert months[0]["by_entity"]["sci"] == 1000.0
    with pytest.raises(ValueError, match="unknown entity"):
        monthly([IncomeRecord(date=DAY, entity_id="ghost", kind="other", amount=1.0)], synthetic_group, "alex",
                StaticFx({}))


def test_a_goal_gives_its_gap_and_the_constant_growth_that_closes_it():
    g = Goal(id="g1", label="Objectif", target_net_worth_eur=200000.0, by=dt.date(2027, 6, 30))
    p = progress(g, 150000.0, dt.date(2026, 6, 30))
    assert p["gap_eur"] == 50000.0 and p["months_left"] == 12 and not p["reached"]
    assert p["monthly_amount_eur"] == pytest.approx(4166.67)
    assert (1 + p["monthly_rate"]) ** 12 == pytest.approx(200000 / 150000, rel=1e-5)
    assert progress(g, 250000.0, dt.date(2026, 6, 30))["reached"] is True


# --- the old formats' fixtures -----------------------------------------------------------------------------------

@pytest.mark.parametrize("fmt", ["snapshot", "loans", "income", "goals"])
def test_todays_reader_reads_each_formats_older_files(fmt, synthetic_group):
    files = old_formats(fmt)
    assert files, f"fixtures/formats/{fmt}/v1/older.yaml is missing"
    for f in files:
        if fmt == "snapshot":
            assert load_snapshot(f).lines
        elif fmt == "loans":
            assert load_loans(f)
        elif fmt == "income":
            assert load_income(f)
        else:
            assert load_goals(f)


# --- the JSON API ------------------------------------------------------------------------------------------------

def test_api_summary_from_the_group_when_no_snapshot_exists(data):
    doc = run("summary", data, offline=True, today=DAY)
    assert doc["from"] == "group.yaml" and doc["net_worth_eur"] == 151000.0
    assert doc["by_currency"] == {"EUR": 241000.0}
    assert "pas un conseil" in doc["note"]


def test_api_snapshot_add_then_summary_history_and_allocation(data):
    body = io.StringIO(json.dumps({"date": "2026-05-31"}))
    added = run("snapshot-add", data, offline=True, today=DAY, stdin=body)
    assert added["file"] == "snapshots/2026-05-31.yaml" and added["net_worth_eur"] == 151000.0
    lines = [{"account_id": "alex_bank", "instrument": "EUR", "quantity": 25000.0, "asset_class": "cash",
              "price": 1.0}]
    run("snapshot-add", data, offline=True, today=DAY,
        stdin=io.StringIO(json.dumps({"date": "2026-06-30", "lines": lines, "liabilities": []})))
    summary = run("summary", data, offline=True, today=DAY)
    assert summary["from"] == "snapshot" and summary["as_of"] == "2026-06-30"
    assert summary["net_worth_eur"] == 25000.0
    points = run("history", data, today=DAY)["points"]
    assert [p["net_worth_eur"] for p in points] == [151000.0, 25000.0]
    alloc = run("allocation", data, offline=True, today=DAY)
    assert alloc["weights"]["by_asset_class"] == {"cash": 1.0}
    assert {d["asset_class"] for d in alloc["drift"]} >= {"cash", "equity"}


def test_api_loans_income_goals(data):
    (data / "loans.yaml").write_text(yaml.safe_dump({"v": 1, "loans": [
        {"id": "l1", "entity_id": "sci", "label": "Prêt", "principal": 1200.0, "annual_rate": 0.0, "months": 12,
         "start": "2026-01-01"}]}), encoding="utf-8")
    (data / "income.yaml").write_text(yaml.safe_dump({"v": 1, "income": [
        {"date": "2026-02-01", "entity_id": "alex", "kind": "dividend", "amount": 10.0}]}), encoding="utf-8")
    (data / "goals.yaml").write_text(yaml.safe_dump({"v": 1, "goals": [
        {"id": "g", "label": "Cible", "target_net_worth_eur": 200000.0, "by": "2027-06-30"}]}), encoding="utf-8")
    loans = run("loans", data, today=DAY, schedule=True)["loans"]
    # five payments due by 30 June (1 February to 1 June)
    assert loans[0]["remaining"] == 700.0 and loans[0]["payments_made"] == 5 and len(loans[0]["schedule"]) == 12
    assert run("income", data, today=DAY)["months"][0]["total_eur"] == 10.0
    goal = run("goals", data, offline=True, today=DAY)["goals"][0]
    # the group's net worth less the SCI loan's principal left (60 % held): 151000 - 0.6 * 700
    assert goal["net_worth_eur"] == pytest.approx(151000.0 - 420.0)


def test_api_refuses_an_unknown_verb(data):
    with pytest.raises(ValueError, match="unknown verb"):
        run("trade", data)


def test_cli_api_prints_json_and_reads_the_data_home_from_the_env(data, monkeypatch, capsys):
    monkeypatch.setenv("PATRIMOINE_DATA", str(data))
    assert main(["api", "summary", "--offline", "--at", "2026-06-30"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["root_id"] == "alex" and doc["as_of"] == "2026-06-30"
