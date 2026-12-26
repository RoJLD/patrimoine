"""The prices and rates Patrimoine reads by itself (Aqueduc's readers, embedded), and the figures when one is missing.
Invented data only, no network."""

import datetime as dt
import io
import json
import multiprocessing
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml

from patrimoine.api import run
from patrimoine.cli import main
from patrimoine.loader import load_sources
from patrimoine.market import price_source, rates
from patrimoine.snapshots import load_snapshots
from patrimoine.sources import embedded
from patrimoine.valuation import Money, PriceUnavailable, ProvenanceSource

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = dt.datetime.now(dt.UTC).date()
YESTERDAY = TODAY - dt.timedelta(days=1)
ISIN = "FR0000000001"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.delenv("HUB_DATA", raising=False)
    d = tmp_path / "data"
    d.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        shutil.copy(FIXTURES / name, d / name)
    prices = yaml.safe_load((d / "prices.yaml").read_text(encoding="utf-8"))
    prices["AAPL"] = {"amount": 180.0, "currency": "USD"}
    (d / "prices.yaml").write_text(yaml.safe_dump(prices), encoding="utf-8")
    routes(d, crypto={"BTC": {"venue": "binance", "symbol": "BTC/EUR"}})
    return d


def routes(data, **kinds):
    (data / "sources.yaml").write_text(yaml.safe_dump(kinds), encoding="utf-8")


def call(verb, data, body=None, **kw):
    return run(verb, data, stdin=io.StringIO(json.dumps(body)) if body is not None else None, **kw)


def trades(price="12.5", currency="EUR"):
    row = {"TradingDateTime": f"{YESTERDAY}T16:35:00.000000Z", "MifidInstrumentID": ISIN, "MifidPrice": price,
           "MifidPriceNotation": "MONE", "MifidCurrency": currency, "MmtMarketMechanism": "1",
           "MmtNegotiationIndicator": "-", "MmtModificationIndicator": "-", "MmtBenchMarkIndicator": "-",
           "MmtContributionToPrice": "-", "Venue": "XPAR", "MissingPrice": ""}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("Trades.csv", "a notice\n" + ",".join(row) + "\n" + ",".join(row.values()) + "\n")
    return out.getvalue()


# --- the prices -----------------------------------------------------------------------------------------------------

def test_offline_and_without_routes_the_typed_prices_alone(data, web):
    assert not isinstance(price_source(data, offline=True), ProvenanceSource)
    (data / "sources.yaml").unlink()
    assert not isinstance(price_source(data, offline=False), ProvenanceSource)


def test_a_crypto_and_a_share_are_priced_by_the_app_alone(data, web):
    routes(data, crypto={"BTC": {"venue": "binance", "symbol": "BTC/EUR"}},
           securities={"ACME": {"venue": "euronext", "symbol": f"PAR.{ISIN}"}, "AAPL": {"symbol": "AAPL.US"}})
    web.pair("BTCEUR", 50000.0)
    web.answers["/EQUITIES/"] = trades()
    src = price_source(data, False, stooq=lambda _: "Symbol,Close\nAAPL.US,321\n")
    assert src.unit_price("BTC") == Money(50000.0, "EUR")
    assert src.unit_price("ACME") == Money(12.5, "EUR")
    assert src.unit_price("AAPL") == Money(321.0, "USD")
    assert src.unit_price("CW8").currency == "EUR"
    assert src.provenance == {"BTC": "Binance", "ACME": "Euronext", "AAPL": "securities", "CW8": "manuel"}
    assert src.dates["ACME"] == YESTERDAY
    asked = len(web.asked)
    assert price_source(data, False).unit_price("ACME").amount == 12.5
    assert len(web.asked) == asked   # kept in the data home: a page opened again asks nothing


@pytest.mark.parametrize(("route", "why"), [
    ({"crypto": {"X": {"venue": "binance", "symbol": "BTC/EUR"}}}, "binance:BTC/EUR"),
    ({"crypto": {"X": {"venue": "kraken", "symbol": "BTC/EUR"}}}, "no source of that name"),
    ({"securities": {"X": {"venue": "euronext", "symbol": f"PAR.{ISIN}", "currency": "USD"}}}, "is in EUR, not USD"),
])
def test_a_mapped_instrument_without_a_price_never_takes_the_typed_one(data, web, route, why):
    routes(data, **route)
    (data / "prices.yaml").write_text("X: {amount: 1, currency: EUR}\n", encoding="utf-8")
    web.answers["/EQUITIES/"] = trades()
    with pytest.raises(PriceUnavailable, match=why):
        price_source(data, False).unit_price("X")


def test_a_folder_that_takes_no_file_still_gives_prices(data, web):
    (data / "cache").write_text("a file in its place")
    web.pair("BTCEUR", 50000.0)
    assert price_source(data, False).unit_price("BTC").amount == 50000.0


