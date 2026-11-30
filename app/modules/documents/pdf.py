"""The parchi as a real PDF file, so WhatsApp can attach it. Free (fpdf2, pure Python).

Core PDF fonts are Latin-1 only, so text is folded to it; the parchi is written in English and
Roman Hinglish, which fits.
"""

from fpdf import FPDF

NAVY = (24, 56, 71)
BLUE = (33, 111, 179)
MUTED = (95, 115, 133)
LINE = (225, 233, 240)

_FOLD = {"·": "-", "½": "1/2", "–": "-", "—": "-", "“": '"', "”": '"', "’": "'", "₹": "Rs "}


def _t(value) -> str:
    text = "" if value is None else str(value)
    for a, b in _FOLD.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def _per_dose(i: dict) -> str:
    amount, unit = i.get("amount"), i.get("unit")
    if amount and unit == "ml":
        return f"{amount:g} ml"
    if amount and amount != 1:
        return f"{amount:g} tab"
    return "1 tab" if (i.get("form") or "tablet") != "syrup" else ""


def build(clinic: dict, v: dict) -> bytes:
    p = v["patient"]
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    pdf.set_margins(16, 16, 16)

    # Header band
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, 210, 30, "F")
    pdf.set_xy(16, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 17)
    pdf.cell(0, 8, _t(clinic.get("name")), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _t(f"{clinic.get('doctor_name') or ''}  -  {clinic.get('address') or ''}"))

    # Patient and date
    pdf.set_text_color(*NAVY)
    pdf.set_xy(16, 38)
    pdf.set_font("Helvetica", "B", 13)
    who = ", ".join(str(x) for x in (p.get("age"), p.get("sex")) if x)
    pdf.cell(120, 7, _t(f"{p.get('name') or 'Patient'}{'  (' + who + ')' if who else ''}"))
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*MUTED)
    when = (v.get("approved_at") or v.get("created_at") or "")[:10]
    pdf.cell(0, 7, _t(f"Date: {when}"), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _t(f"Phone: {p.get('phone') or ''}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    for label, val in (
        ("Complaints", v.get("complaints")),
        ("Findings", v.get("findings")),
        ("Diagnosis", v.get("diagnosis")),
    ):
        if val:
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(*BLUE)
            pdf.cell(28, 6, label)
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(*NAVY)
            pdf.multi_cell(0, 6, _t(val), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Medicines
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*NAVY)
    pdf.cell(0, 8, "Rx", new_x="LMARGIN", new_y="NEXT")
    cols = (
        ("#", 10),
        ("Medicine", 54),
        ("Each time", 24),
        ("When", 26),
        ("Food", 28),
        ("Days", 16),
        ("Qty", 20),
    )
    pdf.set_fill_color(231, 241, 250)
    pdf.set_font("Helvetica", "B", 9.5)
    for name, w in cols:
        pdf.cell(w, 8, name, border=0, fill=True)
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 10)
    items = [i for i in v["items"] if i.get("brand")]
    for n, i in enumerate(items, start=1):
        qty = i.get("qty_given") or i.get("qty") or ""
        if qty and i.get("form") == "syrup":
            qty = f"{qty} bottle"
        row = (
            str(i.get("packet_no") or n),
            i["brand"],
            _per_dose(i),
            i.get("dose") or "",
            i.get("timing") or "",
            str(i.get("days") or ""),
            str(qty),
        )
        pdf.set_draw_color(*LINE)
        for (_name, w), val in zip(cols, row, strict=True):
            pdf.cell(w, 8, _t(val), border="B")
        pdf.ln(8)
        line = i.get("voice_line") or ""
        if line and line.encode("latin-1", "ignore").decode("latin-1") == line:
            pdf.set_text_color(*MUTED)
            pdf.set_font("Helvetica", "I", 9)
            pdf.cell(10, 6, "")
            pdf.multi_cell(0, 6, _t(i["voice_line"]), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(*NAVY)

    if v.get("closing_note"):
        pdf.ln(6)
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(*BLUE)
        pdf.multi_cell(0, 6, _t(v["closing_note"]), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(10)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(
        0,
        5,
        _t(
            f"Approved by {clinic.get('doctor_name') or 'the doctor'}. Medicines are from this "
            "clinic's shelf. Keep this parchi for your next visit."
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    return bytes(pdf.output())
