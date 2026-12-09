import pytest

from patrimoine.model import (
    Account,
    AccountKind,
    Entity,
    EntityKind,
    FiscalRegime,
    Group,
    Ownership,
)


def test_synthetic_group_is_valid(synthetic_group):
    g = synthetic_group
    assert g.entity_ids() == {"alex", "holding", "sci"}
    assert len(g.accounts_of("sci")) >= 1


def test_ownership_pct_must_be_a_fraction():
    with pytest.raises(ValueError):
        Ownership(parent_id="a", child_id="b", pct=1.5)


def test_account_referential_integrity_is_enforced():
    with pytest.raises(ValueError):
        Group(
            entities=[Entity(id="alex", name="Alex", kind=EntityKind.PERSONNE_PHYSIQUE,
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


def test_cyclic_ownership_graph_is_rejected():
    # holding -> sci and sci -> holding: no valid root, effective_ownership DFS would loop
    with pytest.raises(ValueError):
        Group(
            entities=[
                Entity(id="holding", name="Holding", kind=EntityKind.HOLDING,
                       fiscal_regime=FiscalRegime.IS),
                Entity(id="sci", name="SCI", kind=EntityKind.SCI, fiscal_regime=FiscalRegime.IS),
            ],
            ownerships=[
                Ownership(parent_id="holding", child_id="sci", pct=0.60),
                Ownership(parent_id="sci", child_id="holding", pct=0.10),
            ],
            accounts=[],
            positions=[],
        )


def test_the_root_is_the_entity_nobody_owns(synthetic_group):
    assert synthetic_group.root_ids() == ["alex"]
    assert synthetic_group.default_root() == "alex"


def test_a_group_with_two_roots_has_no_default_root():
    person = {"kind": EntityKind.PERSONNE_PHYSIQUE, "fiscal_regime": FiscalRegime.IR}
    g = Group(entities=[Entity(id="a", name="A", **person), Entity(id="b", name="B", **person)],
              ownerships=[], accounts=[], positions=[])
    assert g.root_ids() == ["a", "b"]
    with pytest.raises(ValueError, match="2 roots"):
        g.default_root()
