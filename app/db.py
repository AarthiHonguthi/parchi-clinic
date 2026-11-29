import sqlite3
from pathlib import Path

from app.config import DATA_DIR, DB_PATH

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def migrate() -> None:
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (name TEXT PRIMARY KEY)")
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_version")}
        for sql in sorted(MIGRATIONS.glob("*.sql")):
            if sql.name not in done:
                conn.executescript(sql.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_version (name) VALUES (?)", (sql.name,))
