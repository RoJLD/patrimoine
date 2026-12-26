"""Reading French tax texts: an article of a code, a document of the administration's doctrine (BOFiP).

Information only: what a text says and which articles it cites, never what someone should do. The texts are files the
user gives; nothing here reads the network, and no text is shipped with the app.

Moved from Vision's `fiscal_fr` package (same author, MIT there).
"""

from .texts import Article, Doctrine, article_numbers, parse_article, parse_doctrine

__all__ = ["Article", "Doctrine", "article_numbers", "parse_article", "parse_doctrine"]
