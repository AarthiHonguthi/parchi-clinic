"""The read-only referral page. One A4 page when printed; "Download PDF" uses the browser's
print-to-PDF, so Hindi text in complaints and replies prints correctly with no extra fonts.
Every value is HTML-escaped.
"""

from html import escape

_CSS = "".join(
    (
        "*{box-sizing:border-box}",
        "body{margin:0;background:#f4f6f8;color:#14202b;",
        "font:14px/1.45 Inter,system-ui,sans-serif}",
        ".sheet{max-width:820px;margin:24px auto;background:#fff;",
        "border:1px solid #dde3e9;border-radius:14px;padding:28px 32px}",
        "h1{font-size:20px;margin:0}",
        "h2{font-size:14px;margin:20px 0 8px;text-transform:uppercase;",
        "letter-spacing:.04em;color:#4b6075}",
        ".top{display:flex;justify-content:space-between;gap:16px;",
        "border-bottom:2px solid #14202b;padding-bottom:12px}",
        ".right{text-align:right}",
        ".muted{color:#5b6b7a;font-size:12.5px}",
        ".box{background:#fff7e6;border:1px solid #f3d9a4;border-radius:10px;",
        "padding:10px 14px;margin-top:14px}",
        "table{width:100%;border-collapse:collapse;font-size:13px}",
        "th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #e6ebf0;",
        "vertical-align:top}",
        "th{font-size:12px;color:#5b6b7a;font-weight:600}",
        ".visit{margin-bottom:12px}",
        ".chip{display:inline-block;background:#eef2f6;border-radius:99px;",
        "padding:2px 10px;margin:2px 4px 2px 0;font-size:12.5px}",
        "button{font:inherit;font-weight:600;background:#0f766e;color:#fff;",
        "border:0;border-radius:10px;padding:9px 16px;cursor:pointer}",
        ".bar{text-align:right;margin-bottom:12px}",
        ".foot{margin-top:18px;font-size:12px;color:#5b6b7a}",
        "@media print{body{background:#fff}",
        ".sheet{margin:0;border:0;padding:0;max-width:none}",
        ".noprint{display:none}@page{size:A4;margin:12mm}}",
    )
)


def _e(v) -> str:
    return escape("" if v is None else str(v))


def _dose(m: dict) -> str:
    parts = [m["dose"], m["timing"], f"{m['days']} days" if m["days"] else None]
    return " · ".join(_e(p) for p in parts if p)


def _given(m: dict) -> str:
    if m["qty_given"] is None:
        return "Not dispensed yet"
    pend = (m["qty"] or 0) - m["qty_given"]
    out = f"{m['qty_given']} on {_e(m['given_on'])}"
    return out + (f" ({pend} pending)" if pend > 0 else "")


def _med_rows(meds: list[dict]) -> str:
    rows = "".join(
        f"<tr><td>{_e(m['brand'])}</td><td>{_dose(m)}</td><td>{_given(m)}</td></tr>" for m in meds
    )
    return rows or "<tr><td colspan=3>No medicines</td></tr>"


def _visit(v: dict) -> str:
    diagnosis = f"<div>Diagnosis: {_e(v['diagnosis'])}</div>" if v["diagnosis"] else ""
    return (
        f'<div class="visit"><b>{_e(v["date"])}</b>'
        f"<div>Complaints: {_e(v['complaints'] or '–')}</div>"
        f"<div>Findings: {_e(v['findings'] or '–')}</div>{diagnosis}"
        "<table><tr><th>Medicine</th><th>Dose</th><th>Given</th></tr>"
        f"{_med_rows(v['medicines'])}</table></div>"
    )


def _replies(replies: list[dict]) -> str:
    if not replies:
        return "<p class='muted'>None.</p>"
    rows = "".join(f"<tr><td>{_e(m['date'])}</td><td>{_e(m['text'])}</td></tr>" for m in replies)
    return f"<table>{rows}</table>"


def _mentioned(names: list[str]) -> str:
    if not names:
        return "<p class='muted'>None.</p>"
    chips = "".join(f"<span class='chip'>{_e(x)}</span>" for x in names)
    return f"{chips}<div class='muted'>Said by the patient, not prescribed by this clinic.</div>"


def _head(title: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{_e(title)}</title><style>{_CSS}</style></head><body>"
    )


def render(r: dict) -> str:
    s = r["summary"]
    p, c = s["patient"], s["clinic"]
    who = " · ".join(_e(x) for x in (p["age"] and f"{p['age']} y", p["sex"]) if x)
    clinic = " · ".join(_e(x) for x in (c["name"], c["doctor_name"], c.get("address")) if x)
    visits = "".join(_visit(v) for v in s["visits"]) or "<p>No approved visits on record.</p>"
    return (
        _head(f"Referral · {p['name'] or 'Patient'}")
        + '<div class="sheet">'
        + '<div class="noprint bar"><button onclick="window.print()">Download PDF</button></div>'
        + '<div class="top"><div><h1>Referral summary</h1>'
        + f'<div class="muted">From {clinic}</div></div>'
        + f'<div class="muted right">To: <b>{_e(s["to_place"])}</b><br>'
        + f"Prepared {_e(s['generated_at'])} UTC</div></div>"
        + f"<h2>Patient</h2><div><b>{_e(p['name'] or 'Unnamed')}</b>"
        + (f" · {who}" if who else "")
        + f" · {_e(p['phone'])}</div>"
        + f'<div class="box"><b>Reason for referral:</b> {_e(s["reason"])}</div>'
        + f"<h2>Visits and medicines (approved records)</h2>{visits}"
        + f"<h2>Patient's own replies</h2>{_replies(s['replies'])}"
        + f"<h2>Patient mentioned</h2>{_mentioned(s['patient_mentioned'])}"
        + '<div class="foot">Shared with the patient\'s consent. Read-only. '
        + f"This link expires on {_e(r['expires_at'][:10])}. "
        + "Text is kept as spoken in the clinic and is not translated.</div>"
        + "</div></body></html>"
    )


def gone(message: str) -> str:
    return (
        _head("Referral")
        + f'<div class="sheet"><h1>{_e(message)}</h1>'
        + '<p class="muted">Ask the clinic to share the referral again.</p></div></body></html>'
    )
