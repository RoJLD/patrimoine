"""A file set beside an account's lines, then the lines kept merged (verbs import-read and snapshot-add). All invented."""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import shutil
from pathlib import Path

import pytest
import yaml

from patrimoine.api import run
from patrimoine.snapshots import load_snapshots

HERE = Path(__file__).parent / "fixtures"
TODAY = dt.date(2026, 1, 20)
SHARES = "Nom;ISIN;Quantité;PRU;Cours;Valorisation;Devise\n"


@pytest.fixture
def data(tmp_path) -> Path:
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        shutil.copy(HERE / name, tmp_path / name)
    return tmp_path


def call(data: Path, verb: str, body: dict) -> dict:
    return run(verb, data, offline=True, today=TODAY, stdin=io.StringIO(json.dumps(body)))


def seed(data: Path, day: str = "2026-01-10") -> None:
    lines = [{"account_id": "alex_pea", "instrument": "CW8", "quantity": 100, "asset_class": "equity", "price": 20, "cost_basis": 1500},
             {"account_id": "alex_pea", "instrument": "OLD", "quantity": 5, "asset_class": "equity", "price": 10},
             {"account_id": "alex_pea", "instrument": "EUR", "quantity": 50, "asset_class": "cash", "price": 1},
             {"account_id": "alex_bank", "instrument": "Livret", "quantity": 900, "asset_class": "cash", "price": 1},
             {"account_id": "holding_cto", "instrument": "CW8", "quantity": 10, "asset_class": "equity", "price": 20}]
    call(data, "snapshot-add", {"date": day, "lines": lines, "liabilities": []})
    routes = {"securities": {"CW8": {"venue": "euronext", "symbol": "PAR.FR0000000010"}}, "crypto": {}}
    (data / "sources.yaml").write_text(yaml.safe_dump(routes), encoding="utf-8")


def look(data: Path, text: str, account: str = "alex_pea", **more) -> dict:
    return call(data, "import-read", {"account_id": account, "content": base64.b64encode(text.encode()).decode(), **more})


def by_name(doc: dict) -> dict[str, dict]:
    return {r["line"]["instrument"]: r for r in doc["rows"]}


def keep(data: Path, doc: dict, *names: str) -> dict:
    return call(data, "snapshot-add", {"date": doc["date"], "merge": True, "lines": [by_name(doc)[n]["line"] for n in names]})


def files(data: Path) -> dict[str, bytes]:
    return {p.relative_to(data).as_posix(): p.read_bytes() for p in data.rglob("*") if p.is_file()}


def test_reading_a_file_writes_nothing_and_says_what_would_change(data):
    seed(data)
    before = files(data)
    doc = look(data, SHARES + "WORLD FUND;FR0000000010;120;16,00;25,00;3 000,00;EUR\nNEW ONE;FR0000000002;3;10,00;12,00;36,00;EUR\n")
    assert files(data) == before
    rows = by_name(doc)
    assert {k: r["change"] for k, r in rows.items()} == {"CW8": "changed", "NEW ONE": "new", "OLD": "gone"}
    assert rows["CW8"]["line"] == {"account_id": "alex_pea", "instrument": "CW8", "quantity": 120, "asset_class": "equity",
                                   "price_source": "relevé CSV", "price": 25, "currency": "EUR", "cost_basis": 1920, "isin": "FR0000000010"}
    assert rows["CW8"]["before"]["quantity"] == 100
    assert rows["OLD"]["line"]["quantity"] == 0
    assert rows["NEW ONE"]["line"]["isin"] == "FR0000000002"
    assert (doc["date"], doc["base"], doc["file_date"]) == ("2026-01-20", "2026-01-10", None)


def test_the_lines_kept_are_merged_and_the_others_stay(data):
    seed(data)
    doc = look(data, SHARES + "WORLD FUND;FR0000000010;120;16,00;25,00;3 000,00;EUR\nNEW ONE;FR0000000002;3;10,00;12,00;36,00;EUR\n")
    keep(data, doc, "CW8", "NEW ONE")
    lines = {(ln.account_id, ln.instrument): ln for ln in load_snapshots(data)[-1].lines}
    assert (lines["alex_pea", "CW8"].quantity, lines["alex_pea", "CW8"].cost_basis) == (120, 1920)
    assert lines["alex_pea", "OLD"].quantity == 5       # not ticked: it stays
    assert lines["alex_bank", "Livret"].quantity == 900
    # the same fund in another account takes the same price, not the quantity
    assert (lines["holding_cto", "CW8"].quantity, lines["holding_cto", "CW8"].price) == (10, 25)