def _hold(data, held, release):
    import sqlite3
    lock = sqlite3.connect(data / "cache" / "aqueduc.lock", isolation_level=None)
    lock.execute("BEGIN EXCLUSIVE")
    held.set()
    release.wait(10)


def test_two_processes_ask_one_after_the_other(data, web, monkeypatch):
    (data / "cache").mkdir()
    ctx = multiprocessing.get_context("spawn")
    held, release = ctx.Event(), ctx.Event()
    other = ctx.Process(target=_hold, args=(data, held, release))
    other.start()
    assert held.wait(10)
    web.pair("BTCEUR", 50000.0)
    started = []
    monkeypatch.setattr(embedded.aqueduc, "prices", lambda *_, **__: started.append(release.is_set()))
    monkeypatch.setattr(embedded, "WAIT", 0.2)
    embedded.ask(["binance:BTC/EUR"], data)     # waited, then asked all the same
    release.set()
    other.join()
    monkeypatch.setattr(embedded, "WAIT", 10.0)
    embedded.ask(["binance:BTC/EUR"], data)
    assert started == [False, True]


# --- the rates ------------------------------------------------------------------------------------------------------

def test_the_ecb_rate_comes_first_then_the_owners_own(data, web):
    web.ecb(YESTERDAY, USD=1.25)
    (data / "fx.yaml").write_text("USD: 0.5\nSEK: 0.1\n", encoding="utf-8")
    fx = rates(data, offline=False)
    assert fx.to_eur(100.0, "USD") == pytest.approx(80.0)
    assert fx.to_eur(100.0, "SEK") == pytest.approx(10.0)
    assert fx.used == {"USD": {"rate": 0.8, "source": "BCE, taux de référence", "date": YESTERDAY.isoformat()},
                       "SEK": {"rate": 0.1, "source": "fx.yaml", "date": None}}
    with pytest.raises(KeyError, match="no FX rate for 'USDT'"):
        fx.to_eur(1.0, "USDT")
    assert rates(data, offline=True)["USD"] == 0.5


def test_with_the_ecb_silent_the_owners_rate_and_all_in_euros_nothing_is_asked(data, web):
    fx = rates(data, offline=False)
    assert fx.to_eur(3.0, "EUR") == 3.0 and web.asked == []
    assert fx["USD"] == 0.9 and fx.used["USD"]["source"] == "fx.yaml"


# --- a line without a price -----------------------------------------------------------------------------------------

def test_the_figures_still_show_without_the_line_that_has_no_price(data, web):
    out = call("summary", data)       # the group's 0.5 BTC, and Binance down
    assert out["complete"] is False
    assert [x["name"] for x in out["unpriced"]] == ["BTC"] and "binance:BTC/EUR" in out["unpriced"][0]["reason"]
    assert "BTC" not in out["provenance"] and "crypto" not in out["by_asset_class"]
    web.pair("BTCEUR", 60000.0)
    shutil.rmtree(data / "cache")
    whole = call("summary", data)
    assert whole["complete"] is True and whole["unpriced"] == []
    assert whole["net_worth_eur"] - out["net_worth_eur"] == pytest.approx(30000.0)
    assert whole["provenance"]["BTC"] == {"source": "Binance", "date": TODAY.isoformat()}
    assert whole["rates"]["USD"]["source"] == "fx.yaml"


def test_a_line_or_a_debt_without_a_rate_is_named_too(data, web):
    (data / "fx.yaml").unlink()
    group = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    group["liabilities"].append({"id": "margin", "entity_id": "alex", "label": "Marge", "amount": 10.0, "currency": "CHF"})
    (data / "group.yaml").write_text(yaml.safe_dump(group), encoding="utf-8")
    web.pair("BTCEUR", 60000.0)
    out = call("allocation", data)
    assert {x["name"] for x in out["unpriced"]} == {"AAPL", "margin"} and out["complete"] is False
    assert all("no FX rate" in x["reason"] for x in out["unpriced"])
    assert call("goals", data)["complete"] is False


def test_a_snapshot_is_never_frozen_short_of_a_line(data, web, capsys):
    routes(data, crypto={"BTC": {"venue": "binance", "symbol": "BTC/EUR"}},
           securities={"CW8": {"venue": "euronext", "symbol": f"PAR.{ISIN}"}})
    with pytest.raises(PriceUnavailable, match="nothing saved.*BTC: .*CW8: "):
        call("snapshot-add", data, {})
    assert load_snapshots(data) == []
    assert main(["tax", "--data", str(data)]) == 2
    assert "nothing computed" in capsys.readouterr().err


