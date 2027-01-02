"""The owner's entries from the app's forms (wi-patrimoine-pages): an account added (the first one makes ``group.yaml``),
an account's lines merged into the snapshot of a date, an income record added or removed, a goal or a loan set or
removed by its id.

Each entry is checked against its format's model (``snapshot``, ``income``, ``goals``, ``loans`` v1, docs/formats.md)
before the whole file is written again, atomically. A file of a newer format is refused, never overwritten; the
entries already there are kept as they were written (their unknown keys included), the file's comments are not.
Nothing here prices, forecasts or advises: the owner's figures are stored as given.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import unicodedata
from pathlib import Path

import yaml

from .crypto_sales import FILE as CRYPTO_SALES
from .crypto_sales import CryptoOperation, check_operation
from .datahome import write_atomic
from .formats import KNOWN, check_version
from .income import Goal, IncomeRecord
from .loans import Loan
from .model import Account, AccountKind, Entity, EntityKind, FiscalRegime, Group
from .snapshots import FOLDER, Snapshot

DATE_FIELDS = ("date", "by", "start", "price_date")


def _plain(model) -> dict:
    """The model as YAML writes it: enums as their values, dates as dates (unquoted), no empty optional."""
    out = model.model_dump(mode="json", exclude_none=True)
    for k in DATE_FIELDS:
        if isinstance(out.get(k), str):
            out[k] = dt.date.fromisoformat(out[k])
    return out


def _read(path: Path, fmt: str) -> dict:
    if not path.exists():
        return {}
    return dict(check_version(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, fmt, str(path)))


def _write(path: Path, fmt: str, raw: dict, key: str, items: list) -> None:
    body = {"v": KNOWN[fmt], **{k: v for k, v in raw.items() if k not in ("v", key)}, key: items}
    write_atomic(path, yaml.safe_dump(body, sort_keys=False, allow_unicode=True))


def _entity(group: Group, entity_id: str, what: str) -> None:
    if entity_id not in group.entity_ids():
        raise ValueError(f"{what}: unknown entity {entity_id!r}")


def _upsert(items: list, entry: dict) -> tuple[list, bool]:
    """``items`` with ``entry`` in place of the item of the same id (``True``), else appended (``False``)."""
    out, replaced = [], False
    for it in items:
        if isinstance(it, dict) and str(it.get("id")) == entry["id"]:
            out.append(entry)
            replaced = True
        else:
            out.append(it)
    return (out, True) if replaced else ([*out, entry], False)


# --- accounts --------------------------------------------------------------------------------------------------------

def is_fresh(data: Path) -> bool:
    """Whether nothing was entered in ``data`` yet. Entries without their ``group.yaml`` are a file lost or a wrong
    folder, never a first start: a new group would hide them."""
    if any((data / f"{n}.yaml").exists() for n in ("group", "loans", "income", "goals", "personal", "crypto_sales")):
        return False
    return not any((data / FOLDER).glob("*.yaml"))


def _new_id(text: str, taken: set[str]) -> str:
    """An id from what the owner typed: ASCII letters, digits and ``_``, a number after it when it is taken."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:40].strip("_") or "x"
    found, n = base, 2
    while found in taken:
        found, n = f"{base}_{n}", n + 1
    return found


def _named(body: dict, key: str, what: str) -> str:
    text = str(body.get(key) or "").strip()
    if not text:
        raise ValueError(f"{key}: {what}")
    return text


def add_account(data: Path, body: dict) -> dict:
    """Add an account ``{label, kind, currency?}`` to ``group.yaml``: to the entity ``entity_id`` names, or, in a data
    folder where nothing was entered yet, to the person ``owner`` names, and the file is made. The ids are given here.
    What the file already says is kept (its unknown keys included), its comments are not."""
    path = data / "group.yaml"
    label = _named(body, "label", "an account has a name")
    started = is_fresh(data)
    if started:
        name = _named(body, "owner", "the first account names its owner")
        owner = Entity(id=_new_id(name, set()), name=name, kind=EntityKind.PERSONNE_PHYSIQUE,
                       fiscal_regime=FiscalRegime.IR)
        raw = {"entities": [owner.model_dump(mode="json")], "ownerships": [], "accounts": [], "positions": []}
        entity_id = owner.id
    else:
        if body.get("owner"):
            raise ValueError("owner: this folder already has its entities, name one with entity_id")
        raw = dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
        entity_id = str(body.get("entity_id") or "")
        _entity(Group.model_validate(raw), entity_id, f"account {label}")
    taken = {str(a["id"]) for a in raw["accounts"]}
    account = Account(id=_new_id(f"{entity_id} {label}", taken), entity_id=entity_id, kind=body.get("kind"),
                      label=label, currency=str(body.get("currency") or "EUR").upper())
    raw["accounts"] = [*raw["accounts"], account.model_dump(mode="json", exclude_none=True)]
    Group.model_validate(raw)
    write_atomic(path, yaml.safe_dump(raw, sort_keys=False, allow_unicode=True))
    return {"added": account.model_dump(mode="json", exclude_none=True), "started": started, "count": len(raw["accounts"])}


