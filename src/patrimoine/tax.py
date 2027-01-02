from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime

from pydantic import BaseModel

from .consolidate import effective_ownership
from .model import Account, AccountKind, AssetClass, Entity, FiscalRegime, Group, Position
from .valuation import FxConverter, PriceSource, value_position

# Transparent ORDER-OF-MAGNITUDE defaults, NOT tax law. Indicative only — see
# the latent-tax design spec (docs/specs, §3.6/§4) for what is
# deliberately out of scope. Known simplifications baked into these numbers:
#   - real_estate IR 0.362 (= 19% impot + 17.2% prelevements sociaux) ignores
#     the duree-based abattements (progressive relief for long holding periods).
#   - real_estate IS 0.25 ignores amortissements (depreciation deductions).
#   - equity IR 0.314 (PFU flat tax: 12.8% impot + 18.6% prelevements sociaux)
#     is for an ordinary account: a person's PEA has its own rule (PEA_* and _pea_line below).
#   - IS 0.25 is the normal rate, never the reduced one small companies may have.
#   - there is no loss-offset modeled anywhere: a negative gain always yields
#     tax 0.0, never a credit against other gains (see max(0.0, gain) below).
DEFAULT_RATES: dict[AssetClass, dict[FiscalRegime, float]] = {
    AssetClass.CRYPTO: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.STABLECOIN: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.EQUITY: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.REAL_ESTATE: {FiscalRegime.IR: 0.362, FiscalRegime.IS: 0.25},
    AssetClass.CASH: {FiscalRegime.IR: 0.0, FiscalRegime.IS: 0.0},
    AssetClass.FUND: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.OTHER: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
}

# The day the default rates were last compared with the law. The social levies on securities and digital assets went
# from 17.2% to 18.6% with the social security financing act for 2026 (loi n° 2025-1403), not those on real estate.
# 2027-01-02: public pages on the budget and social security acts for 2027 say these rates are unchanged, a PEA's too.
RATES_CHECKED = date(2027, 1, 2)

# A person's PEA is taxed as a whole, on what it is worth less what was paid in (its cash and its losses count), and not
# line by line. From its fifth anniversary on, income tax is no longer due, only the social levies; before, a withdrawal
# is taxed as securities are. Left out: the lower levies on gains made before 2018, the early withdrawals the law exempts.
PEA_YEARS = 5
PEA_AFTER_RATE = 0.186


@dataclass(frozen=True)
class RateBasis:
    """Where a default rate comes from: its sum in words, and the articles it rests on ("CGI 200 A")."""

    text: str
    articles: tuple[str, ...]


_SOCIAL = ("CSS L. 136-6", "CSS L. 136-8", "CGI 235 ter")
PEA_BASIS = RateBasis("18,6 % de prélèvements sociaux, sans impôt sur le revenu après cinq ans",
                      ("CGI 157", "CSS L. 136-7", "CSS L. 136-8", "CGI 235 ter"))
_IS = RateBasis("25 % d'impôt sur les sociétés, taux normal", ("CGI 219",))
RATE_BASIS: dict[tuple[AssetClass, FiscalRegime], RateBasis] = {
    (AssetClass.CRYPTO, FiscalRegime.IR): RateBasis(
        "12,8 % d'impôt + 18,6 % de prélèvements sociaux", ("CGI 150 VH bis", "CGI 200 C", *_SOCIAL)),
    (AssetClass.STABLECOIN, FiscalRegime.IR): RateBasis(
        "12,8 % d'impôt + 18,6 % de prélèvements sociaux", ("CGI 150 VH bis", "CGI 200 C", *_SOCIAL)),
    (AssetClass.EQUITY, FiscalRegime.IR): RateBasis(
        "12,8 % d'impôt + 18,6 % de prélèvements sociaux", ("CGI 150-0 A", "CGI 200 A", *_SOCIAL)),
    (AssetClass.REAL_ESTATE, FiscalRegime.IR): RateBasis(
        "19 % d'impôt + 17,2 % de prélèvements sociaux, sans abattement pour durée de détention",
        ("CGI 150 U", "CGI 200 B", "CSS L. 136-7", "CSS L. 136-8", "CGI 235 ter")),
    (AssetClass.FUND, FiscalRegime.IR): RateBasis(
        "par convention, le taux des titres ; le vôtre dépend de la forme du fonds", ()),
    (AssetClass.OTHER, FiscalRegime.IR): RateBasis(
        "par convention, le taux des titres ; le vôtre peut être différent", ()),
    (AssetClass.CRYPTO, FiscalRegime.IS): _IS,
    (AssetClass.STABLECOIN, FiscalRegime.IS): _IS,
    (AssetClass.EQUITY, FiscalRegime.IS): _IS,
    (AssetClass.REAL_ESTATE, FiscalRegime.IS): _IS,
    (AssetClass.FUND, FiscalRegime.IS): _IS,
    (AssetClass.OTHER, FiscalRegime.IS): _IS,
}