def test_two_balances_in_euros_keep_their_own_day(data):
    seed(data)
    doc = look(data, "Date;Libellé;Montant;Solde\n18/01/2026;A;10,00;60,00\n")
    keep(data, doc, "EUR")
    line = {"account_id": "alex_bank", "instrument": "EUR", "quantity": 1, "asset_class": "cash", "price": 1, "price_date": "2026-01-12"}
    call(data, "snapshot-add", {"merge": True, "lines": [line]})
    days = {ln.account_id: ln.price_date.isoformat() for ln in load_snapshots(data)[-1].lines if ln.instrument == "EUR"}
    assert days == {"alex_pea": "2026-01-18", "alex_bank": "2026-01-12"}


def test_one_instrument_typed_at_a_new_price_no_longer_breaks_the_snapshot(data):
    seed(data)
    line = {"account_id": "alex_pea", "instrument": "CW8", "quantity": 100, "asset_class": "equity", "price": 30}
    call(data, "snapshot-add", {"date": "2026-01-15", "merge": True, "lines": [line]})
    assert {ln.price for ln in load_snapshots(data)[-1].lines if ln.instrument == "CW8"} == {30}
    assert run("summary", data, offline=True, today=TODAY)["complete"]


def test_two_prices_for_one_instrument_are_refused_before_anything_is_written(data):
    lines = [{"account_id": a, "instrument": "CW8", "quantity": 1, "asset_class": "equity", "price": p}
             for a, p in (("alex_pea", 1), ("holding_cto", 2))]
    with pytest.raises(ValueError, match="two prices"):
        call(data, "snapshot-add", {"date": "2026-01-15", "lines": lines})
    assert load_snapshots(data) == []


def test_the_code_of_a_title_finds_its_line_at_the_next_file(data):
    seed(data)
    isin = "FR0000000028"
    keep(data, look(data, SHARES + f"NAME ONE;{isin};3;10,00;12,00;36,00;EUR\n"), "NAME ONE")
    again = by_name(look(data, SHARES + f"ANOTHER NAME;{isin};3;10,00;13,00;39,00;EUR\n"))
    assert again["NAME ONE"]["change"] == "same"
    # a later change by the form, which knows no code, keeps it
    line = {"account_id": "alex_pea", "instrument": "NAME ONE", "quantity": 2, "asset_class": "equity", "price": 12}
    call(data, "snapshot-add", {"merge": True, "lines": [line]})
    assert next(ln.isin for ln in load_snapshots(data)[-1].lines if ln.instrument == "NAME ONE") == isin


def test_a_mistyped_code_is_said_and_not_kept(data):
    seed(data)
    row = by_name(look(data, SHARES + "X;FR0000000003;1;1,00;1,00;1,00;EUR\n"))["X"]
    assert "isin" in row["notes"] and "isin" not in row["line"]


def test_two_titles_of_one_name_are_two_lines(data):
    seed(data)
    doc = look(data, SHARES + "FUND;FR0000000003;1;1,00;1,00;1,00;EUR\nFUND;FR0000000004;2;1,00;1,00;2,00;EUR\n")
    assert {"FUND", "FR0000000004"} <= set(by_name(doc))
    twice = by_name(look(data, SHARES + "FUND;FR0000000003;1;1,00;1,00;1,00;EUR\nFUND;FR0000000003;3;2,00;1,00;3,00;EUR\n"))
    assert (twice["FUND"]["line"]["quantity"], twice["FUND"]["line"]["cost_basis"]) == (4, 7)
    assert "twice" in twice["FUND"]["notes"]


def test_a_purchase_at_a_cost_the_file_does_not_say_is_asked(data):
    seed(data)
    row = by_name(look(data, "Nom;ISIN;Quantité;Cours\nWORLD FUND;FR0000000010;120;25,00\n"))["CW8"]
    assert "cost-asked" in row["notes"] and row["line"]["cost_basis"] is None
    sold = by_name(look(data, "Nom;ISIN;Quantité;Cours\nWORLD FUND;FR0000000010;50;25,00\n"))["CW8"]
    assert "cost_basis" not in sold["line"]   # the merge keeps its share


