"""Public surface of the documents module. Other modules import only from here."""

from app.modules.documents import service

__all__ = ["appointment_slip", "prescription_link", "prescription_pdf_link", "slip_pdf_link"]


def prescription_link(visit_id: int) -> str:
    """A private link to the printable parchi, valid for 7 days. Safe to send to the patient."""
    return f"/p/{service.link_token(visit_id)}"


def prescription_pdf_link(visit_id: int) -> str:
    """The same private parchi as a real PDF file (for a WhatsApp attachment). 7 days."""
    return f"/p/{service.link_token(visit_id)}/parchi.pdf"


def slip_pdf_link(visit_id: int) -> str:
    """Private link to the visit's appointment slip PDF (WhatsApp attachment). 7 days."""
    return f"/a/{service.slip_token(visit_id)}/slip.pdf"


def appointment_slip(fields: dict) -> bytes:
    """The appointment slip PDF from its fields (see documents.pdf.slip)."""
    from app.modules.documents import pdf

    return pdf.slip(fields)
