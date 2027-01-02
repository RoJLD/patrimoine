"""The pages' verbs (wi-patrimoine-pages): the accounts view, an account's lines merged into a date's snapshot, and
the owner's entries (income, goals, loans) written to their formats. Invented data only."""

import datetime as dt
import io
import json
import shutil
from pathlib import Path

import pytest
import yaml

from patrimoine.api import WRITES, run
from patrimoine.cli import main
from patrimoine.entries import base_snapshot, merge_lines
from patrimoine.formats import FormatTooNew
from patrimoine.income import load_goals, load_income
from patrimoine.loans import load_loans
from patrimoine.snapshots import load_snapshot, load_snapshots
from patrimoine.valuation import PriceUnavailable

FIXTURES = Path(__file__).parent / "fixtures"
DAY = dt.date(2026, 6, 30)


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        shutil.copy(FIXTURES / name, d / name)
    return d


def call(verb, data, body=None, today=DAY):
    stdin = io.StringIO(json.dumps(body)) if body is not None else None
    return run(verb, data, offline=True, today=today, stdin=stdin)


def bank(qty, **kw):
    return {"account_id": "alex_bank", "instrument": "EUR", "quantity": qty, "asset_class": "cash", **kw}


# --- the first start, and the accounts added -----------------------------------------------------------------------

def test_a_first_start_from_an_empty_folder_to_a_net_worth(tmp_path):
    home = tmp_path / "not" / "made"
    view = call("accounts", home)
    assert view["from"] is None and view["accounts"] == [] and "real_estate" in view["asset_classes"]
    out = call("account-add", home, {"owner": " Zoé Martin ", "label": "Livret d'épargne", "kind": "bank"})
    assert out["started"] is True and out["added"]["id"] == "zoe_martin_livret_d_epargne"
    for verb in ("summary", "history", "allocation", "loans", "income", "goals", "accounts", "collect"):
        call(verb, home)
    assert call("summary", home)["net_worth_eur"] == 0.0
    line = {"account_id": out["added"]["id"], "instrument": "EUR", "quantity": 1200.0, "asset_class": "cash"}
    assert call("snapshot-add", home, {"merge": True, "lines": [line]})["net_worth_eur"] == 1200.0
    with pytest.raises(PriceUnavailable, match="no price for instrument 'XYZ'"):   # a missing price still fails by name
        call("snapshot-add", home, {"merge": True, "lines": [{**line, "instrument": "XYZ"}]})


