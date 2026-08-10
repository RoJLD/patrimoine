import json
from pathlib import Path

from patrimoine.cli import main


def test_consolidate_end_to_end_offline(tmp_path, monkeypatch):
    # copy the synthetic fixtures into a fake data dir
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["consolidate", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0

    report = json.loads((data / "report.json").read_text(encoding="utf-8"))
    assert report["net_worth_eur"] == 151000.0
    assert report["by_entity"]["sci"] == 90000.0
    assert report["observation"]["kind"] == "concentration"
    assert report["observation"]["advisory"] is True
