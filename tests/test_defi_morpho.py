"""Morpho's markets and vaults read from a public address: an invented node and an invented API, no network."""

from __future__ import annotations

import json

import pytest

from patrimoine.defi import aave, morpho, rpc
from patrimoine.defi.reading import read
from test_defi import ALICE, FX, WETH, FakeNode, W, call, text

USDC = "0x" + f"{0x202:040x}"
ODD, ORACLE, MODEL, VAULT, VAULT2 = ("0x" + f"{n:040x}" for n in (0x301, 0x302, 0x303, 0x304, 0x305))
LOAN, LENT, PRICELESS = ("0x" + f"{n:064x}" for n in (1, 2, 3))
BLUE = morpho.CONTRACTS["ethereum"]
RATE = 1_585_489_599    # by the second, in 1e18ths: 5 % a year before compounding
NOW = 1_800_000_000


class Node(FakeNode):
    """Alice borrowed about 1000 USDC on 1 WETH in one market, lent 500 USDC in another and has money in two vaults."""

    def __init__(self, gone=(), broken=(), **kw):
        super().__init__(**kw)
        self.gone, self.broken = gone, broken

    def one(self, to, selector, args):
        if to in self.broken:
            return b""
        if to == BLUE:
            return self.blue(selector, "0x" + args[:32].hex())
        known = {(MODEL, morpho.BORROW_RATE): W(RATE), (ORACLE, morpho.PRICE): W(2000 * 10**24),   # 1e36, 18 to 6 decimals
                 (VAULT, morpho.BALANCE): W(0 if VAULT in self.gone else 90 * 10**18), (VAULT, morpho.ASSET): rpc.address_word(USDC),
                 (VAULT, morpho.TO_ASSETS): W(100 * 10**6), (VAULT, morpho.SYMBOL): W(32) + text("vUSDC"),
                 (VAULT2, morpho.BALANCE): W(5), (VAULT2, morpho.ASSET): rpc.address_word(ODD),
                 (VAULT2, morpho.TO_ASSETS): W(7 * 10**18), (VAULT2, morpho.SYMBOL): W(32) + text("vODD"),
                 (USDC, morpho.SYMBOL): W(32) + text("USDC"), (WETH, morpho.SYMBOL): W(32) + text("WETH"),
                 (ODD, morpho.SYMBOL): b"ODD" + bytes(29)}    # an old token's symbol
        if (to, selector) in known:
            return known[to, selector]
        if selector == morpho.DECIMALS:
            return W(6 if to == USDC else 18)
        return super().one(to, selector, args)

    def blue(self, selector, market):
        if selector == morpho.MARKET_PARAMS:
            lent = ODD if market == PRICELESS else USDC
            return b"".join(rpc.address_word(a) for a in (lent, WETH, ORACLE, MODEL)) + W(86 * 10**16)
        if selector == morpho.POSITION:
            return {LOAN: W(0) + W(1000 * 10**12) + W(10**18), LENT: W(500 * 10**12) + W(0) * 2,
                    PRICELESS: W(10**24) + W(0) * 2}[market] if market not in self.gone else W(0) * 3
        assert selector == morpho.MARKET     # 10 000 supplied, 8 000 borrowed, a tenth kept, written a day ago
        return W(10_000 * 10**6) + W(10_000 * 10**12) + W(8_000 * 10**6) + W(8_000 * 10**12) + W(NOW - 86_400) + W(10**17)


class Api:
    def __init__(self, markets=(), v1=(), v2=(), apy=0.041, cursor=None, text=None):
        self.lists = {"blue": ("market_id", markets), "vaults-v1": ("vault_address", v1), "vaults-v2": ("vault_address", v2)}
        self.apy, self.cursor, self.text, self.asked = apy, cursor, text, []

    def __call__(self, url):
        self.asked.append(url)
        assert url.startswith(morpho.API + "/v")
        if self.text is not None:
            return self.text
        if "/users/" not in url:
            return json.dumps({"data": {"apy": self.apy}}).encode()
        key, found = self.lists[url.split("/")[4]]
        return json.dumps({"cursor": self.cursor, "data": [{key: x, "chain_id": 1} for x in found]}).encode()


@pytest.fixture
def home(tmp_path):
    call("defi-set", tmp_path, {"enabled": True, "protocols": ["morpho"], "wallet": {"address": ALICE, "label": "Test"}})
    return tmp_path


