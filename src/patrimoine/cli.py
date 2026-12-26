from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
from pathlib import Path

from .allocation import compute_drift
from .api import VERBS, api_error
from .api import run as run_api
from .cfo import (
    observe,
    observe_drift,
    observe_optimizer,
    observe_proposal,
    observe_risk,
    observe_tax,
)
from .collect import FeedPriceSource, common_root, load_mode, read_feed, wanted
from .consolidate import consolidate
from .datahome import data_home
from .loader import (
    load_fx,
    load_group,
    load_limits,
    load_prices,
    load_risk_model,
    load_sources,
    load_target,
    load_tax_rules,
)
from .optimizer import optimize_risk_budget
from .proposal import compute_proposal
from .risk import compute_risk
from .sources.crypto import QuantMarketDataSpotSource, build_qmd_spot_quote
from .sources.euronext import EuronextSecuritiesSource, euronext_fetch
from .sources.securities import VENUES, StooqSecuritiesSource, stooq_fetch
from .tax import compute_latent_tax
from .valuation import ProvenanceSource


def _build_source(data: Path, offline: bool, *, securities_fetch=None, crypto_quote=None, euronext=None):
    prices = load_prices(data / "prices.yaml")
    if offline or not (data / "sources.yaml").exists():
        return prices
    routes = load_sources(data / "sources.yaml")
    children = []
    spot = crypto_quote
    if load_mode(data) == "delegated":
        # Patrimoine's own crypto source is made ready only if the ETL lacks a price: its optional part may be absent
        spot = spot or (lambda venue, symbol: build_qmd_spot_quote()(venue, symbol))
        children.append(("etl", FeedPriceSource(wanted(routes), read_feed(common_root()))))
    if routes.crypto:
        crypto = QuantMarketDataSpotSource(routes.crypto, spot or build_qmd_spot_quote())
        children.append(("crypto", crypto))
    by_venue = {v: {k: r for k, r in routes.securities.items() if r.venue == v} for v in VENUES}
    if by_venue["euronext"]:
        closes = EuronextSecuritiesSource(by_venue["euronext"], data / "cache", euronext or euronext_fetch)
        children.append(("euronext", closes))
    if by_venue["stooq"]:
        children.append(("securities", StooqSecuritiesSource(by_venue["stooq"], securities_fetch or stooq_fetch)))
    children.append(("manuel", prices))
    return ProvenanceSource(children)


def _report_dict(report, observation) -> dict:
    return {
        "root_id": report.root_id,
        "net_worth_eur": report.net_worth_eur,
        "gross_assets_eur": report.gross_assets_eur,
        "liabilities_eur": report.liabilities_eur,
        "by_entity": report.by_entity,
        "by_asset_class": {k.value: v for k, v in report.by_asset_class.items()},
        "by_liquidity": {k.value: v for k, v in report.by_liquidity.items()},
        "observation": dataclasses.asdict(observation),
    }


def _print_text(d: dict) -> None:
    print(f"Patrimoine consolidé (root={d['root_id']}) : {d['net_worth_eur']:,.0f} EUR")
    print(f"  actifs bruts {d['gross_assets_eur']:,.0f}  |  passifs {d['liabilities_eur']:,.0f}")
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    print("  par classe :", {k: round(v) for k, v in d["by_asset_class"].items()})
    print("  observation :", d["observation"]["message"])


