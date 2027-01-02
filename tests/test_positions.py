"""The shares told to the owner's other apps, in the common folder. Invented data only."""

import datetime as dt
import io
import json
import os
import shutil
from pathlib import Path

import pytest

from patrimoine.api import run
from patrimoine.loader import load_group
from patrimoine.positions import FILE, HOLDINGS_FILE, share

FIXTURES = Path(__file__).parent / "fixtures"
DAY = dt.date(2026, 6, 30)


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        shutil.copy(FIXTURES / name, d / name)
    monkeypatch.setenv("PATRIMOINE_DATA", str(d))
    return d


@pytest.fixture
def hub(tmp_path, monkeypatch):
    root = tmp_path / "hub"
    root.mkdir()
    monkeypatch.setenv("HUB_DATA", str(root))
    return root


def call(verb, data, body=None):
    return run(verb, data, offline=True, today=DAY, stdin=io.StringIO(json.dumps(body)) if body else None)


def merge(data, account, instrument, quantity, **kw):
    line = {"account_id": account, "instrument": instrument, "quantity": quantity, "asset_class": "equity", "price": 10.0}
    return call("snapshot-add", data, {"merge": True, "lines": [{**line, **kw}]})


def records(hub):
    return json.loads((hub / FILE).read_text(encoding="utf-8"))["records"]


def test_the_shares_of_the_securities_accounts_and_nothing_else(data, hub):
    (data / "sources.yaml").write_text("securities:\n  AAPL: {symbol: AAPL.US}\n", encoding="utf-8")
    call("accounts", data)
    doc = json.loads((hub / FILE).read_text(encoding="utf-8"))
    assert {k: doc[k] for k in ("v", "topic", "owner", "usage")} == {
        "v": 1, "topic": "patrimoine/positions", "owner": "patrimoine", "usage": "personal"}
    assert doc["written_at"].endswith("Z")
    assert doc["records"] == [   # a line's whole cost, over its quantity; no cash, crypto, property nor account
        {"instrument": "CW8", "account_kind": "pea", "quantity": 100.0, "unit_cost": 15.0, "currency": "EUR"},
        {"instrument": "AAPL", "account_kind": "cto", "quantity": 50.0, "ref": "stooq:AAPL.US", "unit_cost": 120.0,
         "currency": "EUR"}]
    if os.name == "posix":
        assert (hub / FILE).stat().st_mode & 0o077 == 0


def test_the_file_follows_each_change_and_is_left_alone_without_one(data, hub):
    merge(data, "alex_pea", "CW8", 120.0, cost_basis=1800.0)
    assert [(r["quantity"], r["unit_cost"]) for r in records(hub)] == [(120.0, 15.0), (50.0, 120.0)]
    before = (hub / FILE).stat().st_mtime_ns
    call("accounts", data)
    assert (hub / FILE).stat().st_mtime_ns == before
    merge(data, "alex_pea", "CW8", 0)
    merge(data, "holding_cto", "AAPL", 0)
    assert records(hub) == []   # all sold: said, not left as it was


def test_no_file_for_a_first_empty_list(data, hub):
    call("snapshot-add", data, {"lines": [{"account_id": "alex_bank", "instrument": "EUR", "quantity": 1.0,
                                          "asset_class": "cash", "price": 1.0}]})
    assert list(hub.iterdir()) == []


@pytest.mark.parametrize("where", [None, "relative", "gone"])
def test_patrimoine_works_without_the_common_folder(data, tmp_path, monkeypatch, where):
    if where is None:
        monkeypatch.delenv("HUB_DATA", raising=False)
    else:
        monkeypatch.setenv("HUB_DATA", where if where == "relative" else str(tmp_path / where))
    assert merge(data, "alex_pea", "CW8", 1.0)["net_worth_eur"]
    assert call("accounts", data)["accounts"]
    assert not (tmp_path / "gone").exists()


def test_a_folder_that_refuses_the_file_fails_nothing(data, hub):
    (hub / "patrimoine").write_text("a file in the way", encoding="utf-8")
    assert merge(data, "alex_pea", "CW8", 1.0)["net_worth_eur"]


def test_another_data_folder_never_replaces_the_owners_positions(data, hub, tmp_path, monkeypatch):
    monkeypatch.setenv("PATRIMOINE_DATA", str(tmp_path / "home"))
    call("accounts", data)
    assert list(hub.iterdir()) == []


def told(hub):
    return json.loads((hub / HOLDINGS_FILE).read_text(encoding="utf-8"))


def test_the_crypto_and_the_securities_accounts_cash_are_told_and_no_bank_balance(data, hub):
    merge(data, "alex_pea", "EUR", 50.0, asset_class="cash", price=1.0)
    merge(data, "alex_crypto", "BTC", 0.5, asset_class="crypto", price=40000.0, cost_basis=10000.0)
    merge(data, "alex_crypto", "EURO", 20.0, asset_class="cash", price=1.0)
    doc = told(hub)
    assert (doc["v"], doc["topic"], doc["owner"], doc["covers"]) == (1, "patrimoine/avoirs", "patrimoine", ["cash", "crypto"])
    assert doc["records"] == [   # the bank's 20 000 € are not there
        {"kind": "cash", "account_kind": "pea", "amount": 50.0, "currency": "EUR"},
        {"kind": "crypto", "instrument": "BTC", "quantity": 0.5, "currency": "EUR", "price": 40000.0, "price_date": "2026-06-30",
         "unit_cost": 20000.0},
        {"kind": "crypto", "instrument": "EURO", "quantity": 20.0, "currency": "EUR", "price": 1.0, "price_date": "2026-06-30"}]
    assert {r["instrument"] for r in records(hub)} == {"CW8", "AAPL"}


def test_a_part_never_entered_is_not_covered_and_one_sold_stays_covered(data, hub):
    only = {"merge": False, "lines": [{"account_id": "alex_pea", "instrument": "CW8", "quantity": 1, "asset_class": "equity", "price": 10}]}
    call("snapshot-add", data, only)
    assert not (hub / HOLDINGS_FILE).exists()
    day = dt.date(2026, 7, 1)
    coin = {"account_id": "alex_crypto", "instrument": "BTC", "quantity": 1, "asset_class": "crypto", "price": 10}
    call("snapshot-add", data, {"merge": True, "lines": [coin]})
    assert told(hub)["covers"] == ["crypto"]
    sold = {"merge": True, "date": day.isoformat(), "lines": [{**coin, "quantity": 0}]}
    run("snapshot-add", data, offline=True, today=day, stdin=io.StringIO(json.dumps(sold)))
    assert (told(hub)["covers"], told(hub)["records"]) == (["crypto"], [])


def test_a_missing_rate_leaves_the_last_file(data, hub):
    merge(data, "alex_crypto", "BTC", 0.5, asset_class="crypto", price=10.0)
    before = told(hub)
    snap = next((data / "snapshots").glob("*.yaml"))
    snap.write_text(snap.read_text(encoding="utf-8").replace("price: 10.0\n  currency: EUR", "price: 10.0\n  currency: XXX"), encoding="utf-8")
    assert "XXX" in snap.read_text(encoding="utf-8")
    share(data, load_group(data / "group.yaml"))
    assert told(hub) == before


def test_a_stablecoin_is_told_among_the_cryptos(data, hub):
    merge(data, "alex_crypto", "USDC", 100.0, asset_class="stablecoin", price=0.9)
    assert [(r["kind"], r["instrument"]) for r in told(hub)["records"] if r["instrument"] == "USDC"] == [("crypto", "USDC")]
