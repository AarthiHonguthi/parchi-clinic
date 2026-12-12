import asyncio
import contextlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import db, seed
from app.config import key_status
from app.modules.auth.interfaces import require, set_demo_passwords, signed_in
from app.modules.auth.router import router as auth
from app.modules.documents.router import router as documents
from app.modules.extraction.router import router as speech
from app.modules.followups.router import router as followups
from app.modules.inbox.router import router as inbox
from app.modules.messaging.router import router as messaging
from app.modules.referrals.router import router as referrals
from app.modules.reminders.router import router as reminders
from app.modules.schedule.router import router as schedule
from app.modules.shelf.router import router as shelf
from app.modules.stock.router import router as pharmacy
from app.modules.visits import interfaces as visits_api
from app.modules.visits.router import router as visits
from app.providers import speech as stt
from app.providers import voice
from app.tenant import cid
from app.worker import checkins, outbox
from app.worker import reminders as reminder_worker

WEB = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.migrate()
    voice.warm_up()
    with db.session() as conn:
        seed.seed_if_empty(conn)
        set_demo_passwords(conn)
    # Check-ins and dose reminders always run. The WhatsApp sender runs only with WA_TOKEN and
    # WA_PHONE_NUMBER_ID set.
    workers = [asyncio.create_task(checkins.loop()), asyncio.create_task(reminder_worker.loop())]
    if key_status()["whatsapp"]:
        workers.append(asyncio.create_task(outbox.loop()))
    yield
    for w in workers:
        w.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await w


app = FastAPI(title="Parchi Clinic", lifespan=lifespan)

for r in (
    auth,
    visits,
    speech,
    shelf,
    pharmacy,
    messaging,
    documents,
    schedule,
    followups,
    referrals,
    reminders,
    inbox,
):
    app.include_router(r)

app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")


@app.middleware("http")
async def always_fresh(request, call_next):
    """Pages and scripts are tiny; always revalidate so a rebuild is seen without a hard refresh."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/api/health")
def health():
    try:
        with db.session() as conn:
            clinic = conn.execute("SELECT name, doctor_name FROM clinic LIMIT 1").fetchone()
            staff = [dict(r) for r in conn.execute("SELECT name, role FROM staff")]
        db_ok = True
    except Exception:
        clinic, staff, db_ok = None, [], False
    return {
        "db": db_ok,
        "keys": key_status(),
        "speech_provider": stt.first_choice(),
        "clinic": dict(clinic) if clinic else None,
        "staff": staff,
        "voice_speakers": {"installed": voice.installed(), "ready": voice.ready()},
    }


@app.get("/api/demo-script", dependencies=[Depends(require("doctor"))])
def demo_script():
    return seed.demo_script()


# Real recordings shared for the demo, with the consent of the people on them. A sample is listed
# only when its file is present.
SAMPLES = [
    {
        "file": "real-visit-telugu.mp3",
        "patient": "Trishna",
        "doctor": "Dr. Aruna",
        "lang": "te",
        "title": "Real visit, Telugu + English, about 2 minutes",
    }
]


def _available_samples() -> list[dict]:
    folder = WEB / "static" / "samples"
    return [
        s | {"url": f"/static/samples/{s['file']}"}
        for s in SAMPLES
        if (folder / s["file"]).is_file()
    ]


@app.get("/api/samples", dependencies=[Depends(require("doctor"))])
def samples():
    return _available_samples()


@app.post("/api/samples/{patient}/visit", dependencies=[Depends(require("doctor"))])
def sample_visit(patient: str):
    """Open the sample patient's visit: their open one, or a new one if the last was approved.
    Only for a patient who has a shared recording; everyone else is queued by the front desk."""
    if not any(x["patient"].lower() == patient.lower() for x in _available_samples()):
        raise HTTPException(404, "No shared recording for this patient")
    with db.session() as conn:
        row = conn.execute(
            "SELECT id FROM patient WHERE lower(name) = lower(?) AND clinic_id = ?",
            (patient, cid()),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Patient not found")
        try:
            return visits_api.enqueue(conn, row["id"])
        except visits_api.VisitError as exc:
            raise HTTPException(exc.status, str(exc)) from exc


@app.get("/")
def landing():
    return FileResponse(WEB / "index.html")


@app.get("/login")
def login_page():
    return FileResponse(WEB / "login.html")


@app.get("/signup")
def signup_page():
    return FileResponse(WEB / "signup.html")


@app.get("/clinic", response_model=None)
def clinic(request: Request) -> FileResponse | RedirectResponse:
    """The clinic's own dashboard: compounder, doctor, pharmacist. Signed-in staff only."""
    if not signed_in(request):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(WEB / "clinic.html")


@app.get("/phone")
def phone():
    """Demo of the patient's WhatsApp. Not part of the clinic dashboard."""
    return FileResponse(WEB / "phone.html")