def test_a_snapshot_keeps_who_gave_its_rate_and_the_next_ones_its_own(data, web):
    web.pair("BTCEUR", 60000.0)
    web.ecb(YESTERDAY, USD=1.25)
    day = "2026-05-31"
    call("snapshot-add", data, {"date": day})
    said = {"USD": {"source": "BCE, taux de référence", "date": YESTERDAY.isoformat()}}
    assert load_snapshots(data)[0].fx == {"USD": 0.8} and load_snapshots(data)[0].fx_from == said
    web.answers.clear()
    shutil.rmtree(data / "cache")
    (data / "fx.yaml").unlink()
    line = {"account_id": "alex_bank", "instrument": "EUR", "quantity": 1.0, "asset_class": "cash", "price": 1.0}
    call("snapshot-add", data, {"date": "2026-06-30", "merge": True, "lines": [line]})
    assert load_snapshots(data)[1].fx_from == said      # no rate today: the last one frozen, with its own day
    out = call("summary", data)
    assert out["complete"] is True and out["rates"]["USD"] == {"rate": 0.8, **said["USD"]}


def test_the_command_line_says_what_is_missing(data, web, capsys):
    assert main(["consolidate", "--data", str(data)]) == 0
    out = capsys.readouterr().out
    assert "INCOMPLET" in out and "binance:BTC/EUR" in out and "1 USD = 0.9 EUR : fx.yaml" in out
    assert json.loads((data / "report.json").read_text(encoding="utf-8"))["complete"] is False


def test_the_file_of_routes_still_reads(data):
    assert load_sources(FIXTURES / "sources.yaml").crypto["BTC"].symbol == "BTC/USDT"


# --- today's prices -------------------------------------------------------------------------------------------------

def test_a_refresh_prices_the_mapped_lines_again_and_keeps_the_typed_ones(data, web):
    web.pair("BTCEUR", 50000.0)
    web.ecb(YESTERDAY, USD=1.25)
    call("snapshot-add", data, {"date": "2026-05-31"})
    web.pair("BTCEUR", 60000.0)
    web.ecb(YESTERDAY, USD=1.6)
    shutil.rmtree(data / "cache")
    out = call("snapshot-refresh", data, {}, today=TODAY)
    assert (out["refreshed"], out["kept"], out["merged_into"]) == (["BTC"], [], "2026-05-31")
    before, after = load_snapshots(data)
    old, new = ({ln.instrument: ln for ln in s.lines} for s in (before, after))
    assert after.date == TODAY and (old["BTC"].price, new["BTC"].price) == (50000.0, 60000.0)
    assert new["BTC"].cost_basis == old["BTC"].cost_basis and new["BTC"].price_date == TODAY
    assert new["APPT_A"] == old["APPT_A"] and after.liabilities == before.liabilities
    assert (before.fx, after.fx) == ({"USD": 0.8}, {"USD": 0.625})


def test_a_silent_source_keeps_its_last_price_and_date_and_says_so(data, web):
    routes(data, crypto={"BTC": {"venue": "binance", "symbol": "BTC/EUR"}},
           securities={"CW8": {"venue": "euronext", "symbol": f"PAR.{ISIN}"}})
    web.pair("BTCEUR", 50000.0)
    web.answers["/EQUITIES/"] = trades()
    call("snapshot-add", data, {"date": "2026-05-31"})
    shutil.rmtree(data / "cache")
    del web.answers["/EQUITIES/"]
    web.pair("BTCEUR", 60000.0)
    out = call("snapshot-refresh", data, {}, today=TODAY)
    assert out["refreshed"] == ["BTC"] and [k["name"] for k in out["kept"]] == ["CW8"]
    cw8 = next(ln for ln in load_snapshots(data)[-1].lines if ln.instrument == "CW8")
    assert (cw8.price, cw8.price_source, cw8.price_date) == (12.5, "Euronext", YESTERDAY)


def test_a_refresh_that_would_change_nothing_saves_nothing(data, web):
    web.pair("BTCEUR", 50000.0)
    call("snapshot-add", data, {"date": "2026-05-31"})
    web.answers.clear()
    shutil.rmtree(data / "cache")
    with pytest.raises(PriceUnavailable, match="nothing saved.*BTC"):
        call("snapshot-refresh", data, {}, today=TODAY)
    with pytest.raises(ValueError, match="offline"):
        call("snapshot-refresh", data, {}, today=TODAY, offline=True)
    (data / "sources.yaml").unlink()
    line = {"account_id": "alex_bank", "instrument": "EUR", "quantity": 1.0, "asset_class": "cash", "price": 1.0}
    call("snapshot-add", data, {"date": "2026-05-31", "lines": [line]})
    with pytest.raises(ValueError, match="no line has a price source"):
        call("snapshot-refresh", data, {}, today=TODAY)
    assert len(load_snapshots(data)) == 1