class TaxRuleSet(BaseModel):
    rates: dict[AssetClass, dict[FiscalRegime, float]]
    pea_after: float = PEA_AFTER_RATE   # a PEA of five years or more; a younger one takes the rate of securities

    @classmethod
    def defaults(cls) -> TaxRuleSet:
        return cls(rates={ac: dict(regimes) for ac, regimes in DEFAULT_RATES.items()})

    def rate(self, asset_class: AssetClass, regime: FiscalRegime) -> float:
        return self.rates.get(asset_class, {}).get(regime, 0.0)

    def basis(self, asset_class: AssetClass, regime: FiscalRegime) -> RateBasis | None:
        """The law behind the rate; None for a rate of the owner's own (tax_rules.yaml) or a rate of zero."""
        if self.rate(asset_class, regime) != DEFAULT_RATES[asset_class][regime]:
            return None
        return RATE_BASIS.get((asset_class, regime))


@dataclass(frozen=True)
class TaxLine:
    """One rate applied: to the gains of an asset class, or to a whole PEA (``account``). ``gain_eur`` is what the rate bears
    on (the root's share), so a loss is not in it; ``notes`` says what was assumed."""

    label: str
    gain_eur: float
    rate: float
    tax_eur: float
    regime: FiscalRegime
    asset_class: AssetClass
    account: str | None = None
    basis: RateBasis | None = None
    notes: tuple[str, ...] = ()


@dataclass
class TaxReport:
    gross_value_eur: float
    latent_gain_eur: float
    latent_tax_eur: float
    after_tax_net_worth_eur: float
    by_entity: dict[str, float]
    by_asset_class: dict[AssetClass, float]
    unknown_cost_basis: list[str]
    rates_used: list[tuple[AssetClass, FiscalRegime]] = field(default_factory=list)
    lines: list[TaxLine] = field(default_factory=list)