def test_account_add_keeps_the_group_as_written_and_gives_a_free_id(data):
    raw = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    raw["accounts"][0]["memo"] = "kept"
    (data / "group.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    body = {"entity_id": "alex", "label": "PEA", "kind": "pea", "currency": "eur"}
    out = call("account-add", data, body)
    assert out["added"] == {"id": "alex_pea_2", "entity_id": "alex", "kind": "pea", "label": "PEA", "currency": "EUR"}
    assert out["started"] is False and out["count"] == 6
    after = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    assert after == {**raw, "accounts": [*raw["accounts"], out["added"]]}
    for bad, why in (({**body, "entity_id": "ghost"}, "unknown entity"), ({**body, "label": " "}, "a name"),
                     ({**body, "owner": "Zoé"}, "already has"), ({**body, "kind": "piggy"}, "kind")):
        with pytest.raises(ValueError, match=why):
            call("account-add", data, bad)
    assert yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8")) == after


@pytest.mark.parametrize("left", ["snapshots/2026-05-31.yaml", "loans.yaml", "income.yaml", "goals.yaml"])
def test_entries_without_their_group_are_never_a_first_start(tmp_path, left):
    (tmp_path / left).parent.mkdir(exist_ok=True)
    (tmp_path / left).write_text("v: 1\n", encoding="utf-8")
    for verb, body in (("accounts", None), ("account-add", {"owner": "Zoé", "label": "A", "kind": "bank"})):
        with pytest.raises(FileNotFoundError):
            call(verb, tmp_path, body)
    assert not (tmp_path / "group.yaml").exists()


# --- a PEA's own facts, and the latent tax of what the page entered -------------------------------------------------

def test_what_the_page_entered_is_what_the_tax_reads(tmp_path, capsys):
    home = tmp_path / "home"
    pea = call("account-add", home, {"owner": "Zoé", "label": "Mon PEA", "kind": "pea"})["added"]["id"]
    line = {"account_id": pea, "instrument": "CW8", "quantity": 10.0, "asset_class": "equity", "price": 200.0, "cost_basis": 1500.0}
    call("snapshot-add", home, {"merge": True, "lines": [line]})
    before = call("tax", home)
    assert (before["as_of"], before["latent_tax_eur"]) == (DAY.isoformat(), 157.0)
    assert call("account-set", home, {"id": pea, "opened": "2019-03-01", "contributions": 1400})["set"]["opened"] == "2019-03-01"
    after = call("tax", home)
    assert (after["latent_tax_eur"], after["after_tax_net_worth_eur"]) == (111.6, 1888.4)
    assert after["lines"][0]["label"] == "Mon PEA" and after["lines"][0]["notes"] == []
    seen = call("accounts", home)["accounts"][0]
    assert (seen["opened"], seen["contributions"]) == ("2019-03-01", 1400.0)
    assert main(["tax", "--data", str(home), "--offline"]) == 0
    assert "PEA « Mon PEA » 18.6%" in capsys.readouterr().out


def test_account_set_changes_what_it_names_alone(data):
    raw = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    raw["accounts"][1]["memo"] = "kept"
    (data / "group.yaml").write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    call("account-set", data, {"id": "alex_pea", "opened": "2020-01-02", "contributions": 10.5})
    call("account-set", data, {"id": "alex_pea", "contributions": None})
    after = yaml.safe_load((data / "group.yaml").read_text(encoding="utf-8"))
    assert after["accounts"][1] == {**raw["accounts"][1], "opened": dt.date(2020, 1, 2)}
    assert {**after, "accounts": None} == {**raw, "accounts": None}
    for bad, why in (({"id": "ghost", "contributions": 1}, "no account"), ({"id": "alex_bank", "contributions": 1}, "a PEA's"),
                     ({"id": "alex_pea"}, "nothing to change"), ({"id": "alex_pea", "opened": "2027-01-01"}, "future"),
                     ({"id": "alex_pea", "contributions": 0}, "above 0")):
        with pytest.raises(ValueError, match=why):
            call("account-set", data, bad)


# --- the accounts view ---------------------------------------------------------------------------------------------

def test_accounts_without_a_snapshot_lists_the_groups_positions_unpriced(data):
    doc = call("accounts", data)
    assert doc["from"] == "group.yaml" and doc["as_of"] is None
    assert [a["id"] for a in doc["accounts"]] == ["alex_crypto", "alex_pea", "alex_bank", "holding_cto", "sci_immo"]
    immo = doc["accounts"][-1]
    assert immo["entity_name"] == "SCI" and immo["kind"] == "real_estate" and immo["value_eur"] is None
    assert immo["lines"][0]["instrument"] == "APPT_A" and immo["lines"][0]["price"] is None
    assert {e["id"] for e in doc["entities"]} == {"alex", "holding", "sci"}
    assert "real_estate" in doc["asset_classes"]


def test_accounts_values_the_latest_snapshot_at_its_frozen_prices_and_fx(data):
    lines = [bank(1000.0, price=1.0),
             {"account_id": "holding_cto", "instrument": "MSFT", "quantity": 2.0, "asset_class": "equity",
              "price": 400.0, "currency": "USD"}]
    call("snapshot-add", data, {"date": "2026-05-31", "lines": lines, "liabilities": []})
    doc = call("accounts", data)
    assert doc["from"] == "snapshot" and doc["as_of"] == "2026-05-31"
    by_id = {a["id"]: a for a in doc["accounts"]}
    assert by_id["holding_cto"]["value_eur"] == pytest.approx(2 * 400.0 * 0.9)   # USD at the snapshot's rate
    assert by_id["holding_cto"]["lines"][0]["price_source"] == "manuel"
    assert by_id["alex_pea"]["lines"] == [] and by_id["alex_pea"]["value_eur"] == 0.0


# --- an account's lines merged -------------------------------------------------------------------------------------

def test_the_first_merge_starts_from_the_groups_positions_priced_now(data):
    out = call("snapshot-add", data, {"date": "2026-05-31", "merge": True, "lines": [bank(5000.0, price=1.0)]})
    assert out["merged_into"] is None
    snap = load_snapshot(data / "snapshots" / "2026-05-31.yaml")
    assert len(snap.lines) == 5
    assert {ln.instrument: ln.quantity for ln in snap.lines}["EUR"] == 5000.0
    # the group's 151000 with 15000 less cash
    assert out["net_worth_eur"] == pytest.approx(151000.0 - 15000.0)
    assert [x.id for x in snap.liabilities] == ["sci_loan"]


def test_a_merge_replaces_one_line_and_keeps_every_other_frozen(data):
    call("snapshot-add", data, {"date": "2026-05-31"})
    out = call("snapshot-add", data, {"date": "2026-06-30", "merge": True,
                                      "lines": [{"account_id": "alex_crypto", "instrument": "BTC", "quantity": 0.5,
                                                 "asset_class": "crypto", "price": 50000.0}]})
    assert out["merged_into"] == "2026-05-31"
    snap = load_snapshot(data / "snapshots" / "2026-06-30.yaml")
    by = {ln.instrument: ln for ln in snap.lines}
    assert by["BTC"].price == 50000.0 and by["BTC"].price_date == DAY
    assert by["CW8"].price == 20.0 and by["CW8"].price_date == dt.date(2026, 5, 31)   # carried, its date kept
    assert out["net_worth_eur"] == pytest.approx(151000.0 - 0.5 * 10000.0)
    # the earlier snapshot is untouched
    assert {ln.instrument: ln.price for ln in load_snapshots(data)[0].lines}["BTC"] == 60000.0


def test_a_merge_into_its_own_date_retakes_that_snapshot_and_a_zero_removes_a_line(data):
    call("snapshot-add", data, {"date": "2026-06-30", "merge": True, "lines": [bank(100.0, price=1.0)]})
    call("snapshot-add", data, {"date": "2026-06-30", "merge": True,
                                "lines": [{"account_id": "holding_cto", "instrument": "AAPL", "quantity": 0,
                                           "asset_class": "equity"}]})
    snap = load_snapshot(data / "snapshots" / "2026-06-30.yaml")
    assert "AAPL" not in {ln.instrument for ln in snap.lines}
    assert {ln.instrument: ln.quantity for ln in snap.lines}["EUR"] == 100.0
    assert len(load_snapshots(data)) == 1


def test_a_merge_keeps_what_the_line_cost_and_never_makes_it_up(data):
    def pea(quantity, **kw):
        line = {"account_id": "alex_pea", "instrument": "CW8", "quantity": quantity, "asset_class": "equity", "price": 21.0}
        call("snapshot-add", data, {"merge": True, "lines": [{**line, **kw}]})
        accounts = {a["id"]: a["lines"] for a in call("accounts", data)["accounts"]}
        return accounts["alex_pea"][0]["cost_basis"]

    assert pea(100.0) == 1500.0                       # a new price alone
    assert pea(40.0) == 600.0                         # some sold: the average cost
    with pytest.raises(ValueError, match="from 40.0 to 50.0.*600.00 before"):
        pea(50.0)
    assert pea(50.0, cost_basis=820.0) == 820.0
    assert pea(60.0, cost_basis=None) is None         # said unknown
    assert pea(70.0) is None                          # nothing known, nothing to lose
    call("snapshot-add", data, {"merge": True, "lines": [bank(25000.0, price=1.0)]})   # a balance goes up freely
    assert [ln["cost_basis"] for a in call("accounts", data)["accounts"] for ln in a["lines"]
            if ln["instrument"] == "EUR"] == [25000.0]


def test_a_merge_needs_its_lines_and_each_lines_quantity(data):
    with pytest.raises(ValueError, match="merge takes"):
        call("snapshot-add", data, {"merge": True})
    with pytest.raises(ValueError, match="quantity"):
        call("snapshot-add", data, {"merge": True, "lines": [{"account_id": "alex_bank", "instrument": "EUR"}]})
    with pytest.raises(ValueError, match="unknown account"):
        call("snapshot-add", data, {"merge": True, "lines": [{**bank(1.0), "account_id": "ghost"}]})
    assert not (data / "snapshots").exists()


def test_merge_lines_and_the_base_snapshot_alone():
    base = [bank(1.0), {"account_id": "a", "instrument": "X", "quantity": 2.0}]
    out = merge_lines(base, [bank(3.0), {"account_id": "a", "instrument": "Y", "quantity": 1.0},
                             {"account_id": "a", "instrument": "X", "quantity": 0}])
    assert [(ln["instrument"], ln["quantity"]) for ln in out] == [("EUR", 3.0), ("Y", 1.0)]
    assert base[0]["quantity"] == 1.0   # the base is not changed in place
    assert base_snapshot([], DAY) is None


# --- income, goals, loans --------------------------------------------------------------------------------------------

def test_income_add_appends_and_keeps_what_was_written(data):
    (data / "income.yaml").write_text(yaml.safe_dump({"v": 1, "income": [
        {"date": "2026-02-01", "entity_id": "alex", "kind": "dividend", "amount": 10.0, "memo": "kept"}]}),
        encoding="utf-8")
    out = call("income-add", data, {"date": "2026-03-05", "entity_id": "sci", "kind": "rent", "amount": 1000.0,
                                     "label": "Loyer"})
    assert out["count"] == 2 and out["added"]["kind"] == "rent" and out["added"]["date"] == "2026-03-05"
    raw = yaml.safe_load((data / "income.yaml").read_text(encoding="utf-8"))
    assert raw["v"] == 1 and raw["income"][0]["memo"] == "kept"
    assert raw["income"][1]["date"] == dt.date(2026, 3, 5)   # a date, not a quoted string
    assert [r.kind.value for r in load_income(data / "income.yaml")] == ["dividend", "rent"]
    months = call("income", data)["months"]
    assert months[1]["total_eur"] == pytest.approx(600.0)   # the SCI's rent, 60 % held


def test_income_add_refuses_an_unknown_entity_a_zero_and_a_newer_file(data):
    with pytest.raises(ValueError, match="unknown entity"):
        call("income-add", data, {"date": "2026-03-05", "entity_id": "ghost", "kind": "rent", "amount": 1.0})
    with pytest.raises(ValueError, match="other than zero"):
        call("income-add", data, {"date": "2026-03-05", "entity_id": "alex", "kind": "rent", "amount": 0})
    with pytest.raises(ValueError):
        call("income-add", data, {"date": "2026-03-05", "entity_id": "alex", "kind": "salary", "amount": 1.0})
    (data / "income.yaml").write_text("v: 2\nincome: []\n", encoding="utf-8")
    with pytest.raises(FormatTooNew):
        call("income-add", data, {"date": "2026-03-05", "entity_id": "alex", "kind": "rent", "amount": 1.0})
    assert (data / "income.yaml").read_text(encoding="utf-8") == "v: 2\nincome: []\n"


def test_goal_set_adds_then_replaces_by_id(data):
    goal = {"id": "g1", "label": "Cible", "target_net_worth_eur": 200000.0, "by": "2027-06-30"}
    assert call("goal-set", data, goal)["replaced"] is False
    again = call("goal-set", data, {**goal, "target_net_worth_eur": 250000.0})
    assert again["replaced"] is True and again["count"] == 1
    assert load_goals(data / "goals.yaml")[0].target_net_worth_eur == 250000.0
    assert call("goals", data)["goals"][0]["gap_eur"] == pytest.approx(250000.0 - 151000.0)
    with pytest.raises(ValueError, match="positive"):
        call("goal-set", data, {**goal, "target_net_worth_eur": -1})


def test_loan_set_adds_then_replaces_and_checks_its_entity_and_rate(data):
    loan = {"id": "l1", "entity_id": "sci", "label": "Prêt", "principal": 1200.0, "annual_rate": 0.0,
            "months": 12, "start": "2026-01-01"}
    out = call("loan-set", data, loan)
    assert out == {"verb": "loan-set", "id": "l1", "replaced": False, "count": 1, "payment": 100.0,
                   "note": out["note"]}
    assert call("loan-set", data, {**loan, "principal": 2400.0})["payment"] == 200.0
    assert load_loans(data / "loans.yaml")[0].principal == 2400.0
    assert call("loans", data)["loans"][0]["remaining"] == 1400.0
    with pytest.raises(ValueError, match="unknown entity"):
        call("loan-set", data, {**loan, "entity_id": "ghost"})
    with pytest.raises(ValueError):
        call("loan-set", data, {**loan, "annual_rate": 3.5})


def test_income_remove_takes_out_the_one_record_it_names(data):
    rent = {"date": "2026-03-05", "entity_id": "sci", "kind": "rent", "amount": 1000.0, "label": "Loyer"}
    for body in (rent, rent, {**rent, "date": "2026-04-05"}):
        call("income-add", data, body)
    listed = call("income", data)["records"]
    assert [r["date"] for r in listed] == ["2026-03-05", "2026-03-05", "2026-04-05"]
    assert listed[0] == {**rent, "currency": "EUR"}
    out = call("income-remove", data, listed[0])
    assert out["count"] == 2 and out["removed"]["label"] == "Loyer"
    assert [r.date.isoformat() for r in load_income(data / "income.yaml")] == ["2026-03-05", "2026-04-05"]
    with pytest.raises(ValueError, match="no income record"):
        call("income-remove", data, {**rent, "amount": 999.0})
    assert len(load_income(data / "income.yaml")) == 2


def test_goal_and_loan_remove_by_id_and_refuse_an_unknown_one(data):
    call("goal-set", data, {"id": "g1", "label": "A", "target_net_worth_eur": 1.0, "by": "2030-01-01"})
    call("goal-set", data, {"id": "g2", "label": "B", "target_net_worth_eur": 2.0, "by": "2030-01-01"})
    assert call("goal-remove", data, {"id": "g1"})["count"] == 1
    assert [g.id for g in load_goals(data / "goals.yaml")] == ["g2"]
    loan = {"id": "l1", "entity_id": "sci", "label": "Prêt", "principal": 1200.0, "annual_rate": 0.0, "months": 12,
            "start": "2026-01-01"}
    call("loan-set", data, loan)
    assert call("loan-remove", data, {"id": "l1"}) == {"verb": "loan-remove", "id": "l1", "removed": True, "count": 0,
                                                     "note": call("loans", data)["note"]}
    assert load_loans(data / "loans.yaml") == []
    with pytest.raises(ValueError, match="no goals entry"):
        call("goal-remove", data, {"id": "ghost"})
    with pytest.raises(ValueError, match="names the id"):
        call("loan-remove", data, {})


def test_a_write_verbs_body_is_a_json_object(data):
    assert set(WRITES) == {"import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove", "goal-remove",
                           "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read"}
    with pytest.raises(TypeError, match="JSON object"):
        run("goal-set", data, today=DAY, stdin=io.StringIO("[]"))


def test_cli_api_accounts(data, capsys):
    assert main(["api", "accounts", "--data", str(data)]) == 0
    assert json.loads(capsys.readouterr().out)["verb"] == "accounts"


def test_cli_api_reports_a_failure_on_one_line(data, capsys, monkeypatch):
    loan = {"id": "l1", "entity_id": "sci", "label": "x", "principal": 1.0, "annual_rate": 3.5, "months": 12,
            "start": "2026-01-01"}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(loan)))
    assert main(["api", "loan-set", "--data", str(data)]) == 2
    err = capsys.readouterr().err.strip()
    assert err.startswith("patrimoine api loan-set: annual_rate:") and "\n" not in err
    assert main(["api", "summary", "--data", str(data / "nowhere")]) == 2
    assert "missing file" in capsys.readouterr().err
