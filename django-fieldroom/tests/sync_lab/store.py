"""Research SQLite schema only. Reopen at every boundary."""

import sqlite3
from contextlib import closing
from pathlib import Path


def migrate(path: Path, envelope: bytes) -> tuple[bytes, str]:
    with closing(sqlite3.connect(path)) as old, old:
        old.execute("CREATE TABLE queue(body BLOB NOT NULL)")
        old.execute("INSERT INTO queue VALUES (?)", (envelope,))
    with closing(sqlite3.connect(path)) as upgrade, upgrade:
        upgrade.execute("BEGIN")
        upgrade.execute("ALTER TABLE queue ADD COLUMN outcome TEXT NOT NULL DEFAULT 'queued'")
    with closing(sqlite3.connect(path)) as restored:
        body, outcome = restored.execute("SELECT body, outcome FROM queue").fetchone()
        return body, outcome


def transition(path: Path, expected: str, outcome: str) -> tuple[bytes, str]:
    """Record a local outcome only for the expected queue state, then reopen."""
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE queue SET outcome=? WHERE outcome=?", (outcome, expected))
    with closing(sqlite3.connect(path)) as db:
        body, state = db.execute("SELECT body, outcome FROM queue").fetchone()
        return body, state
