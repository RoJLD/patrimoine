from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

from .cfo import observe
from .consolidate import consolidate
from .loader import load_fx, load_group, load_prices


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patrimoine")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("consolidate", help="Bilan consolidé du groupe")
    c.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    c.add_argument("--root", default="robin", help="Entité racine")
    c.add_argument("--offline", action="store_true",
                   help="N'utilise que les prix manuels (aucun réseau)")
    args = parser.parse_args(argv)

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
