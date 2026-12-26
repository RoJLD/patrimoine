"""Prices collected by Patrimoine or by Aqueduc (wi-patrimoine-etl-prices). Invented data only, no network."""

import datetime as dt
import io
import json
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import old_formats
from patrimoine import collect
from patrimoine.api import run
from patrimoine.collect import FeedPriceSource, common_root, load_mode, read_feed, set_mode, wanted
from patrimoine.formats import FormatTooNew
from patrimoine.loader import load_sources
from patrimoine.market import price_source, rates
from patrimoine.snapshots import load_snapshots
from patrimoine.valuation import Money, PriceUnavailable

FIXTURES = Path(__file__).parent / "fixtures"
NOW = dt.datetime.now(dt.UTC).replace(microsecond=0)
DAY = NOW.date()


def at(hours: float = 0) -> str:
    return (NOW + dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(ref="stooq:AAPL.US", **kw):
    return {"record_id": f"r-{ref}", "entity_id": ref, "source_family": "F10.close", "event_time": at(-20),
            "available_time": at(-19), "source": "Exemple", "usage": "personal", "ref": ref, "price": 210.0,
            "currency": "USD", **kw}


def put(root, records, usage="personal", **kw):
    path = root / "etl" / "shared" / usage / "marche" / "cours.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"v": 1, "topic": "marche/cours", "owner": "etl", "written_at": at(-1), "usage": usage,
            "records": records, **kw}
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "sources.yaml"):
        shutil.copy(FIXTURES / name, d / name)
    return d


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "common"
    r.mkdir()
    monkeypatch.setenv("HUB_DATA", str(r))
    return r


def call(verb, data, body=None):
    return run(verb, data, today=DAY, stdin=io.StringIO(json.dumps(body)) if body is not None else None)


def test_the_app_collects_by_itself_unless_told_otherwise(data):
    assert load_mode(data) == "own"
    assert set_mode(data, {"mode": "delegated"}) == load_mode(data) == "delegated"
    for bad in ({}, {"mode": "etl"}, {"mode": ["own"]}):
        with pytest.raises(ValueError, match="own or delegated"):
            set_mode(data, bad)
    assert load_mode(data) == "delegated"


def test_the_setting_keeps_what_it_does_not_know_and_refuses_a_newer_file(data):
    (data / "collect.yaml").write_text("v: 1\nmode: own\nnote: x\n", encoding="utf-8")
    set_mode(data, {"mode": "delegated"})
    assert yaml.safe_load((data / "collect.yaml").read_text(encoding="utf-8")) == {"v": 1, "note": "x", "mode": "delegated"}
    (data / "collect.yaml").write_text("v: 2\nmode: own\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        set_mode(data, {"mode": "own"})


def test_the_common_folder(tmp_path):
    assert common_root({}) is None
    assert common_root({"HUB_DATA": str(tmp_path)}) == tmp_path
    with pytest.raises(ValueError, match="full path"):
        common_root({"HUB_DATA": "data"})
    assert read_feed(None).why == "no-root"


def source(data, **kw):
    def never(*_):
        raise AssertionError("Patrimoine's own source was called")
    return price_source(data, False, stooq=kw.get("stooq", never))


def test_own_never_reads_the_feed(data, root, monkeypatch):
    put(root, [record()])
    monkeypatch.setattr("patrimoine.market.read_feed", lambda _: pytest.fail("read"))
    src = source(data, stooq=lambda _: "Symbol,Close\nAAPL.US,180.5\n")
    assert src.unit_price("AAPL") == Money(180.5, "USD")


def test_delegated_takes_the_etls_price_its_name_and_its_day(data, root):
    set_mode(data, {"mode": "delegated"})
    put(root, [record()])
    src = source(data)
    assert src.unit_price("AAPL") == Money(210.0, "USD")
    assert src.provenance["AAPL"] == "Aqueduc (Exemple)"
    assert src.dates["AAPL"] == (NOW - dt.timedelta(hours=20)).date()


def test_delegated_collects_by_itself_what_the_feed_lacks(data, root, web):
    set_mode(data, {"mode": "delegated"})
    put(root, [record()])
    web.pair("BTCUSDT", 60000.0)
    src = source(data)
    assert src.unit_price("AAPL").amount == 210.0
    assert src.unit_price("BTC") == Money(60000.0, "USDT")
    assert src.provenance["BTC"] == "Binance"
    assert src.unit_price("CW8") and src.provenance["CW8"] == "manuel"


def test_delegated_with_the_etl_stopped_works_as_before(data, root):
    set_mode(data, {"mode": "delegated"})
    src = source(data, stooq=lambda _: "Symbol,Close\nAAPL.US,180.5\n")
    assert src.unit_price("AAPL") == Money(180.5, "USD")
    assert src.provenance["AAPL"] == "securities"
    with pytest.raises(PriceUnavailable):
        source(data).unit_price("BTC")


def test_aqueduc_stays_in_front_for_the_prices_and_the_rates(data, root, web):
    set_mode(data, {"mode": "delegated"})
    put(root, [record(), record("binance:BTC/USDT", price=61000.0, currency="USDT")])
    put(root, [record("ecb:EUR/USD", price=1.25, source="BCE")], usage="open")
    web.pair("BTCUSDT", 1.0)
    web.ecb(DAY, USD=9.0)
    src, fx = source(data), rates(data, offline=False)
    assert src.unit_price("BTC").amount == 61000.0 and src.provenance["BTC"] == "Aqueduc (Exemple)"
    assert fx.to_eur(100.0, "USD") == pytest.approx(80.0)
    assert fx.used["USD"]["source"] == "Aqueduc (BCE)"
    assert web.asked == []


@pytest.mark.parametrize(("body", "why"), [
    ({"v": 2}, "newer-format"), ({"v": "1"}, "invalid"), ({"v": True}, "invalid"), ({"topic": "x"}, "invalid"), ({"usage": "open"}, "invalid"),
    ({"owner": "radar"}, "invalid"), ({"records": {}}, "invalid"), ({"written_at": "hier"}, "invalid"),
    ({"written_at": "2026-02-30T10:00:00Z"}, "invalid"), ({"written_at": at(-49)}, "stale"), ({"written_at": at(1)}, "ahead"),
])
def test_a_file_it_cannot_use_says_why(tmp_path, body, why):
    path = put(tmp_path, [record()])
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **body}), encoding="utf-8")
    assert read_feed(tmp_path, NOW).why == why


