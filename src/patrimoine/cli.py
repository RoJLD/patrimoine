from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import sys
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
from .consolidate import consolidate
from .datahome import data_home
from .legal import parse_article, parse_doctrine
from .loader import (
    load_group,
    load_limits,
    load_risk_model,
    load_target,
    load_tax_rules,
)
from .market import Rates, price_source, rates
from .optimizer import optimize_risk_budget
from .proposal import compute_proposal
from .risk import compute_risk
from .tax import RATE_BASIS, RATES_CHECKED, compute_latent_tax
from .valuation import PriceUnavailable, ProvenanceSource


def _report_dict(report, observation) -> dict:
    return {
        "root_id": report.root_id,
        "net_worth_eur": report.net_worth_eur,
        "gross_assets_eur": report.gross_assets_eur,
        "liabilities_eur": report.liabilities_eur,
        "by_entity": report.by_entity,
        "by_asset_class": {k.value: v for k, v in report.by_asset_class.items()},
        "by_liquidity": {k.value: v for k, v in report.by_liquidity.items()},
        "complete": report.complete,
        "unpriced": [dataclasses.asdict(x) for x in report.unpriced],
        "observation": dataclasses.asdict(observation),
    }


def _print_unpriced(unpriced: list[dict]) -> None:
    if unpriced:
        print("  INCOMPLET, sans cours ou sans taux de change, donc non comptés :")
    for x in unpriced:
        print(f"    {x['name']} : {x['reason']}")


def _print_origins(source, fx: Rates) -> None:
    if isinstance(source, ProvenanceSource) and source.provenance:
        print("  provenance :", source.provenance)
    for currency, r in fx.used.items():
        print(f"  1 {currency} = {r['rate']:.6g} EUR : {r['source']}" + (f", {r['date']}" if r["date"] else ""))


def _print_text(d: dict) -> None:
    print(f"Patrimoine consolidé (root={d['root_id']}) : {d['net_worth_eur']:,.0f} EUR")
    print(f"  actifs bruts {d['gross_assets_eur']:,.0f}  |  passifs {d['liabilities_eur']:,.0f}")
    _print_unpriced(d["unpriced"])
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    print("  par classe :", {k: round(v) for k, v in d["by_asset_class"].items()})
    print("  observation :", d["observation"]["message"])