def _drift_dict(drift, observation) -> dict:
    return {
        "base_eur": drift.base_eur,
        "drifts": [
            {
                "asset_class": d.asset_class.value,
                "actual_weight": d.actual_weight,
                "target_weight": d.target_weight,
                "drift_pp": d.drift_pp,
                "delta_eur": d.delta_eur,
            }
            for d in drift.drifts
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_drift(d: dict) -> None:
    print(f"Dérive d'allocation (base actifs bruts {d['base_eur']:,.0f} EUR) :")
    for cd in d["drifts"]:
        print(f"  {cd['asset_class']:<12} réel {cd['actual_weight']:6.1%}  "
              f"cible {cd['target_weight']:6.1%}  dérive {cd['drift_pp']:+5.1f}pp  "
              f"→ {cd['delta_eur']:+,.0f} €")
    print("  observation :", d["observation"]["message"])


def _tax_dict(tax, observation) -> dict:
    return {
        "gross_value_eur": tax.gross_value_eur,
        "latent_gain_eur": tax.latent_gain_eur,
        "latent_tax_eur": tax.latent_tax_eur,
        "after_tax_net_worth_eur": tax.after_tax_net_worth_eur,
        "by_entity": tax.by_entity,
        "by_asset_class": {k.value: v for k, v in tax.by_asset_class.items()},
        "unknown_cost_basis": tax.unknown_cost_basis,
        "observation": dataclasses.asdict(observation),
    }


def _print_tax(d: dict) -> None:
    print(f"Impôt latent indicatif : {d['latent_tax_eur']:,.0f} EUR  "
          f"(net après impôt {d['after_tax_net_worth_eur']:,.0f} EUR)")
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    if d["unknown_cost_basis"]:
        print("  sans prix d'acquisition (exclues) :", d["unknown_cost_basis"])
    print("  observation :", d["observation"]["message"])


def _risk_dict(report, observation) -> dict:
    return {
        "base_eur": report.base_eur,
        "checks": [
            {"kind": c.kind.value, "label": c.label, "limit": c.limit, "actual": c.actual,
             "headroom_eur": c.headroom_eur, "overage_pp": c.overage_pp, "breached": c.breached}
            for c in report.checks
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_risk(d: dict) -> None:
    breaches = [c for c in d["checks"] if c["breached"]]
    print(f"Garde-fous de risque (base actifs bruts {d['base_eur']:,.0f} EUR) : "
          f"{len(breaches)} dépassement(s)")
    for c in d["checks"]:
        mark = "⚠" if c["breached"] else " "
        print(f"  {mark} {c['label']:<12} réel {c['actual']:6.1%}  limite {c['limit']:6.1%}  "
              f"écart {c['headroom_eur']:+,.0f} €")
    print("  observation :", d["observation"]["message"])


def _optimizer_dict(proposal, observation) -> dict:
    return {
        "method": proposal.method,
        "band_pct": proposal.band_pct,
        "proposals": [
            {"asset_class": p.asset_class.value, "weight": p.weight, "weight_low": p.weight_low,
             "weight_high": p.weight_high, "risk_contribution_share": p.risk_contribution_share}
            for p in proposal.proposals
        ],
        "target": {k.value: v for k, v in proposal.target.weights.items()},
        "assumptions": proposal.assumptions,
        "observation": dataclasses.asdict(observation),
    }


def _print_optimizer(d: dict) -> None:
    print(f"Budget de risque déclaratif ({d['method']}, bande ±{d['band_pct']:.0%}), calcul indicatif :")
    for p in d["proposals"]:
        print(f"  {p['asset_class']:<12} {p['weight']:6.1%}  [{p['weight_low']:.1%}–{p['weight_high']:.1%}]")
    for a in d["assumptions"]:
        print("  ⚠", a)
    print("  observation :", d["observation"]["message"])


def _proposal_dict(proposal, observation) -> dict:
    return {
        "base_eur": proposal.base_eur,
        "legs": [
            {"asset_class": leg.asset_class.value, "direction": leg.direction, "delta_eur": leg.delta_eur,
             "drift_pp": leg.drift_pp, "latent_tax_eur": leg.latent_tax_eur, "liquid": leg.liquid}
            for leg in proposal.legs
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_proposal(d: dict) -> None:
    print(f"Écarts à la cible déclarée (calcul indicatif, pas un conseil ; base {d['base_eur']:,.0f} EUR) :")
    for leg in d["legs"]:
        liq = "" if leg["liquid"] else "  [illiquide]"
        print(f"  {leg['asset_class']:<12} {leg['direction']:<10} {leg['delta_eur']:+,.0f} €  "
              f"(dérive {leg['drift_pp']:+.1f}pp; impôt latent {leg['latent_tax_eur']:,.0f} €){liq}")
    print("  observation :", d["observation"]["message"])


DATA_HELP = ("Dossier des données, hors du dépôt (défaut : $PATRIMOINE_DATA, sinon <BRAIN_HOME>/app-data/patrimoine)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patrimoine")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("consolidate", help="Bilan consolidé du groupe")
    c.add_argument("--data", default=None, help=DATA_HELP)
    c.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    c.add_argument("--offline", action="store_true",
                   help="N'utilise que les prix manuels (aucun réseau)")

    a = sub.add_parser("allocate", help="Dérive d'allocation vs une cible déclarée")
    a.add_argument("--data", default=None, help=DATA_HELP)
    a.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    a.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    x = sub.add_parser("tax", help="Impôt latent indicatif sur le consolidé")
    x.add_argument("--data", default=None, help=DATA_HELP)
    x.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    x.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    k = sub.add_parser("risk", help="Garde-fous de risque vs des limites déclarées")
    k.add_argument("--data", default=None, help=DATA_HELP)
    k.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    k.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    p = sub.add_parser("optimize", help="Budget de risque déclaratif (forme close), calcul indicatif")
    p.add_argument("--data", default=None, help=DATA_HELP)
    p.add_argument("--band", type=float, default=0.25, help="Largeur de bande de sensibilité [0,1)")

    pr = sub.add_parser("propose", help="Écarts à la cible déclarée (dérive + impôt latent), calcul indicatif")
    pr.add_argument("--data", default=None, help=DATA_HELP)
    pr.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    pr.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    ap = sub.add_parser("api", help="JSON pour le serveur de l'app (lecture : summary, history, allocation, loans, income, goals, "
                                           "accounts ; écriture, JSON sur stdin : snapshot-add, income-add, goal-set, "
                                           "loan-set, income-remove, goal-remove, loan-remove)")
    ap.add_argument("verb", choices=VERBS)
    ap.add_argument("--data", default=None, help=DATA_HELP)
    ap.add_argument("--root", default=None,
                    help="Entité racine (défaut : la seule entité que personne ne détient)")
    ap.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
    ap.add_argument("--at", default=None, help="Date du calcul, AAAA-MM-JJ (défaut : aujourd'hui)")
    ap.add_argument("--schedule", action="store_true", help="loans : avec l'échéancier complet")

    args = parser.parse_args(argv)
    args.data = str(data_home(args.data))
    if args.command == "api":
        import sys

        at = dt.date.fromisoformat(args.at) if args.at else None
        try:
            doc = run_api(args.verb, Path(args.data), root=args.root, offline=args.offline, today=at,
                          stdin=sys.stdin, schedule=args.schedule)
        except (ValueError, TypeError, KeyError, OSError) as e:
            # one line on stderr, the last the app's server shows: never a traceback, nothing silent
            print(f"patrimoine api {args.verb}: {api_error(e)}", file=sys.stderr)
            return 2
        print(json.dumps(doc, ensure_ascii=False, indent=2))
        return 0
    if getattr(args, "root", "") is None:
        args.root = load_group(Path(args.data) / "group.yaml").default_root()

    if args.command == "consolidate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = load_fx(data / "fx.yaml")

        source = _build_source(data, args.offline)

        report = consolidate(group, args.root, source, fx)
        observation = observe(report)
        d = _report_dict(report, observation)
        (data / "report.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_text(d)
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
        return 0

    if args.command == "allocate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = load_fx(data / "fx.yaml")
        target = load_target(data / "target.yaml")
        source = _build_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        observation = observe_drift(drift)
        d = _drift_dict(drift, observation)
        (data / "drift.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_drift(d)
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
        return 0

    if args.command == "tax":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = load_fx(data / "fx.yaml")
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = _build_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        observation = observe_tax(tax)
        d = _tax_dict(tax, observation)
        (data / "tax.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_tax(d)
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
        return 0

    if args.command == "risk":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = load_fx(data / "fx.yaml")
        limits = load_limits(data / "limits.yaml")
        source = _build_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        risk_report = compute_risk(report, limits)
        observation = observe_risk(risk_report)
        d = _risk_dict(risk_report, observation)
        (data / "risk.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_risk(d)
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
        return 0

    if args.command == "optimize":
        if not 0.0 <= args.band < 1.0:
            parser.error("--band doit être dans [0, 1)")
        data = Path(args.data)
        model = load_risk_model(data / "risk_model.yaml")
        proposal = optimize_risk_budget(model, args.band)
        observation = observe_optimizer(proposal)
        d = _optimizer_dict(proposal, observation)
        (data / "proposal.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_optimizer(d)
        return 0

    if args.command == "propose":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = load_fx(data / "fx.yaml")
        target = load_target(data / "target.yaml")
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = _build_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        proposal = compute_proposal(drift, tax)
        observation = observe_proposal(proposal)
        d = _proposal_dict(proposal, observation)
        (data / "cfo_proposal.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_proposal(d)
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
        return 0

    return 0
