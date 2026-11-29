"""Public surface of the inbox module. Other modules import only from here."""

import sqlite3

from app.modules.inbox import service

__all__ = ["handle"]


def handle(conn: sqlite3.Connection, data: dict) -> dict:
    """Process one verified webhook payload. Returns counts by outcome."""
    return service.handle(conn, data)