def _drift_dict(drift, observation, report) -> dict:
    return {
        "base_eur": drift.base_eur,
        "complete": report.complete,
        "unpriced": [dataclasses.asdict(x) for x in report.unpriced],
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
    _print_unpriced(d["unpriced"])
    for cd in d["drifts"]:
        print(f"  {cd['asset_class']:<12} réel {cd['actual_weight']:6.1%}  "
              f"cible {cd['target_weight']:6.1%}  dérive {cd['drift_pp']:+5.1f}pp  "
              f"→ {cd['delta_eur']:+,.0f} €")
    print("  observation :", d["observation"]["message"])


def _rate_dict(asset_class, regime, rules) -> dict:
    basis = rules.basis(asset_class, regime)
    return {
        "asset_class": asset_class.value, "regime": regime.value, "rate": rules.rate(asset_class, regime),
        "basis": None if basis is None else {
            "text": basis.text, "articles": list(basis.articles), "checked": RATES_CHECKED.isoformat()},
    }


def _tax_dict(tax, observation, rules) -> dict:
    return {
        "gross_value_eur": tax.gross_value_eur,
        "latent_gain_eur": tax.latent_gain_eur,
        "latent_tax_eur": tax.latent_tax_eur,
        "after_tax_net_worth_eur": tax.after_tax_net_worth_eur,
        "by_entity": tax.by_entity,
        "by_asset_class": {k.value: v for k, v in tax.by_asset_class.items()},
        "unknown_cost_basis": tax.unknown_cost_basis,
        "rates": [_rate_dict(ac, regime, rules) for ac, regime in tax.rates_used],
        "observation": dataclasses.asdict(observation),
    }


def _legal_text(args) -> dict:
    """A legal text as read, and the default rates that rest on an article it holds or cites."""
    raw = args.file.read_text(encoding="utf-8")
    if args.file.suffix.lower() in (".html", ".htm"):
        text = parse_doctrine(raw, id=args.number, in_force_since=args.since)
        numbers = set(text.cites)
    else:
        text = parse_article(raw, number=args.number, in_force_since=args.since)
        numbers = {text.number}
    since = text.in_force_since
    return {
        **dataclasses.asdict(text), "in_force_since": since and since.isoformat(),
        "rates": [{"asset_class": ac.value, "regime": regime.value, "basis": basis.text, "articles": list(basis.articles)}
                  for (ac, regime), basis in RATE_BASIS.items()
                  if any(a.split(" ", 1)[1] in numbers for a in basis.articles)],
    }


def _print_tax(d: dict) -> None:
    print(f"Impôt latent indicatif : {d['latent_tax_eur']:,.0f} EUR  "
          f"(net après impôt {d['after_tax_net_worth_eur']:,.0f} EUR)")
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    if d["unknown_cost_basis"]:
        print("  sans prix d'acquisition (exclues) :", d["unknown_cost_basis"])
    for r in d["rates"]:
        if r["rate"] == 0.0:
            continue
        b = r["basis"]
        why = "taux différent du taux par défaut" if b is None else b["text"]
        if b and b["articles"]:
            why += f" ({', '.join(b['articles'])} ; vérifié le {b['checked']})"
        print(f"  taux {r['asset_class']} {r['regime']} {r['rate']:.1%} : {why}")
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


def _print_exposure(d: dict) -> None:
    def pct(x) -> str:
        return "n/a" if x is None else f"{x:.1%}"

    m = d["market"]
    print(f"Risque global au {d['as_of']} : {m['eur']:,.0f} EUR exposés aux marchés "
          f"({pct(m['of_gross'])} des actifs, {pct(m['of_net'])} du patrimoine net)")
    _print_unpriced(d["unpriced"])
    for k, v in d["by_class"].items():
        print(f"  {k:<12} {v:>14,.0f} €")
    print("  plus grosses lignes :", ", ".join(f"{x['instrument']} {pct(x['of_gross'])}" for x in d["top_lines"]) or "aucune")
    print("  chocs", "par défaut (risk_model.yaml, scenarios, pour les vôtres) :" if d["scenarios_from"] == "default"
          else "déclarés :")
    for s in d["stress"]:
        rest = f"  [sans choc : {', '.join(s['unshocked'])}]" if s["unshocked"] else ""
        print(f"    {s['label']:<24} {s['change_eur']:>+14,.0f} €  ({pct(s['change_of_net'])} du net){rest}")
    vol = d["volatility"]
    if vol is None:
        print("  volatilité non calculée, à déclarer dans risk_model.yaml (vols) :", ", ".join(d["vols_missing"]))
    else:
        print(f"  volatilité sur un an : {vol['eur']:,.0f} € ({pct(vol['of_net'])} du net), "
              f"{vol['undiversified_eur']:,.0f} € si tout bouge ensemble")
        print("  part du risque :", ", ".join(f"{k} {pct(v)}" for k, v in vol["contributions"].items()) or "aucune")
        if vol["assumed_one"]:
            print("  corrélation non déclarée, comptée 1 :", ", ".join(vol["assumed_one"]))
    for c in d["limits"] or []:
        if c["breached"]:
            print(f"  ⚠ limite dépassée : {c['label']} à {pct(c['actual'])} (limite {pct(c['limit'])})")
    print(" ", d["note"])


def _run_exposure(args) -> int:
    """The app's own figures: the latest snapshot, else the positions priced now."""
    try:
        _print_exposure(run_api("exposure", Path(args.data), root=args.root, offline=args.offline))
    except (ValueError, TypeError, KeyError, OSError) as e:
        print(f"patrimoine exposure: {api_error(e)}", file=sys.stderr)
        return 2
    return 0


DATA_HELP = ("Dossier des données, hors du dépôt (défaut : $PATRIMOINE_DATA, sinon <BRAIN_HOME>/app-data/patrimoine)")


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except PriceUnavailable as e:  # tax, risk and propose compute on every line, or not at all
        print(f"patrimoine: no price, nothing computed: {e}", file=sys.stderr)
        return 2


def _main(argv: list[str] | None) -> int:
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

    lt = sub.add_parser("legal-text", help="Lit un texte fiscal que vous avez enregistré (article de code en texte, "
                                           "ou document BOFiP en HTML) ; information, jamais un conseil")
    lt.add_argument("file", type=Path, help="Fichier .txt (article) ou .html (BOFiP), en UTF-8")
    lt.add_argument("--number", default=None, help="Numéro de l'article ou identifiant BOFiP, si le fichier ne le dit pas")
    lt.add_argument("--since", type=dt.date.fromisoformat, default=None,
                    help="Jour où cette version prend effet (AAAA-MM-JJ), pas sa date de publication")

    k = sub.add_parser("risk", help="Garde-fous de risque vs des limites déclarées")
    k.add_argument("--data", default=None, help=DATA_HELP)
    k.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    k.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    e = sub.add_parser("exposure", help="Risque global : exposition cumulée, chocs et volatilité, sur des hypothèses déclarées")
    e.add_argument("--data", default=None, help=DATA_HELP)
    e.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    e.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    p = sub.add_parser("optimize", help="Budget de risque déclaratif (forme close), calcul indicatif")
    p.add_argument("--data", default=None, help=DATA_HELP)
    p.add_argument("--band", type=float, default=0.25, help="Largeur de bande de sensibilité [0,1)")

    pr = sub.add_parser("propose", help="Écarts à la cible déclarée (dérive + impôt latent), calcul indicatif")
    pr.add_argument("--data", default=None, help=DATA_HELP)
    pr.add_argument("--root", default=None,
                   help="Entité racine (défaut : la seule entité que personne ne détient)")
    pr.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    ap = sub.add_parser("api", help="JSON pour le serveur de l'app (lecture : summary, history, allocation, exposure, loans, income, goals, "
                                           "accounts ; écriture, JSON sur stdin : snapshot-add, snapshot-refresh, income-add, goal-set, "
                                           "loan-set, income-remove, goal-remove, loan-remove)")
    ap.add_argument("verb", choices=VERBS)
    ap.add_argument("--data", default=None, help=DATA_HELP)
    ap.add_argument("--root", default=None,
                    help="Entité racine (défaut : la seule entité que personne ne détient)")
    ap.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
    ap.add_argument("--at", default=None, help="Date du calcul, AAAA-MM-JJ (défaut : aujourd'hui)")
    ap.add_argument("--schedule", action="store_true", help="loans : avec l'échéancier complet")

    args = parser.parse_args(argv)
    if args.command == "legal-text":
        try:
            print(json.dumps(_legal_text(args), indent=2, ensure_ascii=False))
        except (OSError, ValueError) as e:
            print(f"patrimoine: {args.file}: {e}", file=sys.stderr)
            return 2
        return 0

    args.data = str(data_home(args.data))
    if args.command == "exposure":
        return _run_exposure(args)
    if args.command == "api":
        at = dt.date.fromisoformat(args.at) if args.at else None
        try:
            doc = run_api(args.verb, Path(args.data), root=args.root, offline=args.offline, today=at,
                          stdin=sys.stdin, schedule=args.schedule)
        except (ValueError, TypeError, KeyError, OSError, PriceUnavailable) as e:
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
        fx = rates(data, args.offline)

        source = price_source(data, args.offline)

        report = consolidate(group, args.root, source, fx, partial=True)
        observation = observe(report)
        d = _report_dict(report, observation)
        (data / "report.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_text(d)
        _print_origins(source, fx)
        return 0

    if args.command == "allocate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = rates(data, args.offline)
        target = load_target(data / "target.yaml")
        source = price_source(data, args.offline)
        report = consolidate(group, args.root, source, fx, partial=True)
        drift = compute_drift(report, target)
        observation = observe_drift(drift)
        d = _drift_dict(drift, observation, report)
        (data / "drift.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_drift(d)
        _print_origins(source, fx)
        return 0

    if args.command == "tax":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = rates(data, args.offline)
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = price_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        observation = observe_tax(tax)
        d = _tax_dict(tax, observation, rules)
        (data / "tax.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_tax(d)
        _print_origins(source, fx)
        return 0

    if args.command == "risk":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        fx = rates(data, args.offline)
        limits = load_limits(data / "limits.yaml")
        source = price_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        risk_report = compute_risk(report, limits)
        observation = observe_risk(risk_report)
        d = _risk_dict(risk_report, observation)
        (data / "risk.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_risk(d)
        _print_origins(source, fx)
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
        fx = rates(data, args.offline)
        target = load_target(data / "target.yaml")
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = price_source(data, args.offline)
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        proposal = compute_proposal(drift, tax)
        observation = observe_proposal(proposal)
        d = _proposal_dict(proposal, observation)
        (data / "cfo_proposal.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_proposal(d)
        _print_origins(source, fx)
        return 0

    return 0
