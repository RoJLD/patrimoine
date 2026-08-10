from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, field_validator, model_validator


class EntityKind(str, Enum):
    PERSONNE_PHYSIQUE = "personne_physique"
    HOLDING = "holding"
    SCI = "sci"


class FiscalRegime(str, Enum):
    IR = "IR"
    IS = "IS"


class AccountKind(str, Enum):
    CTO = "cto"
    PEA = "pea"
    CRYPTO_WALLET = "crypto_wallet"
    BANK = "bank"
    REAL_ESTATE = "real_estate"
    LOAN = "loan"


class AssetClass(str, Enum):
    CRYPTO = "crypto"
    EQUITY = "equity"
    CASH = "cash"
    REAL_ESTATE = "real_estate"
    OTHER = "other"


class LiquidityTier(str, Enum):
    LIQUID = "liquid"
    ILLIQUID = "illiquid"


class Entity(BaseModel):
    id: str
    name: str
    kind: EntityKind
    fiscal_regime: FiscalRegime
    currency: str = "EUR"


class Ownership(BaseModel):
    parent_id: str
    child_id: str
    pct: float

    @field_validator("pct")
    @classmethod
    def _pct_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("pct must be in [0, 1]")
        return v


class Account(BaseModel):
    id: str
    entity_id: str
    kind: AccountKind
    label: str
    currency: str = "EUR"


class Position(BaseModel):
    account_id: str
    instrument: str
    quantity: float
    asset_class: AssetClass
    cost_basis: float | None = None


class Liability(BaseModel):
    id: str
    entity_id: str
    label: str
    amount: float
    currency: str = "EUR"


class Group(BaseModel):
    entities: list[Entity]
    ownerships: list[Ownership]
    accounts: list[Account]
    positions: list[Position]
    liabilities: list[Liability] = []

    def entity_ids(self) -> set[str]:
        return {e.id for e in self.entities}

    def accounts_of(self, entity_id: str) -> list[Account]:
        return [a for a in self.accounts if a.entity_id == entity_id]

    def positions_of(self, entity_id: str) -> list[Position]:
        account_ids = {a.id for a in self.accounts_of(entity_id)}
        return [p for p in self.positions if p.account_id in account_ids]

    def liabilities_of(self, entity_id: str) -> list[Liability]:
        return [x for x in self.liabilities if x.entity_id == entity_id]

    @model_validator(mode="after")
    def _referential_integrity(self) -> Group:
        ids = self.entity_ids()
        account_ids = {a.id for a in self.accounts}
        for a in self.accounts:
            if a.entity_id not in ids:
                raise ValueError(f"account {a.id} references unknown entity {a.entity_id}")
        for p in self.positions:
            if p.account_id not in account_ids:
                raise ValueError(f"position references unknown account {p.account_id}")
            if p.instrument in ids:
                # NAME HEURISTIC: colliding an instrument code with an entity id is only a
                # guardrail. The real guarantee against double-counting is the convention
                # that participations are modelled as Ownership edges, never as Positions.
                raise ValueError(
                    f"position instrument {p.instrument!r} is an entity — "
                    "participations must be Ownership edges, not Positions"
                )
        for o in self.ownerships:
            if o.parent_id not in ids or o.child_id not in ids:
                raise ValueError(f"ownership references unknown entity: {o}")
        for x in self.liabilities:
            if x.entity_id not in ids:
                raise ValueError(f"liability {x.id} references unknown entity {x.entity_id}")
        self._reject_cyclic_ownership()
        return self

    def _reject_cyclic_ownership(self) -> None:
        """Reject a cyclic ownership graph (edges parent_id -> child_id).

        effective_ownership() walks this graph assuming a DAG (a tree, in practice);
        a cycle would make that walk loop forever, so we fail loud here instead
        (spec §3.4: fail-loud on invalid input). Detected via Kahn's algorithm:
        if topological elimination cannot consume every entity, a cycle remains.
        """
        ids = self.entity_ids()
        children_of: dict[str, list[str]] = {i: [] for i in ids}
        in_degree: dict[str, int] = dict.fromkeys(ids, 0)
        for o in self.ownerships:
            children_of[o.parent_id].append(o.child_id)
            in_degree[o.child_id] += 1

        queue = [i for i in ids if in_degree[i] == 0]
        resolved = 0
        while queue:
            node = queue.pop()
            resolved += 1
            for child in children_of[node]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    queue.append(child)

        if resolved != len(ids):
            raise ValueError("ownership graph has a cycle")


def synthetic_group() -> Group:
    """A valid 3-entity group: Robin owns 100% of the holding; the holding owns 60% of the SCI."""
    return Group(
        entities=[
            Entity(id="robin", name="Robin", kind=EntityKind.PERSONNE_PHYSIQUE, fiscal_regime=FiscalRegime.IR),
            Entity(id="holding", name="Holding", kind=EntityKind.HOLDING, fiscal_regime=FiscalRegime.IS),
            Entity(id="sci", name="SCI", kind=EntityKind.SCI, fiscal_regime=FiscalRegime.IS),
        ],
        ownerships=[
            Ownership(parent_id="robin", child_id="holding", pct=1.0),
            Ownership(parent_id="holding", child_id="sci", pct=0.60),
        ],
        accounts=[
            Account(id="robin_crypto", entity_id="robin", kind=AccountKind.CRYPTO_WALLET, label="BTC wallet"),
            Account(id="robin_pea", entity_id="robin", kind=AccountKind.PEA, label="PEA"),
            Account(id="robin_bank", entity_id="robin", kind=AccountKind.BANK, label="Cash"),
            Account(id="holding_cto", entity_id="holding", kind=AccountKind.CTO, label="CTO"),
            Account(id="sci_immo", entity_id="sci", kind=AccountKind.REAL_ESTATE, label="Appartement"),
        ],
        positions=[
            Position(account_id="robin_crypto", instrument="BTC", quantity=0.5, asset_class=AssetClass.CRYPTO),
            Position(account_id="robin_pea", instrument="CW8", quantity=100.0, asset_class=AssetClass.EQUITY),
            Position(account_id="robin_bank", instrument="EUR", quantity=20000.0, asset_class=AssetClass.CASH),
            Position(account_id="holding_cto", instrument="AAPL", quantity=50.0, asset_class=AssetClass.EQUITY),
            Position(account_id="sci_immo", instrument="APPT_LYON", quantity=1.0, asset_class=AssetClass.REAL_ESTATE),
        ],
        liabilities=[
            Liability(id="sci_loan", entity_id="sci", label="Prêt immo", amount=150000.0),
        ],
    )
