"""The two readers: `parse_article` (plain text of an article) and `parse_doctrine` (HTML of a BOFiP document).

A version of a text is known by the day it takes effect, never by the day it was published: the readers take that day
from the caller, or from a document's own effective-date field, and never guess it from a publication date.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser

# An article's number as the codes write it: "158", "150-0 A", "150 VH bis", "244 quater B", "L. 136-6".
_LATIN = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies)"
_NUMBER = (rf"(?:[LRD]\.?\s?)?\d+(?:-\d+)*(?:\s+{_LATIN}\b)?"
           rf"(?:\s+[A-Z]{{1,2}}\b(?:\s+{_LATIN}\b)?)?")
_HEADER = re.compile(rf"\s*(?:(?i:article|art\.?)\s+)?({_NUMBER})(?!\w)")
_CITED = re.compile(rf"\b(?i:articles?|arts?\.?)\s+({_NUMBER})(?!\w)|\b([LRD]\.?\s?\d+(?:-\d+)+)\b")
# What follows a cited article in a list or a range: "articles 156 à 168", "articles 156, 168 et 170".
_NEXT = re.compile(rf"(?:\s*,\s*(?:et\s+|ou\s+)?|\s+(?:à|et|ou)\s+)(?:l'article\s+)?({_NUMBER})(?!\w|[.,]\d)(?!\s*(?:%|€|euros))")

_BOI = re.compile(r"\bBOI(?:-[A-Z]+)+(?:-\d{1,3})*(?!\d)")
_DAY = re.compile(r"\s*(?:(\d{4})-(\d{2})-(\d{2})|(\d{1,2})/(\d{1,2})/(\d{4}))\s*")
_ID_FIELDS = ("bofip_id", "identifiant", "identifier", "dc.identifier")
_EFFECT_FIELDS = ("date_vigueur", "dc.valid", "valid_from", "effective_date")


@dataclass(frozen=True)
class Article:
    number: str
    paragraphs: tuple[str, ...]
    cites: tuple[str, ...]
    in_force_since: date | None = None


@dataclass(frozen=True)
class Doctrine:
    id: str                       # "BOI-RPPM-PVBMC-30-30"
    category: str                 # "RPPM"
    title: str | None
    paragraphs: tuple[str, ...]
    cites: tuple[str, ...]
    in_force_since: date | None = None


def _canonical(number: str) -> str:
    """One spelling per article: "L. 136-6", "L 136-6" and "L136-6" are the same."""
    return re.sub(r"^([LRD])\.?\s?(?=\d)", r"\1. ", " ".join(number.split()))


def article_numbers(text: str) -> tuple[str, ...]:
    """The articles a text cites, once each, in order. It prefers one too many to one missed."""
    seen: dict[str, None] = {}
    for match in _CITED.finditer(text):
        seen.setdefault(_canonical(match.group(1) or match.group(2)), None)
        end = match.end()
        while follow := _NEXT.match(text, end):
            seen.setdefault(_canonical(follow.group(1)), None)
            end = follow.end()
    return tuple(seen)


def parse_article(text: str, *, number: str | None = None, in_force_since: date | None = None) -> Article:
    """Read one article. Its first line gives its number ("Article 150 VH bis"), unless `number` does."""
    lines = text.strip().splitlines()
    if not lines:
        raise ValueError("the article's text is empty")
    header = _HEADER.fullmatch(lines[0].rstrip(" .:"))
    if header:
        lines = lines[1:]
    if number is None:
        if header is None:
            raise ValueError("no article number on the first line: give it")
        number = header.group(1)
    body = "\n".join(lines)
    blocks = (" ".join(block.split()) for block in re.split(r"\n\s*\n", body))
    return Article(number=_canonical(number), paragraphs=tuple(b for b in blocks if b),
                   cites=article_numbers(body), in_force_since=in_force_since)


class _Page(HTMLParser):
    """A page's fields, title and blocks of text."""

    _HIDDEN = frozenset({"script", "style", "noscript"})
    _BLOCKS = frozenset({"p", "div", "section", "article", "li", "td", "th", "br", "title",
                         "h1", "h2", "h3", "h4", "h5", "h6"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.fields: dict[str, str] = {}
        self.titles: dict[str, str] = {}
        self.blocks: list[str] = []
        self._text: list[str] = []
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._HIDDEN:
            self._hidden += 1
        elif tag == "meta":
            given = {k: v or "" for k, v in attrs}
            name = given.get("name") or given.get("property")
            if name:
                self.fields[name.lower()] = given.get("content", "").strip()
        elif tag in self._BLOCKS:
            self.flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in self._HIDDEN:
            self._hidden = max(0, self._hidden - 1)
        elif tag in self._BLOCKS:
            self.flush(tag)

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self._text.append(data)

    def flush(self, tag: str = "") -> None:
        block = " ".join("".join(self._text).split())
        self._text = []
        if not block:
            return
        if tag in ("title", "h1"):
            self.titles.setdefault(tag, block)
        else:
            self.blocks.append(block)


def _day(text: str) -> date | None:
    match = _DAY.fullmatch(text)
    if match is None:
        return None
    y, m, d, fr_d, fr_m, fr_y = match.groups()
    try:
        return date(int(y), int(m), int(d)) if y else date(int(fr_y), int(fr_m), int(fr_d))
    except ValueError:
        return None


def parse_doctrine(html: str, *, id: str | None = None, in_force_since: date | None = None) -> Doctrine:
    """Read one BOFiP document. `in_force_since` stays None when neither the caller nor the document says it."""
    page = _Page()
    page.feed(html)
    page.close()
    page.flush()
    if not page.blocks:
        raise ValueError("the document holds no text")
    places = ([id] if id is not None
              else [*(page.fields.get(f, "") for f in _ID_FIELDS), *page.titles.values(), *page.blocks[:5]])
    found = next((m.group() for place in places if (m := _BOI.search(place))), None)
    if found is None:
        raise ValueError("no BOFiP identifier (BOI-…) in the document: give it")
    if in_force_since is None:
        in_force_since = next((d for f in _EFFECT_FIELDS if (d := _day(page.fields.get(f, "")))), None)
    return Doctrine(id=found, category=found.split("-")[1],
                    title=page.titles.get("h1") or page.titles.get("title"), paragraphs=tuple(page.blocks),
                    cites=article_numbers("\n".join(page.blocks)), in_force_since=in_force_since)