def test_a_price_missing_or_that_disagrees_is_said(data):
    seed(data)
    rows = by_name(look(data, SHARES + "WORLD FUND;FR0000000010;100;;;;EUR\nBOND;FR0000000005;1000;;99,50;995,00;EUR\n"
                        "NO PRICE;FR0000000006;1;;;;EUR\nVALUE;FR0000000007;4;;;10,00;EUR\nUS;US0000000008;1;5,00;6,00;;USD\n"))
    assert "old-price" in rows["CW8"]["notes"] and rows["CW8"]["line"]["price_date"] == "2026-01-10"
    assert "value" in rows["BOND"]["notes"]
    assert "no-price" in rows["NO PRICE"]["notes"] and "price" not in rows["NO PRICE"]["line"]
    assert rows["VALUE"]["line"]["price"] == 2.5 and "price-from-value" in rows["VALUE"]["notes"]
    assert rows["US"]["line"]["currency"] == "USD" and "cost-currency" in rows["US"]["notes"]


def test_a_bank_balance_goes_to_the_account_s_one_cash_line(data):
    seed(data)
    doc = look(data, "Date;Libellé;Montant;Solde\n14/01/2026;A;10,00;910,00\n", "alex_bank")
    (row,) = doc["rows"]
    assert (row["change"], row["line"]["instrument"], row["line"]["quantity"]) == ("changed", "Livret", 910)
    assert (doc["file_date"], doc["date"], row["line"]["price_date"]) == ("2026-01-14", "2026-01-14", "2026-01-14")
    keep(data, doc, "Livret")
    assert [s.date.isoformat() for s in load_snapshots(data)] == ["2026-01-10", "2026-01-14"]


def test_a_file_older_than_the_last_snapshot_goes_into_that_one_unless_told(data):
    seed(data)
    text = "Date;Libellé;Montant;Solde\n05/01/2026;A;10,00;910,00\n"
    assert look(data, text, "alex_bank")["date"] == "2026-01-10"
    told = look(data, text, "alex_bank", date="2026-01-05")
    assert (told["date"], told["base"]) == ("2026-01-05", None)


def test_a_balance_the_file_does_not_say_is_asked(data):
    seed(data)
    doc = look(data, "Date;Libellé;Montant\n14/01/2026;A;10,00\n", "alex_bank")
    assert doc["notes"] == ["no-balance"]
    assert doc["rows"][0]["line"]["quantity"] is None and "quantity-asked" in doc["rows"][0]["notes"]


def test_a_file_of_several_accounts_asks_which_one(data):
    seed(data)
    text = "dateOp;label;amount;accountNum;accountbalance\n2026-01-10;A;-1,00;00001111;100.50\n2026-01-11;B;-2,00;00002222;200.25\n"
    doc = look(data, text, "alex_bank")
    assert (doc["why"], [s["hint"] for s in doc["statements"]], doc["rows"]) == ("choose", ["1111", "2222"], [])
    assert look(data, text, "alex_bank", statement=1)["rows"][0]["line"]["quantity"] == 200.25
    with pytest.raises(ValueError, match="2 account"):
        look(data, text, "alex_bank", statement=2)


def test_a_file_not_read_says_why_and_its_titles_alone(data):
    seed(data)
    doc = look(data, "Alpha;Beta\nsecret;12\n")
    assert doc["why"] == "unknown-columns" and "secret" not in json.dumps(doc)
    with pytest.raises(ValueError, match="base64"):
        call(data, "import-read", {"account_id": "alex_pea", "content": "é"})
    with pytest.raises(ValueError, match="unknown account"):
        look(data, "x", "nobody")


def test_a_first_import_starts_from_the_accounts_alone(data):
    doc = look(data, SHARES + "CW8;FR0000000010;100;15,00;25,00;2 500,00;EUR\n")
    assert (doc["base"], by_name(doc)["CW8"]["change"]) == (None, "same")
    assert keep(data, doc, "CW8")["merged_into"] is None
