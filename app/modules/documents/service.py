"""The printable parchi and its private, expiring link for the patient.

PDF = the browser's "Save as PDF" on a clean A4 page: free, no extra tools, Hindi-safe fonts.
"""

import html
import sqlite3
import time

from app.modules.auth import interfaces as auth
from app.tenant import cid

LINK_DAYS = 7


def link_token(visit_id: int, days: int = LINK_DAYS) -> str:
    exp = int(time.time()) + days * 86400
    return f"{visit_id}.{exp}.{auth.sign(f'parchi:{visit_id}:{exp}')}"


def check_token(token: str, kind: str = "parchi") -> int | None:
    """Visit id if the link is genuine and not expired, else None."""
    try:
        vid, exp, sig = token.split(".")
        visit_id, expires = int(vid), int(exp)
    except ValueError:
        return None
    if expires < time.time() or not auth.verify(f"{kind}:{visit_id}:{expires}", sig):
        return None
    return visit_id


def slip_token(visit_id: int, days: int = LINK_DAYS) -> str:
    """Signed link to a visit's appointment slip. Its own kind, so it never opens a parchi."""
    exp = int(time.time()) + days * 86400
    return f"{visit_id}.{exp}.{auth.sign(f'slip:{visit_id}:{exp}')}"


def summary_token(visit_id: int, days: int = LINK_DAYS) -> str:
    """Signed link to a visit's medicine summary. Its own kind, so it never opens a parchi."""
    exp = int(time.time()) + days * 86400
    return f"{visit_id}.{exp}.{auth.sign(f'summary:{visit_id}:{exp}')}"


def _clinic(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM clinic WHERE id = ?", (cid(),)).fetchone()
    return dict(row) if row else {"name": "Clinic", "doctor_name": "", "address": ""}


def render(conn: sqlite3.Connection, v: dict, for_patient: bool = False) -> str:
    e = html.escape
    c = _clinic(conn)
    p = v["patient"]
    when = (v.get("approved_at") or v.get("created_at") or "")[:10]
    rows = []
    for n, i in enumerate(v["items"], start=1):
        if not i.get("brand"):
            continue
        qty = i.get("qty_given") or i.get("qty") or ""
        if qty and i.get("form") == "syrup":
            qty = f"{qty} bottle"
        per = f"{i['amount']:g} {i['unit']} · " if i.get("amount") and i.get("unit") == "ml" else ""
        rows.append(
            f'<tr><td class="n">{i.get("packet_no") or n}</td><td><b>{e(i["brand"])}</b></td>'
            f"<td>{e(per + (i.get('dose') or ''))}</td><td>{e(i.get('timing') or '')}</td>"
            f'<td class="n">{i.get("days") or ""}</td><td class="n">{qty}</td></tr>'
            f'<tr class="say"><td></td><td colspan="5">{e(i.get("voice_line") or "")}</td></tr>'
        )
    facts = "".join(
        f"<p><span>{label}</span>{e(val)}</p>"
        for label, val in (
            ("Complaints", v.get("complaints")),
            ("Findings", v.get("findings")),
            ("Diagnosis", v.get("diagnosis")),
            ("Advice", v.get("advice")),
        )
        if val
    )
    approved = v["state"] in ("approved", "given")
    stamp = (
        '<span class="stamp ok">Approved by the doctor</span>'
        if approved
        else '<span class="stamp draft">DRAFT, not approved</span>'
    )
    who = " · ".join(str(x) for x in (p.get("age"), p.get("sex")) if x)
    note = " · link valid 7 days" if for_patient else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Parchi {e(p.get("name") or p["phone"])} {when}</title>
<link rel="stylesheet" href="/static/css/parchi.css"></head><body>
<div class="bar"><button onclick="print()">Print / Save as PDF</button></div>
<div class="sheet">
  <header>
    <div><h1>{e(c["name"])}</h1><div class="muted">{e(c.get("address") or "")}</div></div>
    <div style="text-align:right"><b>{e(c.get("doctor_name") or "")}</b>
      <div class="muted">Date: {when}</div></div>
  </header>
  <div class="pt">
    <div><b>{e(p.get("name") or "Patient")}</b> <span class="muted">{e(who)}</span></div>
    <div class="muted">Phone {e(p["phone"])} · Parchi #{v["id"]}</div>
  </div>
  <div class="facts">{facts}</div>
  <h2><span class="rx">&#8478;</span></h2>
  <table><tr><th>#</th><th>Medicine</th><th>Dose</th><th>When</th><th>Days</th><th>Qty</th></tr>
  {"".join(rows)}</table>
  <footer>
    <div class="muted">Prepared with Parchi Clinic from the doctor's spoken prescription.<br>
      {stamp}{note}</div>
    <div class="sign">{e(c.get("doctor_name") or "Doctor")}</div>
  </footer>
</div></body></html>"""


def clinic(conn: sqlite3.Connection) -> dict:
    return _clinic(conn)


def render_summary(conn: sqlite3.Connection, summary: dict) -> str:
    """A phone-friendly page: for each medicine, doses taken, said no, missed."""
    e = html.escape
    c = _clinic(conn)
    t = summary["total"]
    rows = "".join(
        f"<tr><td><b>{e(m['medicine'])}</b><div class=\"muted\">{e(m['dose'])}</div></td>"
        f'<td class="n">{m["taken"]}</td><td class="n">{m["not_taken"]}</td>'
        f'<td class="n">{m["missed"]}</td></tr>'
        for m in summary["medicines"]
    )
    feeling = {"ok": "Feeling better", "not_ok": "Not better yet, free revisit offered"}.get(
        summary.get("feeling") or "", "No answer yet"
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Medicine summary {e(summary["name"] or summary["phone"])}</title>
<link rel="stylesheet" href="/static/css/parchi.css"></head><body>
<div class="sheet">
  <header>
    <div><h1>{e(c["name"])}</h1>
      <div class="muted">Medicine summary, parchi #{summary["visit_id"]}</div></div>
    <div style="text-align:right"><b>{e(summary["name"] or "Patient")}</b>
      <div class="muted">{e(feeling)}</div></div>
  </header>
  <p><b>{t["taken"]}</b> taken · <b>{t["not_taken"]}</b> said no · <b>{t["missed"]}</b> missed
    or not answered, out of {t["asked"]} reminders.</p>
  <table><tr><th>Medicine</th><th>Taken</th><th>Said no</th><th>Missed</th></tr>{rows}</table>
  <footer><div class="muted">From the patient's own answers to the dose reminders.</div></footer>
</div></body></html>"""
