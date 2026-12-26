"""A CSV file, read by its column titles, French or English: the shares held (a quantity per title), or a bank account's
operations, of which the balance alone is kept. No title is guessed from its place, and no balance is added up from the
operations: a file that says none leaves it to the owner."""

from __future__ import annotations

import csv
import datetime as dt
import re
from itertools import pairwise

from .model import Row, Statement, Unreadable
from .values import DAY, currency_of, day_of, decimal_of, month_first, number, plain

TITLES = {
    "isin": ("isin", "code isin", "isin code", "symbole isin", "symbol isin", "ticker isin"),
    "ticker": ("ticker", "symbol", "symbole", "mnemo", "mnemonique", "code mnemo", "code mnemonique"),
    "name": ("name", "nom", "libelle", "valeur", "designation", "produit", "product", "instrument", "titre", "intitule",
             "libelle valeur", "nom de la valeur", "libelle de la valeur", "security", "support", "label", "description"),
    "quantity": ("quantite", "qte", "quantity", "qty", "nombre", "nombre de titres", "nb titres", "nb de titres", "units",
                 "shares", "parts", "nombre de parts", "nb parts", "quantite de titres"),
    "price": ("cours", "price", "last price", "lastprice", "dernier cours", "cours de cloture", "cloture", "prix",
              "valeur liquidative", "vl", "closing", "close", "closing price", "current price", "cours actuel", "market price"),
    "unit_cost": ("pru", "buying price", "buyingprice", "prix de revient unitaire", "prix de revient moyen", "pmp",
                  "average price", "average cost", "prix moyen", "prix d achat", "prix d achat moyen", "cours d achat",
                  "prix moyen d achat", "px de revient"),
    "cost": ("prix de revient total", "montant investi", "cost basis", "total cost", "cout total"),
    "amount": ("montant", "amount", "valorisation", "valeur", "value", "valeur totale", "market value", "evaluation",
               "valeur de marche", "montant de l operation", "montant operation", "valeur actuelle"),
    "currency": ("devise", "currency", "dev", "devise de cotation", "monnaie"),
    "date": ("date", "date operation", "date op", "dateop", "date d operation", "date de l operation", "date comptable",
             "date de comptabilisation", "completed date", "booking date", "date d execution", "trade date"),
    "balance": ("solde", "balance", "accountbalance", "account balance", "solde apres operation", "solde comptable",
                "running balance", "solde progressif"),
    "debit": ("debit", "money out", "paid out"),
    "credit": ("credit", "money in", "paid in"),
    "account": ("accountnum", "account num", "numero de compte", "numero compte", "account number", "iban", "compte", "account"),
    "side": ("sens", "operation", "type d operation", "type operation", "side", "action", "type", "nature", "buy sell",
             "transaction type"),
}
SIDES = re.compile(r"\b(achat|vente|buy|sell|souscription|rachat|bought|sold)\b")
CASH = re.compile(r"^(cash|especes|liquidites?|solde (especes|liquidites?)|compte especes|montant especes)\b")
TOTAL = re.compile(r"^(sous )?total\b")
OLD_BALANCE = re.compile(r"\b(initial|precedent|ancien|debut|ouverture|opening|previous|francs?|frf)\b")
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
CURRENCY = re.compile(r"^[A-Z]{3}$")
SEARCHED = 60   # how many rows are read for the titles: some banks write a page of details above them


def _title(cell: str) -> str:
    return re.sub(r"( en)? (eur|euros?)$", "", plain(cell.replace("€", " eur ")))


def _roles(row: list[str]) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for i, cell in enumerate(row):
        title = _title(cell)
        for role, titles in TITLES.items():
            if title in titles:
                found.setdefault(role, []).append(i)
    return found


