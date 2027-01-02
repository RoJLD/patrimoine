"""The gain of each crypto sale (form 2086). Invented data; the first figures are the worked example of the form's notice."""

import datetime as dt
import io
import json
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import old_formats
from patrimoine.api import run
from patrimoine.formats import FormatTooNew

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = dt.date(2027, 1, 2)


@pytest.fixture
def data(tmp_path):
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    return tmp_path


def _write(data, verb, **body):
    return run(verb, data, offline=True, today=TODAY, stdin=io.StringIO(json.dumps(body)))


def _buy(data, date, amount, **more):
    return _write(data, "crypto-add", kind="purchase", date=date, amount_eur=amount, **more)


def _sell(data, date, price, portfolio, **more):
    return _write(data, "crypto-add", kind="sale", date=date, amount_eur=price, portfolio_eur=portfolio, **more)


def _view(data, **kw):
    return run("crypto-sales", data, offline=True, today=TODAY, **kw)


def test_the_notice_s_example(data):
    _buy(data, "2026-01-10", 1000)
    _sell(data, "2026-08-10", 1300, 1300)   # entered first, counted second
    _sell(data, "2026-03-10", 450, 1200)
    first, last = _view(data)["sales"]
    assert (first["gain_eur"], first["cost_share_eur"]) == (75.0, 375.0)
    assert (last["gain_eur"], last["used_eur"], last["cost_left_eur"]) == (675.0, 375.0, 625.0)
    assert _view(data)["years"] == [{"year": 2026, "sales": 2, "total_eur": 1750.0, "gain_eur": 750.0, "exempt": False, "box": "3AN"}]


def test_fees_lower_the_gain_but_not_the_share_of_the_cost(data):
    _buy(data, "2026-01-10", 1000)
    _sell(data, "2026-03-10", 450, 1200, fees_eur=10)
    sale = _view(data)["sales"][0]
    assert (sale["net_eur"], sale["cost_share_eur"], sale["gain_eur"]) == (440.0, 375.0, 65.0)


def test_a_purchase_after_a_sale_counts_in_the_next_one_only(data):
    _buy(data, "2026-01-10", 1000)
    _sell(data, "2026-03-10", 500, 1000)
    _buy(data, "2026-04-10", 300)
    _sell(data, "2026-05-10", 400, 400)
    assert [s["gain_eur"] for s in _view(data)["sales"]] == [0.0, -400.0]


def test_the_exemption_goes_up_to_305_euros_net_a_year_and_a_loss_has_its_box(data):
    _buy(data, "2024-01-10", 2000)
    _sell(data, "2024-03-10", 306, 4000, fees_eur=1)
    _sell(data, "2025-03-10", 305.01, 1000)
    years = _view(data)["years"]
    assert [(y["year"], y["exempt"], y["box"]) for y in years] == [(2025, False, "3BN"), (2024, True, None)]


def test_a_sale_without_a_purchase_is_said(data):
    _sell(data, "2026-03-10", 450, 1200)
    sale = _view(data)["sales"][0]
    assert (sale["no_purchase"], sale["gain_eur"]) == (True, 450.0)


def test_a_removal_computes_the_next_sales_again_and_keeps_what_it_does_not_know(data):
    shutil.copy(old_formats("crypto-sales")[0], data / "crypto_sales.yaml")
    assert _view(data)["sales"][0]["gain_eur"] == 75.0
    assert _buy(data, "2026-01-01", 200)["id"] == "purchase_2026_01_01_2"
    assert _view(data)["sales"][0]["gain_eur"] == 0.0
    _write(data, "crypto-remove", id="purchase_2026_01_01_2")
    assert _view(data)["sales"][0]["gain_eur"] == 75.0
    assert yaml.safe_load((data / "crypto_sales.yaml").read_text(encoding="utf-8"))["operations"][0]["note"] == "kept as written"


@pytest.mark.parametrize("body, said", [
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": 450}, "portfolio_eur"),
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": 450, "portfolio_eur": 400}, "portfolio_eur"),
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": 450, "portfolio_eur": 900, "fees_eur": 450}, "fees_eur"),
    ({"kind": "sale", "date": "2018-12-31", "amount_eur": 450, "portfolio_eur": 900}, "2019-01-01"),
    ({"kind": "purchase", "date": "2026-03-10", "amount_eur": 0}, "amount_eur"),
    ({"kind": "purchase", "date": "2026-03-10", "amount_eur": -5}, "amount_eur"),
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": 0, "portfolio_eur": 900}, "amount_eur"),
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": -5, "portfolio_eur": 900}, "amount_eur"),
    ({"kind": "sale", "date": "2026-03-10", "amount_eur": 5, "portfolio_eur": -900}, "portfolio_eur"),
    ({"kind": "purchase", "date": "2026-03-10", "amount_eur": float("nan")}, "amount_eur"),
    ({"kind": "purchase", "date": "2026-03-10", "amount_eur": 10, "fees_eur": 1}, "purchase"),
    ({"kind": "purchase", "date": "2027-01-03", "amount_eur": 10}, "day to come"),
    ({"kind": "purchase", "date": "2026-03-10", "amount_eur": 10, "entity_id": "nobody"}, "nobody")])
def test_what_the_form_could_not_hold_is_refused(data, body, said):
    with pytest.raises(ValueError, match=said):
        _write(data, "crypto-add", **body)
    assert not (data / "crypto_sales.yaml").exists()


def test_a_newer_file_and_a_company_are_refused(data):
    with pytest.raises(ValueError, match="not a person"):
        _view(data, root="holding")
    (data / "crypto_sales.yaml").write_text("v: 2\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        _buy(data, "2026-01-10", 10)
