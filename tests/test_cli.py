import json
from pathlib import Path

import pytest

from patrimoine.cli import main


def test_consolidate_end_to_end_offline(tmp_path):
    # copy the synthetic fixtures into a fake data dir
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["consolidate", "--data", str(data), "--offline", "--root", "alex"])
    assert rc == 0

    report = json.loads((data / "report.json").read_text(encoding="utf-8"))
    assert report["net_worth_eur"] == 151000.0
    assert report["by_entity"]["sci"] == 90000.0
    assert report["observation"]["kind"] == "concentration"
    assert report["observation"]["advisory"] is True


def test_allocate_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["allocate", "--data", str(data), "--offline", "--root", "alex"])
    assert rc == 0

    d = json.loads((data / "drift.json").read_text(encoding="utf-8"))
    assert d["base_eur"] == 241000.0
    assert sum(cd["delta_eur"] for cd in d["drifts"]) == pytest.approx(0.0, abs=1e-6)
    assert d["drifts"][0]["asset_class"] == "real_estate"   # largest drift first
    assert d["observation"]["kind"] == "drift"
    assert d["observation"]["advisory"] is True


def test_tax_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["tax", "--data", str(data), "--offline", "--root", "alex"])
    assert rc == 0

    d = json.loads((data / "tax.json").read_text(encoding="utf-8"))
    assert d["latent_tax_eur"] == pytest.approx(11547.0)
    assert d["after_tax_net_worth_eur"] == pytest.approx(139453.0)
    assert d["observation"]["kind"] == "tax"
    assert d["observation"]["advisory"] is True
    crypto = next(r for r in d["rates"] if r["asset_class"] == "crypto")
    assert crypto["rate"] == 0.314
    assert "CGI 200 C" in crypto["basis"]["articles"]


def test_tax_says_when_a_rate_is_the_owners(tmp_path, capsys):
    fixtures = Path(__file__).parent / "fixtures"
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "tax_rules.yaml"):
        (tmp_path / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["tax", "--data", str(tmp_path), "--offline"]) == 0
    d = json.loads((tmp_path / "tax.json").read_text(encoding="utf-8"))
    crypto = next(r for r in d["rates"] if r["asset_class"] == "crypto")
    assert (crypto["rate"], crypto["basis"]) == (0.10, None)
    assert "taux différent du taux par défaut" in capsys.readouterr().out


def test_legal_text_names_the_rates_that_rest_on_the_article(tmp_path, capsys):
    text = tmp_path / "article.txt"
    text.write_text("Article 200 C\n\nLes plus-values de l'article 150 VH bis sont imposées.\n", encoding="utf-8")
    assert main(["legal-text", str(text), "--since", "2023-01-01"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert (d["number"], d["cites"], d["in_force_since"]) == ("200 C", ["150 VH bis"], "2023-01-01")
    assert [(r["asset_class"], r["regime"]) for r in d["rates"]] == [("crypto", "IR"), ("stablecoin", "IR")]


def test_legal_text_refuses_a_file_it_cannot_read(tmp_path, capsys):
    assert main(["legal-text", str(tmp_path / "absent.txt")]) == 2
    text = tmp_path / "article.txt"
    text.write_text("Sans numéro.\n", encoding="utf-8")
    assert main(["legal-text", str(text)]) == 2
    assert "no article number" in capsys.readouterr().err


def test_risk_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "limits.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["risk", "--data", str(data), "--offline", "--root", "alex"])
    assert rc == 0
    d = json.loads((data / "risk.json").read_text(encoding="utf-8"))
    assert d["base_eur"] == 241000.0
    breaches = [c for c in d["checks"] if c["breached"]]
    assert breaches and breaches[0]["label"] == "real_estate"
    assert breaches[0]["headroom_eur"] == pytest.approx(-59500.0)
    assert d["observation"]["kind"] == "risk"
    assert d["observation"]["advisory"] is True


def test_optimize_end_to_end(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    (data / "risk_model.yaml").write_text((fixtures / "risk_model.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["optimize", "--data", str(data), "--band", "0.25"])
    assert rc == 0
    d = json.loads((data / "proposal.json").read_text(encoding="utf-8"))
    assert d["method"] == "diagonal_risk_budget"
    assert sum(v for v in d["target"].values()) == pytest.approx(1.0)
    assert d["proposals"][0]["asset_class"] == "cash"
    assert d["observation"]["kind"] == "optimizer"
    assert d["observation"]["advisory"] is True
    assert d["assumptions"]


def test_optimize_rejects_bad_band(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    (data / "risk_model.yaml").write_text((fixtures / "risk_model.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["optimize", "--data", str(data), "--band", "1.5"])


def test_propose_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["propose", "--data", str(data), "--offline", "--root", "alex"])
    assert rc == 0
    d = json.loads((data / "cfo_proposal.json").read_text(encoding="utf-8"))
    assert d["legs"][0]["asset_class"] == "real_estate"
    assert d["legs"][0]["direction"] == "au-dessus de la cible"
    assert d["legs"][0]["latent_tax_eur"] == pytest.approx(7500.0)
    assert d["observation"]["kind"] == "proposal"
    assert d["observation"]["advisory"] is True


def test_root_defaults_to_the_groups_one_root(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    assert main(["consolidate", "--data", str(data), "--offline"]) == 0
    report = json.loads((data / "report.json").read_text(encoding="utf-8"))
    assert report["root_id"] == "alex"
    assert report["net_worth_eur"] == 151000.0
