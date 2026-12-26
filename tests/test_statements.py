"""The files a bank or a broker gives, read (patrimoine.statements). Every file here is invented: titles, numbers, amounts."""

from __future__ import annotations

import datetime as dt

import pytest

from patrimoine.statements import Unreadable, read
from patrimoine.statements.values import day_of, decimal_of, number

SGML = """OFXHEADER:100
DATA:OFXSGML
ENCODING:USASCII
CHARSET:1252

<OFX>
<SIGNONMSGSRSV1><SONRS><STATUS><CODE>0<SEVERITY>INFO</STATUS><DTSERVER>20260115<LANGUAGE>FRA</SONRS></SIGNONMSGSRSV1>
<BANKMSGSRSV1>
<STMTTRNRS><TRNUID>1<STMTRS><CURDEF>EUR
<BANKACCTFROM><BANKID>99999<ACCTID>00000001234<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20260101<DTEND>20260114
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260110<TRNAMT>-12,50<FITID>A1<NAME>MARCHE &amp; FILS<MEMO></STMTTRN>
</BANKTRANLIST>
<LEDGERBAL><BALAMT>1512,34<DTASOF>20260114120000</LEDGERBAL>
</STMTRS></STMTTRNRS>
<STMTTRNRS><STMTRS><CURDEF>EUR<BANKACCTFROM><ACCTID>00000005678</BANKACCTFROM>
<LEDGERBAL><BALAMT>-20.00<DTASOF>20260113</LEDGERBAL></STMTRS></STMTTRNRS>
</BANKMSGSRSV1>
</OFX>"""

XML = """<?xml version="1.0"?><?OFX OFXHEADER="200" VERSION="211"?>
<OFX><INVSTMTMSGSRSV1><INVSTMTTRNRS><INVSTMTRS><DTASOF>20260115</DTASOF><CURDEF>EUR</CURDEF>
<INVACCTFROM><BROKERID>example</BROKERID><ACCTID>PEA-0042</ACCTID></INVACCTFROM>
<INVPOSLIST>
<POSSTOCK><INVPOS><SECID><UNIQUEID>FR0000000001</UNIQUEID><UNIQUEIDTYPE>ISIN</UNIQUEIDTYPE></SECID>
<HELDINACCT>CASH</HELDINACCT><POSTYPE>LONG</POSTYPE><UNITS>12</UNITS><UNITPRICE>50.5</UNITPRICE><MKTVAL>606</MKTVAL>
<DTPRICEASOF>20260114</DTPRICEASOF></INVPOS></POSSTOCK>
<POSSTOCK><INVPOS><SECID><UNIQUEID>999999999</UNIQUEID><UNIQUEIDTYPE>CUSIP</UNIQUEIDTYPE></SECID>
<POSTYPE>LONG</POSTYPE><UNITS>3</UNITS><UNITPRICE>200</UNITPRICE><MKTVAL>600</MKTVAL><DTPRICEASOF>20260114</DTPRICEASOF>
<CURRENCY><CURRATE>0.9</CURRATE><CURSYM>USD</CURSYM></CURRENCY></INVPOS></POSSTOCK>
</INVPOSLIST><INVBAL><AVAILCASH>75.25</AVAILCASH></INVBAL></INVSTMTRS></INVSTMTTRNRS></INVSTMTMSGSRSV1>
<SECLISTMSGSRSV1><SECLIST><STOCKINFO><SECINFO><SECID><UNIQUEID>FR0000000001</UNIQUEID><UNIQUEIDTYPE>ISIN</UNIQUEIDTYPE></SECID>
<SECNAME>Exemple SA</SECNAME><TICKER>EXA</TICKER></SECINFO></STOCKINFO></SECLIST></SECLISTMSGSRSV1></OFX>"""


def one(text: str, encoding: str = "utf-8"):
    found = read(text.encode(encoding))
    assert len(found) == 1
    return found[0]


def test_an_sgml_file_gives_the_balance_of_each_account():
    first, second = read(SGML.encode("cp1252"))
    assert (first.kind, first.date, first.currency, first.hint) == ("balance", dt.date(2026, 1, 14), "EUR", "1234")
    assert (first.rows[0].quantity, first.rows[0].cash) == (1512.34, True)
    assert (second.rows[0].quantity, second.hint) == (-20.0, "5678")


def test_an_xml_file_gives_the_positions_and_the_cash():
    s = one(XML)
    share, foreign, cash = s.rows
    assert (s.kind, s.hint) == ("positions", "0042")
    assert (share.quantity, share.price, share.isin, share.name, share.ticker) == (12, 50.5, "FR0000000001", "Exemple SA", "EXA")
    assert share.price_date == dt.date(2026, 1, 14)
    assert (foreign.isin, foreign.currency) == (None, "USD")
    assert (cash.quantity, cash.cash) == (75.25, True)


