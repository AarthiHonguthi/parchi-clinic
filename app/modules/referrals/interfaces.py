"""Public surface of the referrals module. Other modules import only from here."""

import sqlite3

from app.modules.referrals import service

__all__ = ["for_visit", "parse"]


def parse(text: str) -> tuple[str, str] | None:
    """(place, reason) from a spoken referral line, or None."""
    return service.parse(text)


def for_visit(conn: sqlite3.Connection, visit_id: int) -> list[dict]:
    return service.for_visit(conn, visit_id)