def _check_pea(account: Account, today: dt.date) -> None:
    if account.kind is not AccountKind.PEA:
        raise ValueError(f"account {account.id}: opened and contributions are a PEA's")
    if account.opened is not None and account.opened > today:
        raise ValueError(f"opened: {account.opened} is in the future")
    if account.contributions is not None and not (math.isfinite(account.contributions) and account.contributions > 0.0):
        raise ValueError("contributions: an amount above 0, in euros")


def set_account(data: Path, body: dict, today: dt.date) -> dict:
    """What the tax of a PEA rests on, ``{id, opened?, contributions?}``, written on its account in ``group.yaml``: the day it
    was opened, and the euros paid in since. What the body does not name is kept; ``null`` removes it. The file's other
    keys stay, its comments do not."""
    path = data / "group.yaml"
    raw = dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    wanted = _named(body, "id", "the account's id")
    at = next((i for i, a in enumerate(raw.get("accounts") or []) if str(a.get("id")) == wanted), None)
    if at is None:
        raise ValueError(f"no account {wanted!r}")
    given = {k: body[k] for k in ("opened", "contributions") if k in body}
    if not given:
        raise ValueError("opened, contributions: nothing to change")
    account = Account.model_validate({**raw["accounts"][at], **given})
    _check_pea(account, today)
    entry = {k: v for k, v in raw["accounts"][at].items() if k not in given}
    entry.update({k: getattr(account, k) for k in given if getattr(account, k) is not None})
    raw["accounts"] = [*raw["accounts"][:at], entry, *raw["accounts"][at + 1:]]
    Group.model_validate(raw)
    write_atomic(path, yaml.safe_dump(raw, sort_keys=False, allow_unicode=True))
    return {"set": account.model_dump(mode="json", exclude_none=True)}


# --- income, goals, loans ----------------------------------------------------------------------------------------

def add_income(data: Path, group: Group, body: dict) -> dict:
    """Append one income record to ``income.yaml``: its entity known, its amount a number other than zero (a
    negative one corrects an earlier record)."""
    rec = IncomeRecord.model_validate(body)
    _entity(group, rec.entity_id, f"income {rec.date}")
    if not math.isfinite(rec.amount) or rec.amount == 0.0:
        raise ValueError(f"income {rec.date}: the amount is a number other than zero")
    path = data / "income.yaml"
    raw = _read(path, "income")
    items = [*(raw.get("income") or []), _plain(rec)]
    _write(path, "income", raw, "income", items)
    return {"added": rec.model_dump(mode="json", exclude_none=True), "count": len(items)}


def add_crypto_operation(data: Path, group: Group, root: str, body: dict, today: dt.date) -> dict:
    """Append one purchase or sale of cryptos to ``crypto_sales.yaml``, the root's when the body names no entity; its id
    is made here."""
    op = CryptoOperation.model_validate({"entity_id": root, **body, "id": ""})
    _entity(group, op.entity_id, f"crypto {op.date}")
    check_operation(op, today)
    path = data / CRYPTO_SALES
    raw = _read(path, "crypto-sales")
    items = list(raw.get("operations") or [])
    op.id = _new_id(f"{op.kind.value} {op.date}", {str(it.get("id")) for it in items if isinstance(it, dict)})
    _write(path, "crypto-sales", raw, "operations", [*items, _plain(op)])
    return {"id": op.id, "count": len(items) + 1}


def set_goal(data: Path, body: dict) -> dict:
    """Add the goal to ``goals.yaml``, or replace the one of the same id."""
    goal = Goal.model_validate(body)
    if not goal.id.strip():
        raise ValueError("a goal has an id")
    if not math.isfinite(goal.target_net_worth_eur) or goal.target_net_worth_eur <= 0.0:
        raise ValueError(f"goal {goal.id}: the target is a positive amount in EUR")
    path = data / "goals.yaml"
    raw = _read(path, "goals")
    items, replaced = _upsert(list(raw.get("goals") or []), _plain(goal))
    _write(path, "goals", raw, "goals", items)
    return {"id": goal.id, "replaced": replaced, "count": len(items)}


def set_loan(data: Path, group: Group, body: dict) -> dict:
    """Add the loan to ``loans.yaml``, or replace the one of the same id: its entity known, its rate a fraction."""
    loan = Loan.model_validate(body)
    if not loan.id.strip():
        raise ValueError("a loan has an id")
    _entity(group, loan.entity_id, f"loan {loan.id}")
    path = data / "loans.yaml"
    raw = _read(path, "loans")
    items, replaced = _upsert(list(raw.get("loans") or []), _plain(loan))
    _write(path, "loans", raw, "loans", items)
    return {"id": loan.id, "replaced": replaced, "count": len(items), "payment": round(loan.payment(), 2)}


