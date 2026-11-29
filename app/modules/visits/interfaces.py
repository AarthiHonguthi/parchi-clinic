"""Public surface of the visits module. Other modules import only from here."""

import sqlite3

from app.modules.visits import service

__all__ = ["VisitError", "approved_waiting", "audit", "mark_given", "visit"]

VisitError = service.VisitError


def visit(conn: sqlite3.Connection, visit_id: int) -> dict:
    return service.visit(conn, visit_id)


def approved_waiting(conn: sqlite3.Connection) -> list[dict]:
    """Approved prescriptions the pharmacist has not given yet."""
    return service.approved_waiting(conn)


def mark_given(conn: sqlite3.Connection, visit_id: int, given: dict[int, int]) -> None:
    service.mark_given(conn, visit_id, given)


def audit(
    conn: sqlite3.Connection, actor: str, action: str, entity: str, before=None, after=None
) -> None:
    service.audit(conn, actor, action, entity, before, after)
