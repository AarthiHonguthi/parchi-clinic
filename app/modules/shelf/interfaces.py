"""Public surface of the shelf module. Other modules import only from here."""

import sqlite3
from collections.abc import Callable

from app.modules.shelf import matcher, service
from app.modules.shelf.matcher import Match, normalise
from app.modules.shelf.translit import to_latin

__all__ = [
    "Match",
    "batches",
    "match_name",
    "medicine",
    "medicines",
    "name_matcher",
    "names_for_hint",
    "normalise",
    "stock_by_medicine",
    "to_latin",
]


def medicines(conn: sqlite3.Connection) -> list[dict]:
    return service.medicines(conn)


def medicine(conn: sqlite3.Connection, medicine_id: int) -> dict | None:
    return next((m for m in service.medicines(conn) if m["id"] == medicine_id), None)


def stock_by_medicine(conn: sqlite3.Connection) -> dict[int, dict]:
    return service.stock_by_medicine(conn)


def batches(conn: sqlite3.Connection, medicine_id: int) -> list[dict]:
    """Oldest expiry first, each with qty and an expired flag."""
    return service.batches(conn, medicine_id)


def match_name(conn: sqlite3.Connection, heard: str) -> Match:
    return matcher.match(heard, service.candidates(conn))


def name_matcher(conn: sqlite3.Connection) -> Callable[[str], Match]:
    """Loads the shelf once, for matching many spans of a transcript."""
    shelf = service.candidates(conn)
    return lambda heard: matcher.match(heard, shelf)


def names_for_hint(conn: sqlite3.Connection) -> list[str]:
    """Brand names, used as a spelling hint for speech-to-text."""
    return [m["brand"] for m in service.medicines(conn)]