def test_an_ofx_file_without_a_balance_says_so():
    s = one("<OFX><STMTRS><CURDEF>EUR<BANKTRANLIST><DTEND>20260114</BANKTRANLIST></STMTRS></OFX>")
    assert (s.rows[0].quantity, s.notes, s.date) == (None, ["no-balance"], dt.date(2026, 1, 14))


def test_shares_from_a_french_csv():
    s = one("name;isin;quantity;buyingPrice;lastPrice;amount;lastMovementDate\n"
            '"EXEMPLE SA";FR0000000001;1 200;"10,50";"12,3456";"14 814,72";03/02/2025\n'
            '"FONDS TEST";FR0000000002;3,5;"100,00";"110,00";"385,00";04/02/2025\n')
    a, b = s.rows
    assert (a.quantity, a.unit_cost, a.price, a.amount) == (1200, 10.5, 12.3456, 14814.72)
    assert (b.quantity, b.name, b.isin) == (3.5, "FONDS TEST", "FR0000000002")
    assert s.date is None and not s.skipped


def test_shares_whose_currency_is_a_column_without_a_figure():
    s = one("Produit,Symbole/ISIN,Quantité,Clôture,Montant,,Montant en EUR\n"
            'CASH & CASH FUND (EUR),,,,EUR,"42,10","42,10"\n'
            'EXEMPLE CORP,US0000000002,4,"20,50",USD,"82,00","75,10"\n')
    cash, share = s.rows
    assert (cash.cash, cash.quantity, cash.currency) == (True, 42.1, "EUR")
    assert (share.quantity, share.price, share.currency, share.amount) == (4, 20.5, "USD", 82.0)


def test_a_title_named_valeur_is_a_name_or_an_amount_by_what_it_holds():
    a = one("Valeur;Code ISIN;Quantité;Cours;Valorisation\nEXEMPLE SA;FR0000000001;2;10,00 €;20,00 €\nTotal;;;;20,00 €\n")
    assert (a.rows[0].name, a.rows[0].amount, a.rows[0].currency, a.skipped) == ("EXEMPLE SA", 20.0, "EUR", [])
    b = one("Libellé;ISIN;Qté;Cours;Valeur\nEXEMPLE SA;FR0000000001;2;10,00;20,00\n")
    assert (b.rows[0].name, b.rows[0].amount) == ("EXEMPLE SA", 20.0)


def test_a_row_not_read_is_named_by_its_number():
    s = one("Nom;ISIN;Quantité;Cours\nEXEMPLE SA;FR0000000001;2;10,00\nAUTRE;FR0000000002;n.c.;5,00\n")
    assert (len(s.rows), s.skipped) == (1, [3])


@pytest.mark.parametrize("text", [
    "Date;Libellé;ISIN;Sens;Quantité;Cours\n02/01/2026;EXEMPLE SA;FR0000000001;Achat;2;10,00\n",
    "Date,Product,ISIN,Quantity,Price\n02/01/2026,EXAMPLE,FR0000000001,2,10.0\n05/01/2026,EXAMPLE,FR0000000001,3,11.0\n"])
def test_a_list_of_orders_is_not_what_is_held(text):
    with pytest.raises(Unreadable) as e:
        read(text.encode())
    assert e.value.code == "movements"


def test_the_balance_is_after_the_latest_operation_whichever_way_the_file_runs():
    head = "Date;Libellé;Montant;Solde\n"
    old, mid, new = "02/01/2026;A;10,00;110,00\n", "03/01/2026;B;-5,00;105,00\n", "03/01/2026;C;1,00;106,00\n"
    assert one(head + old + mid + new).rows[0].quantity == 106.0
    assert one(head + new + mid + old).rows[0].quantity == 106.0
    assert one(head + mid + new).rows[0].quantity == 106.0   # one day: the sums tell
    assert one(head + new + mid).rows[0].quantity == 106.0
    unsure = one(head + "03/01/2026;B;-5,00;105,00\n03/01/2026;C;1,00;300,00\n")
    assert (unsure.rows[0].quantity, unsure.notes) == (None, ["no-balance"])


def test_debits_and_credits_tell_the_order_too():
    s = one("Date;Libellé;Débit;Crédit;Solde\n03/01/2026;A;;1,00;106,00\n03/01/2026;B;-5,00;;105,00\n", "cp1252")
    assert s.rows[0].quantity == 106.0