def test_an_unreadable_file_leaves_the_other(tmp_path):
    put(tmp_path, []).write_text("{", encoding="utf-8")
    assert read_feed(tmp_path, NOW).why == "invalid"
    put(tmp_path, [record(usage="open")], usage="open")
    assert list(read_feed(tmp_path, NOW).prices) == ["stooq:AAPL.US"]


def test_a_file_too_large_is_not_read(tmp_path, monkeypatch):
    put(tmp_path, [record()])
    monkeypatch.setattr(collect, "FEED_MAX_BYTES", 10)
    assert read_feed(tmp_path, NOW).why == "invalid"


@pytest.mark.parametrize("bad", [
    {"price": 0}, {"price": -1}, {"price": "210"}, {"price": True}, {"price": float("nan")}, {"price": float("inf")},
    {"currency": ""}, {"ref": None}, {"source": 3}, {"event_time": "2026-01-01"}, {"available_time": at(-30)},
    {"event_time": at(-24 * 8)}, {"event_time": at(2), "available_time": at(2)},
])
def test_a_price_it_cannot_trust_is_left_out(tmp_path, bad):
    put(tmp_path, [record(**bad), "x", record("kraken:BTC/EUR")])
    feed = read_feed(tmp_path, NOW)
    assert feed.why is None and list(feed.prices) == ["kraken:BTC/EUR"]


def test_the_latest_price_then_its_latest_correction(tmp_path):
    put(tmp_path, [record(price=3.0, available_time=at(-10)), record(price=2.0),
                   record(price=1.0, event_time=at(-40), available_time=at(-1))])
    assert read_feed(tmp_path, NOW).prices["stooq:AAPL.US"]["money"].amount == 3.0


def test_a_price_in_pence_is_not_one_in_pounds(tmp_path):
    put(tmp_path, [record("stooq:VOD.UK", currency="GBp", price=95.0)])
    feed = read_feed(tmp_path, NOW)
    with pytest.raises(KeyError):
        FeedPriceSource({"VOD": ("stooq:VOD.UK", "GBP")}, feed).unit_price("VOD")


def test_the_setting_tells_the_etl_public_references_alone(data, root):
    out = call("collect-set", data, {"mode": "delegated"})
    assert (out["told"], out["mode"], out["by_app"], out["etl"]["why"]) == (True, "delegated", ["AAPL", "BTC"], "missing")
    text = (root / "patrimoine" / "shared" / "wants" / "marche" / "cours.json").read_text(encoding="utf-8")
    said = json.loads(text)
    assert said["refs"] == ["binance:BTC/USDT", "stooq:AAPL.US"]
    assert set(said) == {"v", "app", "topic", "written_at", "data_class", "refs"}
    group = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    assert not any(a["id"] in text or a["label"] in text for a in group["accounts"])
    call("collect-set", data, {"mode": "own"})
    assert json.loads((root / "patrimoine/shared/wants/marche/cours.json").read_text(encoding="utf-8"))["refs"] == []


def test_without_the_common_folder_the_setting_is_kept(data, monkeypatch, tmp_path):
    monkeypatch.delenv("HUB_DATA", raising=False)
    assert call("collect-set", data, {"mode": "delegated"})["told"] is False
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("HUB_DATA", str(tmp_path / "file"))
    assert call("collect-set", data, {"mode": "delegated"})["told"] is False
    assert call("collect", data)["etl"] == {"used": False, "why": "missing", "written_at": None}


def test_collect_says_who_serves_each_instrument(data, root):
    assert call("collect", data)["etl"] == {"used": False, "why": None, "written_at": None}
    set_mode(data, {"mode": "delegated"})
    put(root, [record()])
    out = call("collect", data)
    assert (out["by_etl"], out["by_app"], out["mapped"]) == (["AAPL"], ["BTC"], 2)
    assert out["etl"] == {"used": True, "why": None, "written_at": at(-1)}
    (data / "sources.yaml").unlink()
    assert call("collect", data)["mapped"] == 0


def test_a_snapshot_freezes_the_etls_price_with_its_own_day(data, root):
    set_mode(data, {"mode": "delegated"})
    put(root, [record(), record("binance:BTC/USDT", price=60000.0)])
    call("snapshot-add", data, {})
    line = next(ln for ln in load_snapshots(data)[-1].lines if ln.instrument == "AAPL")
    assert (line.price, line.price_source, line.price_date) == (210.0, "Aqueduc (Exemple)", (NOW - dt.timedelta(hours=20)).date())
    assert (root / "patrimoine/shared/wants/marche/cours.json").exists()


def test_wanted_asks_for_what_the_own_sources_would_read():
    assert wanted(load_sources(FIXTURES / "sources.yaml")) == {"AAPL": ("stooq:AAPL.US", "USD"), "BTC": ("binance:BTC/USDT", None)}


def test_the_older_collect_files_still_read(tmp_path):
    for f in old_formats("collect"):
        shutil.copy(f, tmp_path / "collect.yaml")
        assert load_mode(tmp_path) in collect.MODES