# --- removals --------------------------------------------------------------------------------------------------------

def _income_key(rec: IncomeRecord) -> tuple:
    return (rec.date, rec.entity_id, rec.kind, round(rec.amount, 6), rec.currency.upper(), rec.label)


def remove_income(data: Path, body: dict) -> dict:
    """Remove one income record from ``income.yaml``: the first whose date, entity, kind, amount, currency and label
    are the body's (a record has no id in format income v1, so it is named by what it says). None such: refused."""
    target = _income_key(IncomeRecord.model_validate(body))
    path = data / "income.yaml"
    raw = _read(path, "income")
    items = list(raw.get("income") or [])
    at = next((i for i, it in enumerate(items) if _income_key(IncomeRecord.model_validate(it)) == target), None)
    if at is None:
        raise ValueError(f"no income record {target[0]} {target[1]} {target[2]} {target[3]} {target[4]} to remove")
    removed = items.pop(at)
    _write(path, "income", raw, "income", items)
    return {"removed": IncomeRecord.model_validate(removed).model_dump(mode="json", exclude_none=True),
            "count": len(items)}


def _remove_by_id(path: Path, fmt: str, key: str, body: dict) -> dict:
    wanted = str(body.get("id") or "").strip()
    if not wanted:
        raise ValueError(f"a {fmt} removal names the id")
    raw = _read(path, fmt)
    items = list(raw.get(key) or [])
    kept = [it for it in items if not (isinstance(it, dict) and str(it.get("id")) == wanted)]
    if len(kept) == len(items):
        raise ValueError(f"no {fmt} entry of id {wanted!r} to remove")
    _write(path, fmt, raw, key, kept)
    return {"id": wanted, "removed": True, "count": len(kept)}


def remove_goal(data: Path, body: dict) -> dict:
    """Remove the goal of the body's ``id`` from ``goals.yaml``; none such: refused."""
    return _remove_by_id(data / "goals.yaml", "goals", "goals", body)


def remove_loan(data: Path, body: dict) -> dict:
    """Remove the loan of the body's ``id`` from ``loans.yaml``; none such: refused. The snapshots already taken keep
    what they froze; the loan's principal left is no longer added to any snapshot's liabilities."""
    return _remove_by_id(data / "loans.yaml", "loans", "loans", body)


def remove_crypto_operation(data: Path, body: dict) -> dict:
    """Remove the purchase or the sale of the body's ``id``; the sales after it are computed again at the next read."""
    return _remove_by_id(data / CRYPTO_SALES, "crypto-sales", "operations", body)


# --- an account's lines merged into a date's snapshot --------------------------------------------------------------

def base_snapshot(snaps: list[Snapshot], day: dt.date) -> Snapshot | None:
    """What a merge starts from: the snapshot of ``day`` itself, else the latest one before it, else none."""
    before = [s for s in snaps if s.date <= day]
    return max(before, key=lambda s: s.date) if before else None


def _with_cost(old: dict, new: dict) -> dict:
    """``new`` with what the line cost (``cost_basis``, the whole line's) when it does not say it: the same while the
    quantity is, its share when some was sold (the average cost), its share too for cash. More of it was bought at a
    price only the owner knows: refused rather than lost, or made up. A ``cost_basis`` given, null included, is taken."""
    cost, before, after = old.get("cost_basis"), float(old["quantity"]), float(new["quantity"])
    if "cost_basis" in new or cost is None:
        return dict(new)
    if after == before:
        return {**new, "cost_basis": cost}
    if before <= 0 or after < 0 or (after > before and new.get("asset_class") != "cash"):
        raise ValueError(f"line {new['instrument']}: the quantity went from {before} to {after}, "
                         f"give what the whole line cost (cost_basis; {cost:.2f} before)")
    return {**new, "cost_basis": round(cost * after / before, 6)}


def merge_lines(base: list[dict], given: list[dict]) -> list[dict]:
    """``base`` with each line of ``given`` in place of the line of the same account and instrument, a new one
    appended; a given line of quantity 0 removes its line. The other lines are kept as they were, prices included, and a replaced
    line keeps what it cost (``_with_cost``)."""
    out = [dict(ln) for ln in base]
    for ln in given:
        if not isinstance(ln, dict) or "account_id" not in ln or "instrument" not in ln:
            raise ValueError("a merged line names its account_id and its instrument")
        if ln.get("quantity") is None:
            raise ValueError(f"line {ln['instrument']}: a merged line gives its quantity (0 removes the line)")
        key = (str(ln["account_id"]), str(ln["instrument"]))
        at = next((i for i, b in enumerate(out) if (str(b["account_id"]), str(b["instrument"])) == key), None)
        if float(ln["quantity"]) == 0.0:
            if at is not None:
                del out[at]
        elif at is None:
            out.append(dict(ln))
        else:
            code = {"isin": out[at]["isin"]} if out[at].get("isin") else {}
            out[at] = {**code, **_with_cost(out[at], ln)}
    return out