def test_a_balance_written_above_the_operations():
    s = one("Numéro Compte ;0001234\nType ;CCP\nCompte tenu en ;euros\nDate ;14/01/2026\nSolde (EUROS) ;1512,34\n"
            "Solde (FRANCS) ;9920,30\n\nDate;Libellé;Montant(EUROS);Montant(FRANCS)\n10/01/2026;MARCHE;-12,50;-81,99\n", "cp1252")
    assert (s.rows[0].quantity, s.date, s.currency) == (1512.34, dt.date(2026, 1, 14), "EUR")
    t = one("Solde au 31/12/2025 : 1 000,00 €\nSolde au 14/01/2026 : 1 512,34 €\n\nDate;Libellé;Débit euros;Crédit euros\n"
            "10/01/2026;MARCHE;12,50;\n")
    assert (t.rows[0].quantity, t.date, t.currency) == (1512.34, dt.date(2026, 1, 14), "EUR")
    assert one("Solde initial;5,00\nDate;Libellé;Montant\n10/01/2026;A;1,00\n").rows[0].quantity is None


def test_a_file_without_a_balance_leaves_it_to_the_owner():
    s = one("Date;Libellé;Montant\n10/01/2026;MARCHE;-12,50\n12/01/2026;SALAIRE;100,00\n")
    assert (s.rows[0].quantity, s.notes, s.date) == (None, ["no-balance"], dt.date(2026, 1, 12))


def test_one_file_of_two_accounts_or_two_currencies():
    found = read(b"dateOp;label;amount;accountNum;accountbalance\n2026-01-10;A;-1,00;00001111;100.50\n"
                 b"2026-01-11;B;-2,00;00002222;200.25\n")
    assert [(s.hint, s.rows[0].quantity) for s in found] == [("1111", 100.5), ("2222", 200.25)]
    found = read(b"Type,Completed Date,Description,Amount,Currency,Balance\nX,2026-01-10 10:00:00,A,-1.00,EUR,10.00\n"
                 b"X,2026-01-11 10:00:00,B,5.00,USD,25.00\n")
    assert [(s.currency, s.rows[0].quantity) for s in found] == [("EUR", 10.0), ("USD", 25.0)]


@pytest.mark.parametrize(("content", "code"), [
    (b"  \n", "empty"), (b"%PDF-1.7 x", "pdf"), (b"PK\x03\x04rest", "spreadsheet"), (b"<OFX></OFX>", "no-statement"),
    (b'"' + b"x" * 200_000, "unknown-columns"), (b"foo;bar\n1;2\n", "unknown-columns"), (b"Nom;ISIN;Quantite;Cours\nEXEMPLE;;;\n", "no-line")])
def test_a_file_that_is_refused_says_why(content, code):
    with pytest.raises(Unreadable) as e:
        read(content)
    assert e.value.code == code


def test_a_file_not_known_shows_its_titles_and_no_figure():
    with pytest.raises(Unreadable) as e:
        read(b"Alpha,Beta,12.50\n1,2,3\n")
    assert e.value.columns == ["Alpha", "Beta"]


def test_a_file_in_utf_16_is_read():
    assert one("Nom\tISIN\tQuantité\tCours\nEXEMPLE SA\tFR0000000001\t2\t10,00\n", "utf-16").rows[0].price == 10.0


@pytest.mark.parametrize(("cell", "decimal", "value"), [
    ("1 234,56 €", ",", 1234.56), ("1.234,56", ",", 1234.56), ("1,234.56", ".", 1234.56), ("(12,50)", ",", -12.5),
    ("12,50-", ",", -12.5), ("−3", ",", -3.0), ("USD 7.5", ".", 7.5), (",5", ",", 0.5), ("n.c.", ",", None), ("", ",", None)])
def test_numbers(cell, decimal, value):
    assert number(cell, decimal) == value


def test_a_column_proves_its_own_decimal_separator():
    assert decimal_of(["1,234", "12,5"]) == ","
    assert decimal_of(["1,234.00"]) == "."
    assert decimal_of(["1.234.567"]) == ","
    assert decimal_of(["0,125"]) == ","
    assert decimal_of(["1,234", "7"]) is None
    assert one("Nom;ISIN;Quantité;Cours\nEXEMPLE;FR0000000001;1.234;10,00\n").notes == ["decimal"]


def test_dates():
    assert day_of("2026-01-31 10:00") == day_of("31/01/2026") == day_of("31.01.26") == dt.date(2026, 1, 31)
    assert day_of("01/31/2026", american=True) == dt.date(2026, 1, 31)
    assert day_of("31/02/2026") is None and day_of("x") is None
