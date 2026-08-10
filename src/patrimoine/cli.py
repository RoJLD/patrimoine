from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

from .allocation import compute_drift
from .cfo import observe, observe_drift
from .consolidate import consolidate
from .loader import load_fx, load_group, load_prices, load_target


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patrimoine")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("consolidate", help="Bilan consolidé du groupe")
    c.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    c.add_argument("--root", default="robin", help="Entité racine")
    c.add_argument("--offline", action="store_true",
                   help="N'utilise que les prix manuels (aucun réseau)")

    a = sub.add_parser("allocate", help="Dérive d'allocation vs une cible déclarée")
    a.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    a.add_argument("--root", default="robin", help="Entité racine")
    a.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")

    args = parser.parse_args(argv)

    if args.command == "consolidate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")

        source = prices  # --offline: manual prices only. Live crypto wiring is added in a later rung.

        report = consolidate(group, args.root, source, fx)
        observation = observe(report)
        d = _report_dict(report, observation)
        (data / "report.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_text(d)
        return 0

    if args.command == "allocate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")
        target = load_target(data / "target.yaml")
        source = prices  # --offline: manual prices only (live wiring is a later rung)
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        observation = observe_drift(drift)
        d = _drift_dict(drift, observation)
        (data / "drift.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_drift(d)
        return 0

    return 0
