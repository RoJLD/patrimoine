from datetime import date

import pytest

from patrimoine.legal import article_numbers, parse_article, parse_doctrine

# Short extracts of official texts (not protected by copyright), cut for the tests.
ART_158 = """Article 158

1. Les bénéfices ou revenus mentionnés aux articles 156 à 168 sont totalisés
par le contribuable.

2. Le revenu net imposable est calculé sous déduction des charges énumérées
à l'article 156.
"""

BOI = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="identifiant" content="BOI-RPPM-PVBMC-30-30-20240423"><meta name="date_vigueur" content="2024-04-23">
<title>BOFiP</title><script>article 999</script></head><body>
<h1>Actifs numériques</h1>
<p>Les plus-values de l'<a>article 150 VH bis</a> du CGI sont imposées au taux de l'article 200 C du CGI.</p>
<p>Elles supportent les prélèvements de l'article L. 136-6 du code de la sécurité sociale.</p>
</body></html>"""


def test_article_number_paragraphs_and_citations():
    a = parse_article(ART_158, in_force_since=date(2026, 1, 1))
    assert a.number == "158"
    assert len(a.paragraphs) == 2
    assert a.paragraphs[0].startswith("1. Les bénéfices")
    assert a.cites == ("156", "168")
    assert a.in_force_since == date(2026, 1, 1)


@pytest.mark.parametrize("written, number", [
    ("Article 158", "158"), ("Art. 244 quater B", "244 quater B"), ("Article 150 VH bis", "150 VH bis"),
    ("Article 150-0 A", "150-0 A"), ("Article 200 A", "200 A"), ("Article L136-6", "L. 136-6"),
    ("Article L. 136-6", "L. 136-6"), ("Article 1649 AC", "1649 AC"),
])
def test_article_numbers_as_the_codes_write_them(written, number):
    assert parse_article(f"{written}\n\nTexte.").number == number
    assert article_numbers(f"Selon l'{written[0].lower()}{written[1:]} du CGI, …") == (number,)


def test_lists_and_ranges_are_followed_but_plain_numbers_are_not():
    assert article_numbers("aux articles 156, 168 et 170") == ("156", "168", "170")
    assert article_numbers("article 200 A, 12,8 % en 2026, et 30 autres") == ("200 A",)
    assert article_numbers("entre 20 et 30 ans") == ()


def test_a_first_line_of_text_is_not_a_number():
    with pytest.raises(ValueError, match="no article number"):
        parse_article("158 personnes ont répondu.\n\nSuite.")
    a = parse_article("Texte sans en-tête.", number="158 bis")
    assert (a.number, a.paragraphs) == ("158 bis", ("Texte sans en-tête.",))


def test_empty_texts_are_refused():
    with pytest.raises(ValueError, match="empty"):
        parse_article(" \n ")
    with pytest.raises(ValueError, match="no text"):
        parse_doctrine("<html></html>")


def test_doctrine_identity_text_and_citations():
    d = parse_doctrine(BOI)
    assert (d.id, d.category, d.title) == ("BOI-RPPM-PVBMC-30-30", "RPPM", "Actifs numériques")
    assert d.in_force_since == date(2024, 4, 23)
    assert len(d.paragraphs) == 2
    assert d.cites == ("150 VH bis", "200 C", "L. 136-6")


def test_a_publication_date_is_never_the_effective_date():
    page = BOI.replace("date_vigueur", "date_publication")
    assert parse_doctrine(page).in_force_since is None
    assert parse_doctrine(page, in_force_since=date(2025, 1, 1)).in_force_since == date(2025, 1, 1)


def test_doctrine_identifier_from_the_title_or_refused():
    page = "<title>BOI-IR-BASE-10-10-20 - Assiette</title><p>Texte.</p>"
    assert parse_doctrine(page).id == "BOI-IR-BASE-10-10-20"
    with pytest.raises(ValueError, match="BOFiP identifier"):
        parse_doctrine("<title>Assiette</title><p>Texte.</p>")
