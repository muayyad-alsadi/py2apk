"""The mock mail. Nothing is downloaded."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Letter:
    title: str
    sender: str
    body: str
    image: str = "earth.jpg"

    def matches(self, query: str) -> bool:
        """Return whether any text of the letter contains ``query``."""
        text = f"{self.title} {self.sender} {self.body}".lower()
        return text.find(query.strip().lower()) >= 0


def inbox() -> list[Letter]:
    return [
        Letter(
            title="Featured picture",
            sender="Wikimedia Commons",
            body="A freely licensed photograph, ready to reuse.",
        ),
        Letter(
            title="Article of the day",
            sender="Wikipedia",
            body="A short encyclopedia page anyone can edit.",
            image="reading.jpg",
        ),
        Letter(
            title="Item of the day",
            sender="Wikidata",
            body="Structured facts other Wikimedia projects share.",
            image="shelf.jpg",
        ),
        Letter(
            title="Word of the day",
            sender="Wiktionary",
            body="A definition, a pronunciation, and the translations.",
            image="dictionary.jpg",
        ),
        Letter(
            title="Alhambra",
            sender="Wikipedia",
            body="It is one of the most famous monuments of Islamic architecture.",
            image="alhambra.jpg",
        ),
    ]


def sent_mail() -> list[Letter]:
    return [
        Letter("Note to Commons", "Me", "Thanks for keeping the files free to reuse.")
    ]


def search(letters: list[Letter], query: str) -> Iterator[Letter]:
    """Yield the letters that match ``query``. An empty query matches all."""
    for letter in letters:
        if letter.matches(query):
            yield letter