class Table:
    """The rows under the titles, and each column's own way to write its numbers and its dates."""

    def __init__(self, rows: list[list[str]], head: int, delimiter: str):
        self.titles = [c.strip() for c in rows[head]]
        self.above = rows[:head]
        self.rows = [(head + n, r) for n, r in enumerate(rows[head + 1:], start=2) if any(c.strip() for c in r)]
        self.fallback = "," if delimiter == ";" else "."
        self.doubt = False
        self._decimal: dict[int, str] = {}
        self._american: dict[int, bool] = {}
        self.at = self._choose(_roles(rows[head]))

    def column(self, i: int) -> list[str]:
        return [r[i].strip() for _, r in self.rows if i < len(r) and r[i].strip()]

    def _numeric(self, i: int) -> bool:
        cells = self.column(i)
        return bool(cells) and sum(number(c, ",") is not None for c in cells) * 2 > len(cells)

    def _choose(self, found: dict[str, list[int]]) -> dict[str, int]:
        """One column per role. ``Valeur`` is a name or an amount by what it holds; an amount's title over currency
        codes gives the currency, its figures being in the untitled column after it."""
        out: dict[str, int] = {}
        for role in ("amount", "price"):
            for i in found.get(role, []):
                cells = self.column(i)
                if cells and all(CURRENCY.match(c) for c in cells):
                    out.setdefault("currency", i)
                    if i + 1 < len(self.titles) and not self.titles[i + 1] and self._numeric(i + 1):
                        out.setdefault(role, i + 1)
        for role, columns in found.items():
            if role in ("amount", "price", "quantity", "balance"):
                columns = [i for i in columns if self._numeric(i)] or ([] if role == "amount" else columns)
                columns = [i for i in columns if i != out.get("currency")]
            elif role == "name":
                columns = [i for i in columns if not self._numeric(i)]
            if columns:
                out.setdefault(role, columns[0])
        return out

    def cell(self, row: list[str], role: str) -> str:
        i = self.at.get(role)
        return row[i].strip() if i is not None and i < len(row) else ""

    def number(self, row: list[str], role: str) -> float | None:
        i = self.at.get(role)
        if i is None:
            return None
        if i not in self._decimal:
            cells = self.column(i)
            proved = decimal_of(cells)
            self._decimal[i] = proved or self.fallback
            self.doubt |= proved is None and any("," in c or "." in c for c in cells)
        return number(self.cell(row, role), self._decimal[i])

    def day(self, row: list[str], role: str = "date") -> dt.date | None:
        i = self.at.get(role)
        if i is None:
            return None
        if i not in self._american:
            self._american[i] = month_first(self.column(i))
        return day_of(self.cell(row, role), self._american[i])


def _parse(text: str) -> tuple[list[list[str]], Table | None]:
    """The rows by the separator whose titles say the most, and their table when some title is known."""
    best: tuple[int, int, list[list[str]], int, str] | None = None
    for delimiter in (";", "\t", ",", "|"):
        try:
            rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
        except csv.Error:   # a field without end: not a table by this separator
            continue
        for at, row in enumerate(rows[:SEARCHED]):
            roles = _roles(row)
            known = len({i for columns in roles.values() for i in columns})
            if best is None or known > best[0] or (known == best[0] == 0 and len(row) > best[1] and at == 0):
                best = (known, len(row), rows, at, delimiter)
    if best is None:
        return [], None
    known, _, rows, at, delimiter = best
    return rows, Table(rows, at, delimiter) if known >= 2 else None


# --- the shares held ---------------------------------------------------------------------------------------------------

def _is_movements(t: Table) -> bool:
    """Whether the titles' rows are orders, not what is held: a side (buy, sell), or a title twice on two days."""
    if "side" in t.at and any(SIDES.search(plain(c)) for c in t.column(t.at["side"])):
        return True
    days: dict[str, set] = {}
    for _, row in t.rows:
        key = t.cell(row, "isin") or t.cell(row, "ticker") or t.cell(row, "name")
        days.setdefault(key, set()).add(t.day(row))
    return any(len(d - {None}) > 1 for key, d in days.items() if key)


def _codes(t: Table, row: list[str]) -> tuple[str | None, str | None]:
    code, ticker = t.cell(row, "isin").upper(), t.cell(row, "ticker")
    if ISIN.match(code):
        return code, ticker or None
    if ISIN.match(ticker.upper()):
        return ticker.upper(), None
    return None, ticker or code or None


def _share(t: Table, row: list[str], day: dt.date | None) -> Row | None:
    name, (isin, ticker) = t.cell(row, "name"), _codes(t, row)
    quantity, amount, price = (t.number(row, k) for k in ("quantity", "amount", "price"))
    said = t.cell(row, "currency").upper()
    currency = said if CURRENCY.match(said) else currency_of(t.cell(row, "price")) or currency_of(t.cell(row, "amount"))
    if isin is None and CASH.match(plain(name)):
        held = amount if amount is not None else quantity
        return None if held is None else Row(held, price=1.0, currency=currency, price_date=day, cash=True)
    if quantity is None or not (name or isin or ticker):
        return None
    return Row(quantity, name=name, isin=isin, ticker=ticker, price=price, currency=currency, price_date=t.day(row) or day,
               unit_cost=t.number(row, "unit_cost"), cost=t.number(row, "cost"), amount=amount)


def _shares(t: Table) -> Statement:
    if _is_movements(t):
        raise Unreadable("movements")
    day = next((d for d in (day_of(c) for r in t.above for c in r) if d), None)
    out = Statement("CSV", "positions", day)
    for n, row in t.rows:
        first = next(c for c in row if c.strip())
        if TOTAL.match(plain(first)):
            continue
        held = _share(t, row, day)
        if held:
            out.rows.append(held)
        else:
            out.skipped.append(n)
    if not out.rows:
        raise Unreadable("no-line", t.titles)
    if day is None:
        days = [r.price_date for r in out.rows if r.price_date]
        out.date = max(days) if days else None
    if t.doubt:
        out.notes.append("decimal")
    return out


