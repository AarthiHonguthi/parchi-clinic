"""In-process worker for course-end check-ins (plan 0008). Every minute it sends due check-ins
and closes unanswered ones. Always runs, with or without WhatsApp: without it the patient phone
(/phone) shows the message. A failed run is logged and retried; the rows stay pending.
"""

import asyncio
import logging

from app import db, tenant
from app.modules.followups import interfaces as followups

log = logging.getLogger("parchi.checkins")
INTERVAL_S = 60


def run_once() -> dict:
    """Sweep every hospital's check-ins, each as its own hospital."""
    total = {"sent": 0, "closed": 0}
    with db.session() as conn:
        for row in conn.execute("SELECT id FROM clinic").fetchall():
            with tenant.use(row["id"]):
                done = followups.sweep(conn)
            for k in total:
                total[k] += done.get(k, 0)
    return total


async def loop() -> None:
    while True:
        await asyncio.sleep(INTERVAL_S)
        try:
            done = await asyncio.to_thread(run_once)
            if done["sent"] or done["closed"]:
                log.info("worker sent=%d closed=%d", done["sent"], done["closed"])
        except Exception:
            log.exception("worker run failed")