def test_a_market_s_debt_is_read_with_the_interest_run_since_it_was_written(home):
    p, = read(home, FX, Node(), Api(markets=[LOAN]))["positions"]
    assert (p["protocol"], p["market"]) == ("morpho", "WETH / USDC")
    owed = p["borrowed"][0]
    assert owed["amount"] == pytest.approx(1000 * (1 + RATE * 86_400 / 1e18), rel=1e-6) and owed["amount"] > 1000.1
    assert owed["yearly_rate"] == pytest.approx(0.051271, abs=1e-6)       # e^0.05 - 1
    assert p["supplied"] == [{"symbol": "WETH", "asset": WETH, "amount": 1.0, "value_eur": 1000.0, "yearly_rate": 0.0,
                              "rate_basis": "now", "collateral": True}]
    assert p["health_factor"] == pytest.approx(2000 * 0.86 / owed["amount"], abs=1e-4)
    assert p["fall_to_liquidation"] == pytest.approx(1 - 1 / p["health_factor"], abs=1e-4)


def test_what_is_lent_earns_the_borrowers_rate_less_the_idle_part_and_the_fee(home):
    p, = read(home, FX, Node(), Api(markets=[LENT]))["positions"]
    assert p["supplied"][0]["yearly_rate"] == pytest.approx(0.05 * 0.8 * 0.9, abs=7e-4) and p["borrowed"] == []
    assert p["supplied"][0]["amount"] == pytest.approx(500 * (1 + 0.8 * 0.9 * RATE * 86_400 / 1e18), rel=1e-7)
    assert p["health_factor"] is None and p["market"] == "USDC"


def test_a_vault_is_worth_what_its_shares_give_back(home):
    p, = read(home, FX, Node(), Api(v1=[VAULT]))["positions"]
    assert (p["protocol"], p["market"], p["net_eur"]) == ("morpho-vault", "vUSDC", 50.0)
    assert (p["supplied"][0]["yearly_rate"], p["supplied"][0]["rate_basis"]) == (0.041, "seven_days")


@pytest.mark.parametrize("apy", [None, "0.04", True, float("nan"), 1e9])
def test_a_vault_s_rate_that_is_not_one_is_unknown_and_the_position_stays(home, apy):
    out = read(home, FX, Node(), Api(v2=[VAULT], apy=apy))
    assert out["positions"][0]["supplied"][0]["yearly_rate"] is None and out["complete"]


def test_a_token_without_a_price_is_named_and_never_worth_zero(home):
    out = read(home, FX, Node(), Api(markets=[PRICELESS], v1=[VAULT], v2=[VAULT2]))
    lent, good, odd = out["positions"]
    assert lent["net_eur"] is None and odd["net_eur"] is None and odd["supplied"][0]["amount"] == 7.0
    assert odd["supplied"][0]["symbol"].startswith("0x0000") and good["net_eur"] == 50.0
    assert not out["complete"] and out["net_eur"] == 50.0


def test_one_place_that_fails_hides_no_other(home):
    out = read(home, FX, Node(broken=(VAULT2,)), Api(v1=[VAULT], v2=[VAULT2]))
    assert len(out["positions"]) == 1 and out["faults"][0]["protocol"] == "morpho" and not out["complete"]
    with pytest.raises(ValueError, match="nothing read: Ethereum"):
        read(home, FX, Node(broken=(VAULT2,)), Api(v2=[VAULT2]))


def test_a_place_left_since_is_no_position(home):
    out = read(home, FX, Node(gone=(LOAN, VAULT)), Api(markets=[LOAN], v1=[VAULT]))
    assert out["positions"] == [] and out["complete"]


def test_morpho_s_api_learns_nothing_until_it_is_asked_for(tmp_path):
    call("defi-set", tmp_path, {"enabled": True, "wallet": {"address": ALICE}})
    api = Api(markets=[LOAN])
    assert [p["protocol"] for p in read(tmp_path, FX, Node(), api)["positions"]] == [aave.NAME] and api.asked == []
    call("defi-set", tmp_path, {"protocols": ["aave-v3", "morpho"]})
    out = read(tmp_path, FX, Node(), api)
    assert [p["protocol"] for p in out["positions"]] == ["aave-v3", "morpho"] and len(api.asked) == 3
    with pytest.raises(ValueError, match="unknown protocol"):
        call("defi-set", tmp_path, {"protocols": ["other"]})
    with pytest.raises(ValueError, match="at least 1"):
        call("defi-set", tmp_path, {"protocols": []})


@pytest.mark.parametrize("answer", [
    {"text": b"no"}, {"text": b"[]"}, {"text": b'{"data": 1}'}, {"text": b'{"data": [1]}'}, {"cursor": "next"},
    {"markets": ["0x12"]}, {"text": b'{"data": [{"chain_id": 8453, "market_id": "0x01"}]}'}])
def test_an_api_s_answer_that_is_not_a_list_of_places_is_a_fault_and_aave_is_still_read(home, answer):
    with pytest.raises(ValueError, match="nothing read: morpho"):
        read(home, FX, Node(), Api(**answer))
    call("defi-set", home, {"protocols": ["aave-v3", "morpho"]})
    out = read(home, FX, Node(), Api(**answer))
    assert len(out["positions"]) == 1 and out["faults"][0]["chain"] is None and not out["complete"]
