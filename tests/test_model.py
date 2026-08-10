import pytest
from patrimoine.model import (
    Group, Entity, Ownership, Account, Position,
    EntityKind, FiscalRegime, AccountKind, AssetClass,
)


def test_synthetic_group_is_valid(synthetic_group):
    g = synthetic_group
    assert g.entity_ids() == {"robin", "holding", "sci"}
    assert len(g.accounts_of("sci")) >= 1


def test_ownership_pct_must_be_a_fraction():
    with pytest.raises(ValueError):
        Ownership(parent_id="a", child_id="b", pct=1.5)


def test_account_referential_integrity_is_enforced():
    with pytest.raises(ValueError):
        Group(
            entities=[Entity(id="robin", name="Robin", kind=EntityKind.PERSONNE_PHYSIQUE,
                             fiscal_regime=FiscalRegime.IR)],
            ownerships=[],
            accounts=[Account(id="a1", entity_id="ghost", kind=AccountKind.BANK, label="x")],
            positions=[],
        )


def test_position_may_not_represent_another_entity(synthetic_group):
    # a participation must be an Ownership edge, never a Position (elimination guardrail)
    g = synthetic_group.model_dump()
    g["positions"].append({"account_id": "holding_cto", "instrument": "sci",
                           "quantity": 1.0, "asset_class": "equity"})
    with pytest.raises(ValueError):
        Group.model_validate(g)
