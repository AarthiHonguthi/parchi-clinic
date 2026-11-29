from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.config import key_status
from app.modules.auth.router import router as auth
from app.modules.documents.router import router as documents
from app.modules.extraction.router import router as extraction
from app.modules.messaging.router import router as messaging
from app.modules.reminders.router import router as reminders
from app.modules.shelf.router import router as shelf
from app.modules.stock.router import router as stock
from app.modules.visits.router import router as visits

WEB = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.migrate()
    yield


app = FastAPI(title="Parchi Clinic", lifespan=lifespan)

for r in (auth, visits, extraction, shelf, stock, documents, messaging, reminders):
    app.include_router(r)

app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")


@app.get("/api/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False
    return {"db": db_ok, "keys": key_status()}


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")
