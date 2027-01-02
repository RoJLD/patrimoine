"""The owner's DeFi settings, ``defi.yaml`` in the data home (format ``defi`` v1, docs/formats.md): whether reading is on, the
public addresses to read and, per chain, a node of the owner's own. It never holds a private key or a recovery phrase,
and is readable by its owner alone."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from ..datahome import write_atomic
from ..formats import KNOWN, check_version
from .rpc import CHAINS

FILE = "defi.yaml"
PROTOCOLS = ("aave-v3", "morpho")
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")


def _chain(name: str) -> str:
    if name not in CHAINS:
        raise ValueError(f"unknown chain {name!r}: one of {', '.join(CHAINS)}")
    return name


class Wallet(BaseModel):
    """A public address and the chains it is read on."""

    model_config = ConfigDict(extra="allow")
    address: str
    label: str | None = None
    chains: list[str] = Field(default_factory=lambda: ["ethereum"], min_length=1)

    @field_validator("address")
    @classmethod
    def _public_address(cls, v: str) -> str:
        v = v.strip()
        if not ADDRESS.fullmatch(v):  # what was typed is never repeated: it may be a private key
            raise ValueError("a public address is 0x and 40 characters (0-9, a-f); never enter a private key")
        return v.lower()

    @field_validator("chains")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(_chain(c) for c in v))

    @property
    def name(self) -> str:
        return self.label or f"{self.address[:6]}…{self.address[-4:]}"


class DefiConfig(BaseModel):
    model_config = ConfigDict(extra="allow")
    v: int = KNOWN["defi"]
    enabled: StrictBool = False
    # Morpho is asked for by name: its API then learns the addresses, where Aave needs a node alone
    protocols: list[str] = Field(default_factory=lambda: [PROTOCOLS[0]], min_length=1)
    wallets: list[Wallet] = Field(default_factory=list)
    rpc: dict[str, str] = Field(default_factory=dict)

    @field_validator("protocols")
    @classmethod
    def _read_here(cls, v: list[str]) -> list[str]:
        for name in v:
            if name not in PROTOCOLS:
                raise ValueError(f"unknown protocol {name!r}: one of {', '.join(PROTOCOLS)}")
        return list(dict.fromkeys(v))

    @field_validator("rpc")
    @classmethod
    def _https(cls, v: dict[str, str]) -> dict[str, str]:
        for chain, url in v.items():
            _chain(chain)
            parts = urlsplit(url)
            local = parts.hostname in ("127.0.0.1", "localhost", "::1")
            if not parts.hostname or not (parts.scheme == "https" or (parts.scheme == "http" and local)):
                raise ValueError(f"the node for {chain} is an https address")  # not repeated: it may hold a key
        return v

    def url(self, chain: str) -> str:
        return self.rpc.get(chain) or CHAINS[chain].url


def load(data: Path) -> DefiConfig:
    path = data / FILE
    if not path.exists():
        return DefiConfig()
    return DefiConfig.model_validate(check_version(yaml.safe_load(path.read_text(encoding="utf-8")), "defi", FILE))


def _save(data: Path, cfg: DefiConfig) -> DefiConfig:
    cfg = DefiConfig.model_validate(cfg.model_dump(exclude_none=True))
    body = cfg.model_dump(mode="json", exclude_none=True)
    write_atomic(data / FILE, yaml.safe_dump(body, sort_keys=False, allow_unicode=True), private=True)
    return cfg


def _switch(cfg: DefiConfig, on: object) -> None:
    if not isinstance(on, bool):
        raise TypeError("enabled is true or false")
    cfg.enabled = on


def _add(cfg: DefiConfig, given: object) -> None:
    if not isinstance(given, dict) or set(given) - {"address", "label", "chains"}:
        raise ValueError("a wallet has an address, a label and chains, nothing else")
    new = Wallet.model_validate(given)
    cfg.wallets = [w for w in cfg.wallets if w.address != new.address] + [new]


def _remove(cfg: DefiConfig, address: object) -> None:
    kept = [w for w in cfg.wallets if w.address != str(address).strip().lower()]
    if len(kept) == len(cfg.wallets):
        raise ValueError("no wallet has this address")
    cfg.wallets = kept


def _nodes(cfg: DefiConfig, given: object) -> None:
    if not isinstance(given, dict):
        raise TypeError("rpc gives a node for each chain, or null")
    cfg.rpc = {k: v for k, v in {**cfg.rpc, **given}.items() if v is not None}


def _protocols(cfg: DefiConfig, given: object) -> None:
    if not isinstance(given, list):
        raise TypeError("protocols is the list of those to read")
    cfg.protocols = given


CHANGES = {"enabled": _switch, "protocols": _protocols, "wallet": _add, "remove": _remove, "rpc": _nodes}


def change(data: Path, body: dict) -> DefiConfig:
    """``{enabled?, protocols?, wallet?, remove?, rpc?}``: turn reading on or off, say which protocols, add a wallet (or replace the one of the same
    address), remove one by its address, name a node for a chain (null: the default one again)."""
    if not body or set(body) - set(CHANGES):
        raise ValueError("give enabled, protocols, wallet, remove or rpc")
    cfg = load(data)
    for key, apply in CHANGES.items():
        if key in body:
            apply(cfg, body[key])
    return _save(data, cfg)
