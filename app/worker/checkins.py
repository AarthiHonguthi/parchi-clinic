"""In-process worker for course-end check-ins (plan 0008). Every minute it sends due check-ins
and closes unanswered ones. Always runs, with or without WhatsApp: without it the patient phone
(/phone) shows the message. A failed run is logged and retried; the rows stay pending.
"""

import asyncio
import logging

from app import db
from app.modules.followups import interfaces as followups

log = logging.getLogger("parchi.checkins")
INTERVAL_S = 60


def run_once() -> dict:
    with db.session() as conn:
        return followups.sweep(conn)


async def loop() -> None:
    while True:
        await asyncio.sleep(INTERVAL_S)
        try:
            done = await asyncio.to_thread(run_once)
            if done["sent"] or done["closed"]:
                log.info("worker sent=%d closed=%d", done["sent"], done["closed"])
        except Exception:
            log.exception("worker run failed")