def test_a_first_refresh_freezes_the_groups_positions(data, web):
    web.pair("BTCEUR", 50000.0)
    assert call("snapshot-refresh", data, {}, today=TODAY)["lines"] == 5


# --- the source chosen from the page ----------------------------------------------------------------------------------

REAL = "FR0000000010"     # an invented ISIN whose check digit is right


def test_a_source_is_set_and_its_price_shown_the_file_typed_by_hand_kept(data, web):
    (data / "sources.yaml").write_text(
        "# mine\nsecurities:\n  AAPL: {symbol: AAPL.US, currency: USD}\ncrypto:\nnote: x\n", encoding="utf-8")
    web.pair("BTCEUR", 50000.0)
    out = call("source-set", data, {"instrument": "BTC", "venue": "binance", "symbol": ""}, today=TODAY)
    assert (out["ref"], out["price"], out["currency"], out["price_source"]) == ("binance:BTC/EUR", 50000.0, "EUR", "Binance")
    assert out["reason"] is None and len(web.asked) == 1      # AAPL's source is not asked
    assert yaml.safe_load((data / "sources.yaml").read_text(encoding="utf-8")) == {
        "securities": {"AAPL": {"symbol": "AAPL.US", "currency": "USD"}},
        "crypto": {"BTC": {"venue": "binance", "symbol": "BTC/EUR"}}, "note": "x"}
    assert load_sources(data / "sources.yaml").securities["AAPL"].venue == "stooq"


def test_an_instrument_has_one_source_or_none(data, web):
    out = call("source-set", data, {"instrument": "BTC", "venue": "euronext", "symbol": f"par.{REAL}"}, today=TODAY)
    assert out["price"] is None and out["ref"] in out["reason"]      # saved, and why it has no price
    said = yaml.safe_load((data / "sources.yaml").read_text(encoding="utf-8"))
    assert said == {"securities": {"BTC": {"venue": "euronext", "symbol": f"PAR.{REAL}"}}, "crypto": {}}
    assert call("source-set", data, {"instrument": "BTC", "venue": None}, today=TODAY)["ref"] is None
    assert load_sources(data / "sources.yaml").securities == {}


@pytest.mark.parametrize(("body", "why"), [
    ({"instrument": "XYZ", "venue": "binance"}, "unknown instrument"),
    ({"instrument": "BTC", "venue": "kraken", "symbol": "BTC"}, "not 'kraken'"),
    ({"instrument": "BTC", "venue": ["binance"]}, "price source is"),
    ({"instrument": "BTC"}, "gives its venue"),
    ({"instrument": "BTC", "venue": "binance", "symbol": "BTC-EUR"}, "not a crypto's code"),
    ({"instrument": "CW8", "venue": "euronext", "symbol": "PAR.FR0000000015"}, "check its twelve characters"),
    ({"instrument": "CW8", "venue": "euronext", "symbol": f"XXX.{REAL}"}, "not a city"),
    ({"instrument": "CW8", "venue": "stooq", "symbol": "AAPL"}, "its market"),
    ({"instrument": "CW8", "venue": "stooq", "symbol": "AAPL.US", "currency": "dollar"}, "three letters"),
])
def test_a_wrong_source_is_refused_and_the_file_left_as_it_was(data, web, body, why):
    before = (data / "sources.yaml").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=why):
        call("source-set", data, body, today=TODAY)
    assert (data / "sources.yaml").read_text(encoding="utf-8") == before and web.asked == []


def test_collect_lists_what_may_have_a_source(data):
    routes(data, crypto={"BTC": {"venue": "binance", "symbol": "BTC/EUR"}, "OLD": {"venue": "binance", "symbol": "OLD/EUR"}})
    assert call("collect", data)["instruments"] == [
        {"name": "AAPL", "asset_class": "equity", "ref": None}, {"name": "BTC", "asset_class": "crypto", "ref": "binance:BTC/EUR"},
        {"name": "CW8", "asset_class": "equity", "ref": None}, {"name": "OLD", "asset_class": None, "ref": "binance:OLD/EUR"}]


def test_a_source_chosen_is_told_to_aqueduc(data, web, tmp_path, monkeypatch):
    monkeypatch.setenv("HUB_DATA", str(tmp_path))
    (data / "collect.yaml").write_text("v: 1\nmode: delegated\n", encoding="utf-8")
    call("source-set", data, {"instrument": "CW8", "venue": "euronext", "symbol": f"PAR.{REAL}"}, today=TODAY)
    wants = json.loads((tmp_path / "patrimoine/shared/wants/marche/cours.json").read_text(encoding="utf-8"))
    assert wants["refs"] == ["binance:BTC/EUR", f"euronext:PAR.{REAL}"]
