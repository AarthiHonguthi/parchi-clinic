"""In-process worker for dose reminders (plan 0015). Every few seconds it starts due reminders,
times out unanswered calls, rings the second call and closes old WhatsApp reminders. Always
runs: without WhatsApp keys the patient phone page (/phone) is where the call rings. A failed
run is logged and retried; nothing is lost because the state lives in SQLite.
"""

import asyncio
import logging

from app import db
from app.modules.reminders import interfaces as reminders

log = logging.getLogger("parchi.reminders")
INTERVAL_S = 5


def run_once() -> dict:
    with db.session() as conn:
        return reminders.sweep(conn)


async def loop() -> None:
    while True:
        await asyncio.sleep(INTERVAL_S)
        try:
            done = await asyncio.to_thread(run_once)
            if any(done.values()):
                log.info("reminders %s", done)
        except Exception:
            log.exception("reminder worker run failed")