def _anniversary(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:   # a 29 February
        return date(day.year + years, 3, 1)


def _pea_line(account: Account, gain: float, rules: TaxRuleSet, today: date) -> TaxLine:
    """The tax of a whole PEA, at 100 %, if it were closed ``today``. Its age unknown, the higher rate is taken and said."""
    notes: list[str] = []
    mature = account.opened is not None and _anniversary(account.opened, PEA_YEARS) <= today
    if account.opened is None:
        notes.append("date d'ouverture non saisie : compté au taux d'un plan de moins de cinq ans")
    elif account.opened.year < 2018:
        notes.append("ouvert avant 2018 : une part des gains peut relever de taux plus bas")
    if account.contributions is None:
        notes.append("versements non saisis : gain estimé par les prix de revient, sans les ventes passées")
    rate = rules.pea_after if mature else rules.rate(AssetClass.EQUITY, FiscalRegime.IR)
    if mature:
        basis = PEA_BASIS if rate == PEA_AFTER_RATE else None
    else:
        basis = rules.basis(AssetClass.EQUITY, FiscalRegime.IR)
    gain = max(0.0, gain)
    return TaxLine(label=account.label, gain_eur=gain, rate=rate, tax_eur=gain * rate, regime=FiscalRegime.IR,
                   asset_class=AssetClass.EQUITY, account=account.id, basis=basis, notes=tuple(notes))


def _peas(group: Group, e: Entity) -> dict[str, Account]:
    """The entity's PEAs to tax as a whole: a person's (a company holds none, one declared there is taxed line by line as
    its other accounts), with something entered in them, for an empty one has no gain to read."""
    if e.fiscal_regime is not FiscalRegime.IR:
        return {}
    held = {p.account_id for p in group.positions_of(e.id)}
    return {a.id: a for a in group.accounts_of(e.id) if a.kind is AccountKind.PEA and a.id in held}


def _gain(p: Position, value: float, plan: Account | None, unknown: list[str]) -> float | None:
    """What the line adds to its gain: its value less its cost, or the whole value in a PEA whose payments are known (they
    are taken off once, for the plan). ``None`` without a cost, the line then named in ``unknown``; cash has no gain to miss."""
    if plan is not None and plan.contributions is not None:
        return value
    if p.cost_basis is not None:
        return value - p.cost_basis
    if p.asset_class is not AssetClass.CASH:
        unknown.append(p.instrument)
    return None


def compute_latent_tax(
    group: Group,
    root_id: str,
    source: PriceSource,
    fx: FxConverter,
    rules: TaxRuleSet,
    net_worth_eur: float,
    today: date | None = None,
) -> TaxReport:
    today = today or datetime.now().astimezone().date()
    gross_value = 0.0
    latent_gain = 0.0
    latent_tax = 0.0
    by_entity: dict[str, float] = {}
    by_asset_class: dict[AssetClass, float] = {}
    unknown: list[str] = []
    used: dict[tuple[AssetClass, FiscalRegime], float] = {}   # the gains each rate bore on
    plans: list[TaxLine] = []
    for e in group.entities:
        w = effective_ownership(group, root_id, e.id)
        if w == 0.0:
            continue
        peas = _peas(group, e)
        plan_gain = {k: -(a.contributions or 0.0) for k, a in peas.items()}
        def book(asset_class: AssetClass, gain: float, tax: float, w: float = w, entity: str = e.id) -> None:
            nonlocal latent_gain, latent_tax
            latent_gain += w * gain
            latent_tax += w * tax
            by_entity[entity] = by_entity.get(entity, 0.0) + w * tax
            by_asset_class[asset_class] = by_asset_class.get(asset_class, 0.0) + w * tax

        for p in group.positions_of(e.id):
            value = value_position(p, source, fx)
            gross_value += w * value
            plan = peas.get(p.account_id)
            gain = _gain(p, value, plan, unknown)
            if gain is None:
                continue
            if plan is not None:
                plan_gain[plan.id] += gain
                continue
            key = (p.asset_class, e.fiscal_regime)
            used[key] = used.get(key, 0.0) + w * max(0.0, gain)
            book(p.asset_class, gain, max(0.0, gain) * rules.rate(*key))
        for k in peas:
            line = _pea_line(peas[k], plan_gain[k], rules, today)
            plans.append(replace(line, gain_eur=w * line.gain_eur, tax_eur=w * line.tax_eur))
            book(AssetClass.EQUITY, plan_gain[k], line.tax_eur)
    lines = [TaxLine(label=ac.value, gain_eur=gain, rate=rules.rate(ac, regime), tax_eur=gain * rules.rate(ac, regime),
                     regime=regime, asset_class=ac, basis=rules.basis(ac, regime)) for (ac, regime), gain in used.items()]
    return TaxReport(
        gross_value_eur=gross_value,
        latent_gain_eur=latent_gain,
        latent_tax_eur=latent_tax,
        after_tax_net_worth_eur=net_worth_eur - latent_tax,
        by_entity=by_entity,
        by_asset_class=by_asset_class,
        unknown_cost_basis=unknown,
        rates_used=list(used),
        lines=[*plans, *lines],
    )
