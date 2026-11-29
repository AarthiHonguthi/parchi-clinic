"""Public surface of the documents module. Other modules import only from here."""

from app.modules.documents import service

__all__ = ["prescription_link"]


def prescription_link(visit_id: int) -> str:
    """A private link to the printable parchi, valid for 7 days. Safe to send to the patient."""
    return f"/p/{service.link_token(visit_id)}"
