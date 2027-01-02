"""The reserve, the retirement and the tax return's list. Invented data only."""

import datetime as dt
import io
import json
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import old_formats
from patrimoine.api import run
from patrimoine.formats import FormatTooNew
from patrimoine.personal import Personal, load_personal, retirement

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = dt.date(2027, 1, 2)


@pytest.fixture
def data(tmp_path):
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    return tmp_path


def _write(data, verb, **body):
    return run(verb, data, offline=True, today=TODAY, stdin=io.StringIO(json.dumps(body)))


def _view(data):
    return run("personal", data, offline=True, today=TODAY)


def test_the_reserve_counts_the_bank_cash_of_the_person_alone(data):
    _write(data, "snapshot-add", date="2026-12-31")
    _write(data, "personal-set", monthly_expenses_eur=2000, reserve_months=12)
    r = _view(data)["reserve"]
    assert (r["accounts"], r["cash_eur"], r["months_covered"]) == (["Cash"], 20000.0, 10.0)
    assert (r["target_eur"], r["gap_eur"], r["as_of"]) == (24000.0, 4000.0, "2026-12-31")


def test_before_any_snapshot_the_reserve_reads_the_group_s_cash_and_saves_nothing(data):
    r = _view(data)["reserve"]
    assert (r["cash_eur"], r["as_of"]) == (20000.0, TODAY.isoformat())
    assert not list((data / "snapshots").glob("*.yaml"))
    group = data / "group.yaml"
    group.write_text(group.read_text(encoding="utf-8").replace("instrument: EUR,", "instrument: LIVRET,"), encoding="utf-8")
    assert _view(data)["reserve"]["cash_eur"] is None   # a line without its price: said, not guessed


def test_cash_in_another_currency_is_counted_at_the_snapshot_s_rate(data):
    _write(data, "snapshot-add", date="2026-12-31", lines=[
        {"account_id": "alex_bank", "instrument": "USD", "quantity": 1000, "asset_class": "cash", "price": 1, "currency": "USD"}])
    rate = yaml.safe_load((data / "fx.yaml").read_text(encoding="utf-8"))
    usd = (rate.get("rates") or rate)["USD"]
    assert _view(data)["reserve"]["cash_eur"] == pytest.approx(1000 * usd, abs=0.01)


@pytest.mark.parametrize("born, age, asked", [
    ((1961, 9, 1), (62, 3), 169), ((1964, 12, 31), (62, 9), 170), ((1965, 3, 31), (62, 9), 170),
    ((1965, 4, 1), (63, 0), 171), ((1966, 6, 1), (63, 3), 172), ((1968, 12, 31), (63, 9), 172),
    ((1969, 1, 1), (64, 0), 172), ((1990, 5, 10), (64, 0), 172)])
def test_each_generation_has_its_age_and_its_quarters(born, age, asked):
    r = retirement(Personal(birth_date=dt.date(*born)), TODAY)
    assert ((r["legal_age"]["years"], r["legal_age"]["months"]), r["quarters_asked"]) == (age, asked)


def test_the_quarters_left_and_those_at_the_legal_age():
    r = retirement(Personal(birth_date=dt.date(1990, 5, 10), quarters=40, quarters_on=dt.date(2026, 12, 31)), TODAY)
    assert (r["legal_on"], r["full_rate_on"], r["quarters_left"]) == ("2054-05-10", "2057-05-10", 132)
    assert r["quarters_at_legal"] == 40 + 109   # 328 whole months


def test_a_retirement_that_cannot_be_told_says_why():
    assert retirement(Personal(), TODAY)["reason"] == "no-birth-date"
    assert retirement(Personal(birth_date=dt.date(1961, 8, 31)), TODAY)["reason"] == "older-generation"


def test_the_tax_return_keeps_last_year_s_income_of_the_person(data):
    for day, entity, kind, amount in (("2026-03-20", "alex", "dividend", 45), ("2026-09-20", "alex", "dividend", 5),
                                      ("2026-12-31", "alex", "interest", 12.5), ("2025-12-31", "alex", "dividend", 99),
                                      ("2027-01-01", "alex", "dividend", 99), ("2026-04-01", "sci", "rent", 1000)):
        _write(data, "income-add", date=day, entity_id=entity, kind=kind, amount=amount)
    t = _view(data)["tax_return"]
    assert t["year"] == 2026
    assert t["income"] == [{"kind": "dividend", "total_eur": 50.0, "box": "2DC"},
                           {"kind": "interest", "total_eur": 12.5, "box": "2TR"}]
    checks = {c["id"]: c["accounts"] for c in t["checks"]}
    assert checks["crypto-sold"] == ["BTC wallet"] and checks["pea-withdrawal"] == ["PEA"]
    assert "securities-sold" not in checks and "rents" not in checks   # the holding's and the SCI's, not the person's


def test_a_field_is_kept_until_null_clears_it_and_what_is_not_known_stays(data):
    shutil.copy(old_formats("personal")[0], data / "personal.yaml")
    _write(data, "personal-set", reserve_months=6, birth_date=None)
    raw = yaml.safe_load((data / "personal.yaml").read_text(encoding="utf-8"))
    assert raw == {"v": 1, "personal": {"monthly_expenses_eur": 2000.0, "reserve_months": 6.0, "quarters": 40,
                                        "note": "kept as written"}}
    _write(data, "personal-set", quarters=41)
    assert load_personal(data / "personal.yaml").quarters_on == TODAY


@pytest.mark.parametrize("body", [{"monthly_expenses_eur": 0}, {"reserve_months": -1}, {"quarters": 301},
                                  {"birth_date": "2027-01-02"}, {"quarters_on": "2027-01-03"}, {"salary": 1}])
def test_a_wrong_entry_is_refused_and_nothing_is_written(data, body):
    with pytest.raises(ValueError):
        _write(data, "personal-set", **body)
    assert not (data / "personal.yaml").exists()


def test_a_newer_file_is_refused_and_a_company_has_no_personal_view(data):
    with pytest.raises(ValueError, match="not a person"):
        run("personal", data, root="holding", offline=True, today=TODAY)
    (data / "personal.yaml").write_text("v: 2\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        _write(data, "personal-set", reserve_months=3)
