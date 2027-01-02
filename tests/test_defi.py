"""DeFi positions read from a public address: invented wallets and an invented node, no network."""

from __future__ import annotations

import io
import json
import os

import pytest

from patrimoine.api import run
from patrimoine.defi import aave, rpc
from patrimoine.defi.config import load
from patrimoine.defi.reading import read
from patrimoine.valuation import StaticFx

ALICE = "0x" + "a1" * 20
BOB = "0x" + "b2" * 20
POOL, ORACLE, DATA = ("0x" + f"{n:040x}" for n in (0x101, 0x102, 0x103))
WETH, USDC, DAI = ("0x" + f"{n:040x}" for n in (0x201, 0x202, 0x203))
FX = StaticFx({"USD": 0.5})
W = rpc.word


def text(s: str) -> bytes:
    raw = s.encode()
    return W(len(raw)) + raw + bytes(-len(raw) % 32)


def reserves(*tokens) -> bytes:
    tails = [W(64) + rpc.address_word(a) + text(s) for s, a in tokens]
    heads, at = [], 32 * len(tails)
    for t in tails:
        heads.append(W(at))
        at += len(t)
    return W(32) + W(len(tails)) + b"".join(heads) + b"".join(tails)


class FakeNode:
    """Alice supplied 2 WETH at 2000 $ and borrowed 1000 USDC; Bob holds nothing."""

    def __init__(self, chain_id=1, debt_total=1000, health=3.2, down=()):
        self.chain_id, self.debt_total, self.health, self.down = chain_id, debt_total, health, down
        self.asked: list[tuple[str, dict]] = []

    def one(self, to: str, selector: str, args: bytes) -> bytes:
        ray = lambda r: W(int(r * 10**27))
        asset, user = args[12:32].hex(), args[-20:].hex()
        alice = user == ALICE[2:]
        if to == aave.PROVIDERS["ethereum"]:
            return rpc.address_word({aave.GET_POOL: POOL, aave.GET_ORACLE: ORACLE, aave.GET_DATA_PROVIDER: DATA}[selector])
        if (to, selector) == (DATA, aave.ALL_RESERVES):
            return reserves(("WETH", WETH), ("USDC", USDC), ("DAI", DAI))
        if (to, selector) == (POOL, aave.USER_ACCOUNT):
            if not alice:
                return W(0) * 5 + W(2**256 - 1)
            return W(4000 * 10**8) + W(self.debt_total * 10**8) + W(0) + W(8000) + W(7500) + W(int(self.health * 10**18))
        if (to, selector) == (ORACLE, aave.PRICE_UNIT):
            return W(10**8)
        if (to, selector) == (DATA, aave.USER_RESERVE):
            if alice and asset == WETH[2:]:
                return W(2 * 10**18) + W(0) * 7 + W(1)
            if alice and asset == USDC[2:]:
                return W(0) * 2 + W(1000 * 10**6) + W(0) * 6
            return W(0) * 9
        if (to, selector) == (DATA, aave.RESERVE_CONFIG):
            return W(18 if asset == WETH[2:] else 6) + W(0) * 9
        if (to, selector) == (DATA, aave.RESERVE_DATA):
            return W(0) * 5 + ray(0.02) + ray(0.05) + W(0) * 5
        assert (to, selector) == (ORACLE, aave.ASSET_PRICE)
        return W((2000 if asset == WETH[2:] else 1) * 10**8)

    def __call__(self, url: str, body: bytes) -> bytes:
        ask = json.loads(body)
        self.asked.append((url, ask))
        if any(d in url for d in self.down):
            raise rpc.NodeError("the node does not answer")
        method = ask["method"]
        if method == "eth_call":
            to, data = ask["params"][0]["to"], bytes.fromhex(ask["params"][0]["data"][2:])
            assert to == rpc.MULTICALL3 and data[:4].hex() == rpc.AGGREGATE3 and ask["params"][1] == hex(997)
            result = "0x" + self.aggregate(data[4:]).hex()
        else:
            result = {"eth_chainId": hex(self.chain_id), "eth_blockNumber": hex(1000),
                      "eth_getBlockByNumber": {"number": hex(997), "timestamp": hex(1_800_000_000)}}[method]
        return json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": result}).encode()

    def aggregate(self, data: bytes) -> bytes:
        items = rpc.Words(data).at(0)
        tails = []
        for i in range(items.uint(0)):
            it = items.after(1).at(i)
            call = it.at(2).data()
            back = self.one(it.address(0), call[:4].hex(), call[4:])
            tails.append(W(1) + W(64) + W(len(back)) + back + bytes(-len(back) % 32))
        heads, at = [], 32 * len(tails)
        for t in tails:
            heads.append(W(at))
            at += len(t)
        return W(32) + W(len(tails)) + b"".join(heads) + b"".join(tails)


def call(verb, data, body=None, **kw):
    return run(verb, data, stdin=io.StringIO(json.dumps(body)) if body is not None else None, **kw)


@pytest.fixture
def home(tmp_path):
    call("defi-set", tmp_path, {"enabled": True, "wallet": {"address": ALICE, "label": "Test"}})
    return tmp_path


def test_a_loan_is_read_with_its_health(home):
    node = FakeNode()
    out = read(home, FX, node)
    p = out["positions"][0]
    assert (p["supplied_eur"], p["borrowed_eur"], p["net_eur"]) == (2000.0, 500.0, 1500.0)
    assert [(x["symbol"], x["amount"], x["collateral"]) for x in p["supplied"]] == [("WETH", 2.0, True)]
    assert [(x["symbol"], x["amount"]) for x in p["borrowed"]] == [("USDC", 1000.0)]
    assert p["supplied"][0]["yearly_rate"] == pytest.approx(0.020201, abs=1e-6)
    assert p["health_factor"] == 3.2 and p["fall_to_liquidation"] == 0.6875
    assert p["as_of"] == "2027-01-15T08:00:00Z" and p["block"] == 997
    assert out["complete"] and out["net_eur"] == 1500.0
    assert {a["method"] for _, a in node.asked} <= {"eth_chainId", "eth_blockNumber", "eth_getBlockByNumber", "eth_call"}


