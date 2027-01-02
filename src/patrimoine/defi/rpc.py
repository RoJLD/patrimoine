"""A public node of a chain, asked over JSON-RPC: the last block, and contracts' read-only functions at that block.

Three methods alone are used (``eth_chainId``, ``eth_blockNumber`` and ``eth_getBlockByNumber`` for the block, ``eth_call`` for
the contracts). Many contract reads travel in one ``eth_call`` through Multicall3, so a public node is asked a few times,
not a hundred.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"  # the same address on every chain below
AGGREGATE3 = "82ad56cb"   # aggregate3((address target, bool allowFailure, bytes callData)[])
BEHIND = 3                # blocks behind the last one: a public address hides many nodes, not all at the same block
TIMEOUT = 20.0
MAX_BYTES = 8 * 1024 * 1024
CALLS_AT_ONCE = 100


@dataclass(frozen=True)
class Chain:
    id: int
    label: str
    url: str    # PublicNode: no key, no account


CHAINS = {
    "ethereum": Chain(1, "Ethereum", "https://ethereum-rpc.publicnode.com"),
    "base": Chain(8453, "Base", "https://base-rpc.publicnode.com"),
    "arbitrum": Chain(42161, "Arbitrum", "https://arbitrum-one-rpc.publicnode.com"),
    "optimism": Chain(10, "Optimism", "https://optimism-rpc.publicnode.com"),
    "polygon": Chain(137, "Polygon", "https://polygon-bor-rpc.publicnode.com"),
}


class NodeError(Exception):
    """The node did not answer, or not what was asked. The text never holds its URL, which may carry a key."""


Post = Callable[[str, bytes], bytes]


def _fetch(req: urllib.request.Request, who: str) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            out = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise NodeError(f"{who} answered HTTP {e.code}") from None
    except (OSError, ValueError):
        raise NodeError(f"{who} does not answer") from None
    if len(out) > MAX_BYTES:
        raise NodeError(f"{who} answered too much")
    return out


def post(url: str, body: bytes) -> bytes:
    return _fetch(urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "patrimoine"}), "the node")


def get(url: str) -> bytes:
    """An API's answer, for what no contract says."""
    return _fetch(urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "patrimoine"}), "the API")


# --- the contracts' encoding: 32-byte words ------------------------------------------------------------------------------

def word(n: int) -> bytes:
    return n.to_bytes(32, "big")


def address_word(address: str) -> bytes:
    return bytes(12) + bytes.fromhex(address[2:])


class Words:
    """An answer read as 32-byte words; short or malformed data is a ``NodeError``, never a wrong figure."""

    def __init__(self, raw: bytes, base: int = 0) -> None:
        self.raw, self.base = raw, base

    def uint(self, i: int) -> int:
        at = self.base + 32 * i
        chunk = self.raw[at:at + 32]
        if len(chunk) != 32:
            raise NodeError("the contract's answer is too short")
        return int.from_bytes(chunk, "big")

    def address(self, i: int) -> str:
        n = self.uint(i)
        if n >> 160:
            raise NodeError("the contract's answer is not an address")
        return f"0x{n:040x}"

    def at(self, i: int) -> Words:
        """What the offset in word ``i`` points to."""
        return Words(self.raw, self.base + self.uint(i))

    def after(self, i: int) -> Words:
        return Words(self.raw, self.base + 32 * i)

    def data(self) -> bytes:
        """Bytes or a string: its length, then its content."""
        n, start = self.uint(0), self.base + 32
        out = self.raw[start:start + n]
        if len(out) != n:
            raise NodeError("the contract's answer is too short")
        return out


Read = tuple[str, str, bytes]   # a contract, a function's selector, its arguments


def encode_calls(reads: list[Read]) -> bytes:
    """The calldata of ``aggregate3``, no failure allowed: one read refused and the whole is."""
    heads, tails, at = [], [], 32 * len(reads)
    for target, selector, args in reads:
        data = bytes.fromhex(selector) + args
        tail = address_word(target) + word(0) + word(96) + word(len(data)) + data + bytes(-len(data) % 32)
        heads.append(word(at))
        tails.append(tail)
        at += len(tail)
    return bytes.fromhex(AGGREGATE3) + word(32) + word(len(reads)) + b"".join(heads) + b"".join(tails)


def decode_results(raw: bytes, n: int) -> list[Words]:
    results = Words(raw).at(0)
    if results.uint(0) != n:
        raise NodeError("the node answered another number of reads")
    items = results.after(1)
    out = []
    for i in range(n):
        item = items.at(i)
        if item.uint(0) != 1:
            raise NodeError("a contract refused a read")
        out.append(Words(item.at(1).data()))
    return out


class Node:
    """One chain, at one block: every figure of a reading is of the same moment."""

    def __init__(self, chain: str, url: str, send: Post | None = None) -> None:
        self._url, self._send, self._id = url, send or post, 0
        if self._number("eth_chainId", []) != CHAINS[chain].id:
            raise NodeError(f"the node is not one of {CHAINS[chain].label}")
        block = self._ask("eth_getBlockByNumber", [hex(max(self._number("eth_blockNumber", []) - BEHIND, 0)), False])
        try:
            self.block, self.timestamp = int(block["number"], 16), int(block["timestamp"], 16)
        except (TypeError, KeyError, ValueError):
            raise NodeError("the node has no such block") from None

    def _ask(self, method: str, params: list) -> object:
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}).encode()
        try:
            doc = json.loads(self._send(self._url, body))
        except (ValueError, RecursionError):
            raise NodeError("the node's answer is not JSON") from None
        if not isinstance(doc, dict) or doc.get("error") or "result" not in doc:
            raise NodeError(f"the node refused {method}")
        return doc["result"]

    def _number(self, method: str, params: list) -> int:
        try:
            return int(self._ask(method, params), 16)
        except (TypeError, ValueError):
            raise NodeError(f"the node's answer to {method} is not a number") from None

    def read(self, reads: list[Read]) -> list[Words]:
        out: list[Words] = []
        for i in range(0, len(reads), CALLS_AT_ONCE):
            part = reads[i:i + CALLS_AT_ONCE]
            got = self._ask("eth_call", [{"to": MULTICALL3, "data": "0x" + encode_calls(part).hex()}, hex(self.block)])
            try:
                raw = bytes.fromhex(str(got).removeprefix("0x"))
            except ValueError:
                raise NodeError("the node's answer is not a contract's") from None
            out += decode_results(raw, len(part))
        return out
