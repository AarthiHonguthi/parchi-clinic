"""In-process worker. Every minute it sends due course-end check-ins and closes unanswered
ones. Runs in a thread so SQLite work never blocks the event loop. A failed run is logged and
the next run tries again; nothing is lost because the rows stay pending.
"""

import asyncio
import logging

from app import db
from app.modules.followups import interfaces as followups

log = logging.getLogger(__name__)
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