def test_the_encoding_is_the_abi_s():
    # made with eth_abi 5: aggregate3([(0x11..11, False, 0xdeadbeef)])
    want = ("82ad56cb" + f"{32:064x}" + f"{1:064x}" + f"{32:064x}" + "0" * 24 + "11" * 20 + f"{0:064x}" + f"{96:064x}"
            + f"{4:064x}" + "deadbeef" + "0" * 56)
    assert rpc.encode_calls([("0x" + "11" * 20, "deadbeef", b"")]).hex() == want


def test_an_empty_wallet_gives_no_position(tmp_path):
    call("defi-set", tmp_path, {"enabled": True, "wallet": {"address": BOB}})
    out = read(tmp_path, FX, FakeNode())
    assert out["positions"] == [] and out["complete"]


def test_nothing_is_asked_while_it_is_off(tmp_path):
    assert call("defi", tmp_path)["enabled"] is False
    call("defi-set", tmp_path, {"wallet": {"address": ALICE}})
    node = FakeNode()
    with pytest.raises(ValueError, match="is off"):
        read(tmp_path, FX, node)
    call("defi-set", tmp_path, {"enabled": True})
    with pytest.raises(ValueError, match="offline"):
        call("defi-read", tmp_path, {}, offline=True)
    with pytest.raises(KeyError):   # no rate for the dollar: said before an address leaves
        read(tmp_path, StaticFx({}), node)
    assert node.asked == []


def test_figures_that_do_not_add_up_are_refused(home):
    with pytest.raises(ValueError, match="debt lines do not add up"):
        read(home, FX, FakeNode(debt_total=1500))


def test_a_node_of_another_chain_is_refused_before_the_address_is_sent(home):
    node = FakeNode(chain_id=8453)
    with pytest.raises(ValueError, match="not one of Ethereum"):
        read(home, FX, node)
    assert [a["method"] for _, a in node.asked] == ["eth_chainId"]


def test_a_silent_chain_is_named_and_the_former_reading_survives_a_total_failure(home):
    call("defi-set", home, {"wallet": {"address": ALICE, "label": "Test", "chains": ["ethereum", "base"]}})
    out = read(home, FX, FakeNode(down=("base",)))
    assert len(out["positions"]) == 1 and not out["complete"] and out["faults"][0]["chain"] == "base"
    with pytest.raises(ValueError, match="nothing read"):
        read(home, FX, FakeNode(down=("publicnode",)))
    assert call("defi", home)["reading"]["net_eur"] == 1500.0


def test_removing_a_wallet_forgets_what_was_read(home):
    read(home, FX, FakeNode())
    out = call("defi-set", home, {"remove": ALICE.upper().replace("0X", "0x")})
    assert out["wallets"] == [] and out["reading"] is None
    with pytest.raises(ValueError, match="no wallet"):
        call("defi-set", home, {"remove": ALICE})


def test_a_private_key_is_refused_and_not_repeated(tmp_path):
    secret = "0x" + "c3" * 32
    with pytest.raises(ValueError) as e:
        call("defi-set", tmp_path, {"wallet": {"address": secret}})
    from patrimoine.api import api_error
    assert "private key" in api_error(e.value) and secret not in api_error(e.value)
    with pytest.raises(ValueError, match="nothing else"):
        call("defi-set", tmp_path, {"wallet": {"address": ALICE, "private_key": secret}})
    assert not (tmp_path / "defi.yaml").exists()


def test_the_owner_s_node_is_used_and_its_url_never_shown(home):
    url = "https://node.example/key-123"
    out = call("defi-set", home, {"rpc": {"ethereum": url}})
    assert out["own_nodes"] == ["ethereum"] and "key-123" not in json.dumps(out)
    node = FakeNode()
    read(home, FX, node)
    assert {u for u, _ in node.asked} == {url}
    with pytest.raises(ValueError, match="https"):
        call("defi-set", home, {"rpc": {"ethereum": "http://node.example"}})
    assert call("defi-set", home, {"rpc": {"ethereum": None}})["own_nodes"] == []


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the folder's rights")
def test_the_addresses_are_the_owner_s_alone_to_read(home):
    read(home, FX, FakeNode())
    for name in ("defi.yaml", "cache/defi.json"):
        assert (home / name).stat().st_mode & 0o077 == 0


def test_a_newer_file_is_refused_and_unknown_keys_kept(home):
    f = home / "defi.yaml"
    f.write_text(f.read_text(encoding="utf-8") + "later: 1\n", encoding="utf-8")
    call("defi-set", home, {"enabled": False})
    assert "later: 1" in f.read_text(encoding="utf-8")
    f.write_text("v: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="newer"):
        load(home)


@pytest.mark.parametrize("answer", [b"no", b"[]", b'{"error": {"code": 1}}', b'{"result": "0xzz"}', b'{"result": null}'])
def test_an_answer_that_is_not_one_is_a_fault(answer):
    with pytest.raises(rpc.NodeError):
        rpc.Node("ethereum", "https://node.example", lambda u, b: answer)


@pytest.mark.parametrize("raw", [b"", W(32), W(32) + W(1), W(32) + W(1) + W(32) + W(0) + W(64) + W(0)])
def test_a_short_or_refused_result_is_never_a_figure(raw):
    with pytest.raises(rpc.NodeError):
        rpc.decode_results(raw, 1)
