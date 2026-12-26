import datetime as dt
import io
import json
import zipfile

import pytest

from patrimoine.cli import _build_source
from patrimoine.collect import wanted
from patrimoine.loader import load_sources
from patrimoine.sources.euronext import EuronextSecuritiesSource
from patrimoine.sources.securities import SecurityRoute
from patrimoine.valuation import Money, PriceUnavailable

ISIN, FUND = "FR0000000001", "LU0000000002"
SATURDAY = dt.datetime(2026, 12, 5, 6, 0, tzinfo=dt.UTC)
COLUMNS = ("TradingDateTime,MifidInstrumentID,MifidPrice,MifidPriceNotation,MifidCurrency,MmtMarketMechanism,"
           "MmtNegotiationIndicator,MmtModificationIndicator,MmtBenchMarkIndicator,MmtContributionToPrice,Venue,"
           "MissingPrice")


def trade(at, price, isin=ISIN, **over):
    row = {"TradingDateTime": at + ":00.000000Z", "MifidInstrumentID": isin, "MifidPrice": price,
           "MifidPriceNotation": "MONE", "MifidCurrency": "EUR", "MmtMarketMechanism": "1", "Venue": "XPAR",
           "MissingPrice": "", **over}
    return ",".join(f'"{row.get(c, "-")}"' for c in COLUMNS.split(","))


def trades(*rows):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("Trades.csv", "(c) a notice, with commas\n\n" + "\n\n".join([COLUMNS, *rows]) + "\n")
    return out.getvalue()


STOCKS = trades(trade("2026-12-04T16:35", "12.5"), trade("2026-12-04T09:00", "11"), trade("2026-12-03T16:35", "10"),
                trade("2026-12-04T16:50", "99", MmtMarketMechanism="4"),
                trade("2026-12-04T16:50", "98", MmtModificationIndicator="CANC"),
                trade("2026-12-04T16:50", "97", Venue="XMLX"))
FUNDS = trades(trade("2026-12-04T16:35", "55", isin=FUND))


class Site:
    def __init__(self, stocks=STOCKS, funds=FUNDS):
        self.files, self.asked = {"EQUITIES": stocks, "ETFS_FUNDS": funds}, []

    def __call__(self, kind, city):
        self.asked.append((kind, city))
        if isinstance(self.files[kind], Exception):
            raise self.files[kind]
        return self.files[kind]


def source(tmp_path, site, now=SATURDAY, symbol=f"PAR.{ISIN}", currency=""):
    routes = {"ACME": SecurityRoute(symbol, currency, "euronext"), "FUND": SecurityRoute(f"PAR.{FUND}", "", "euronext")}
    return EuronextSecuritiesSource(routes, tmp_path / "cache", site, lambda: now)


def test_the_close_is_the_last_ordinary_trade_and_has_its_day(tmp_path):
    site = Site()
    src = source(tmp_path, site)
    assert src.unit_price("ACME") == Money(12.5, "EUR")
    assert src.origin("ACME") == ("Euronext", dt.date(2026, 12, 4))
    assert site.asked == [("EQUITIES", "PAR")]
    assert src.unit_price("FUND") == Money(55.0, "EUR") and len(site.asked) == 2


@pytest.mark.parametrize(("hour", "price"), [((17, 14), 10.0), ((17, 15), 12.5)])
def test_a_day_still_trading_is_not_a_close(tmp_path, hour, price):
    now = dt.datetime(2026, 12, 4, *hour, tzinfo=dt.UTC)
    assert source(tmp_path, Site(), now).unit_price("ACME").amount == price


@pytest.mark.parametrize(("later", "asked"), [
    (dt.datetime(2026, 12, 7, 17, 14, tzinfo=dt.UTC), 0), (dt.datetime(2026, 12, 7, 17, 15, tzinfo=dt.UTC), 1)])
def test_the_file_is_asked_again_once_another_trading_day_is_over(tmp_path, later, asked):
    source(tmp_path, Site()).unit_price("ACME")
    site = Site()
    assert source(tmp_path, site, later).unit_price("ACME").amount == 12.5
    assert len(site.asked) == asked


@pytest.mark.parametrize("kept", ["{", "[]", '{"v": 2}', '{"v": 1, "read_at": "x", "closes": {}}'])
def test_a_kept_file_that_cannot_be_read_is_asked_again(tmp_path, kept):
    path = tmp_path / "cache" / "euronext-par-equities.json"
    path.parent.mkdir()
    path.write_text(kept, encoding="utf-8")
    site = Site()
    assert source(tmp_path, site).unit_price("ACME").amount == 12.5 and len(site.asked) == 1
    assert json.loads(path.read_text(encoding="utf-8"))["v"] == 1


@pytest.mark.parametrize("site", [Site(OSError("down")), Site(b"<html>"), Site(trades(), trades()),
                                  Site(trades(trade("2026-12-04T16:35", "0")), trades())])
def test_no_close_fails_loud(tmp_path, site):
    with pytest.raises(PriceUnavailable, match="Euronext"):
        source(tmp_path, site).unit_price("ACME")


def test_another_symbol_or_currency_fails_loud_and_an_unmapped_title_is_left_to_the_others(tmp_path):
    for over in ({"symbol": "ACME.PA"}, {"symbol": f"XXX.{ISIN}"}, {"currency": "USD"}):
        with pytest.raises(PriceUnavailable):
            source(tmp_path, Site(), **over).unit_price("ACME")
    with pytest.raises(KeyError):
        source(tmp_path, Site()).unit_price("OTHER")


def test_sources_yaml_names_the_venue_and_stooq_stays_the_default(tmp_path):
    (tmp_path / "prices.yaml").write_text("{}\n", encoding="utf-8")
    path = tmp_path / "sources.yaml"
    path.write_text(f"securities:\n  AAPL: {{symbol: AAPL.US}}\n  ACME: {{venue: euronext, symbol: PAR.{ISIN}}}\n",
                    encoding="utf-8")
    assert wanted(load_sources(path)) == {"AAPL": ("stooq:AAPL.US", "USD"), "ACME": (f"euronext:PAR.{ISIN}", "EUR")}
    recent = f"{dt.datetime.now(dt.UTC) - dt.timedelta(days=2):%Y-%m-%dT%H:%M}"
    src = _build_source(tmp_path, False, securities_fetch=lambda _: "Symbol,Close\nAAPL.US,180.5\n",
                        euronext=Site(trades(trade(recent, "12.5"))))
    assert (src.unit_price("AAPL").amount, src.unit_price("ACME").amount) == (180.5, 12.5)
    assert src.provenance == {"AAPL": "securities", "ACME": "Euronext"}
    path.write_text("securities:\n  X: {venue: other, symbol: X}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="venue"):
        load_sources(path)