# --- a bank account's balance --------------------------------------------------------------------------------------------

def _written_balance(rows: list[list[str]]) -> tuple[float, dt.date | None, str | None] | None:
    """A balance written on a line of its own (``Solde au 31/12/2026 : 1 234,56 €``), above or under the operations: the
    latest one, never an opening one or one in francs."""
    found, dated = [], None
    for row in rows:
        cells = [c.strip() for c in row if c.strip()]
        if not cells:
            continue
        said = plain(cells[0])
        day = next((d for d in map(day_of, cells) if d), None)
        if said.startswith("date") and day:
            dated = dated or day
        if not said.startswith(("solde", "balance")) or OLD_BALANCE.search(said):
            continue
        inside = re.sub(r"^[^\d(+-]*", "", DAY.sub(" ", cells[0]))
        for cell in (inside, *cells[1:]):
            amount = None if day_of(cell) else number(cell, decimal_of([cell]) or ",")
            if amount is not None:
                found.append((amount, day, currency_of(cell) or ("EUR" if "eur" in said else None)))
                break
    if not found:
        return None
    amount, day, currency = max(found, key=lambda f: f[1] or dt.date.min)
    return amount, day or dated, currency


def _moved(t: Table, row: list[str]) -> float | None:
    """What an operation moved: its amount, else its credit less its debit, however the debit is signed."""
    amount = t.number(row, "amount")
    if amount is not None:
        return amount
    debit, credit = t.number(row, "debit"), t.number(row, "credit")
    return None if debit is None and credit is None else abs(credit or 0.0) - abs(debit or 0.0)


def _last_balance(t: Table, rows: list[list[str]]) -> float | None:
    """The balance after the latest operation. Files run either way: the dates say which, then the sums do; when neither
    does, there is no telling which of the day's balances is the last."""
    seen = [(t.day(r), t.number(r, "balance"), _moved(t, r)) for r in rows]
    seen = [s for s in seen if s[0] is not None and s[1] is not None]
    if not seen:
        return None
    if len({b for _, b, _ in seen}) == 1:
        return seen[0][1]
    last = max(d for d, _, _ in seen)
    if seen[0][0] != seen[-1][0]:
        end = seen[0] if seen[0][0] == last else seen[-1]
        return end[1] if end[0] == last else None

    def follows(run: list) -> bool:
        return all(b[2] is not None and abs(a[1] + b[2] - b[1]) < 0.005 for a, b in pairwise(run))

    down, up = follows(seen), follows(seen[::-1])
    return None if down == up else seen[-1][1] if down else seen[0][1]


def _bank(t: Table) -> list[Statement]:
    groups: dict[tuple[str, str], list[list[str]]] = {}
    for _, row in t.rows:
        if t.day(row) is None:
            continue
        said = t.cell(row, "currency").upper()
        groups.setdefault((t.cell(row, "account"), said if CURRENCY.match(said) else ""), []).append(row)
    if not groups:
        raise Unreadable("no-line", t.titles)
    written = _written_balance([*t.above, *(r for _, r in t.rows if t.day(r) is None or plain(r[0]).startswith("solde"))])
    out = []
    for (account, currency), rows in groups.items():
        day, amount, said = max(t.day(r) for r in rows), None, currency or None
        if "balance" in t.at:
            amount = _last_balance(t, rows)
        if amount is None and written and len(groups) == 1:
            amount, day, said = written[0], written[1] or day, said or written[2]
        digits = re.sub(r"\W", "", account)
        out.append(Statement(
            "CSV", "balance", day, said, digits[-4:], [Row(amount, price=1.0, currency=said, price_date=day, cash=True)],
            ([] if amount is not None else ["no-balance"]) + (["decimal"] if t.doubt else [])))
    return out


def _seen(rows: list[list[str]], t: Table | None) -> list[str]:
    """The titles of a file no reader knows, for the owner to say which bank's it is: never a cell with a figure."""
    first = t.titles if t else next((r for r in rows if len(r) > 1), [])
    return [c.strip() for c in first if c.strip() and not re.search(r"\d", c)]


def read_csv(text: str) -> list[Statement]:
    rows, t = _parse(text)
    if t is not None and "quantity" in t.at and {"isin", "ticker", "name"} & set(t.at):
        return [_shares(t)]
    if t is not None and "date" in t.at and {"amount", "debit", "credit", "balance"} & set(t.at):
        return _bank(t)
    written = _written_balance(rows)
    if written:
        amount, day, currency = written
        return [Statement("CSV", "balance", day, currency, "",
                          [Row(amount, price=1.0, currency=currency, price_date=day, cash=True)])]
    raise Unreadable("unknown-columns", _seen(rows, t))
