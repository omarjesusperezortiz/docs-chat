"""Remember every question, so the docs team can see what their docs do not answer."""

import sqlite3
import statistics
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    asked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    question TEXT NOT NULL,
    status TEXT NOT NULL,       -- answered, uncited, refused, error or stopped
    first_token_ms INTEGER,     -- NULL when nothing was written
    vote INTEGER                -- 1, -1 or NULL
)
"""


class QuestionLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        # One connection per call: requests run in different threads.
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def add(self, question: str, status: str, first_token_ms: int | None) -> int:
        with closing(self._connect()) as db, db:
            row = db.execute(
                "INSERT INTO questions (question, status, first_token_ms) VALUES (?, ?, ?)",
                (question, status, first_token_ms),
            )
            return row.lastrowid

    def vote(self, id: int, value: int | None) -> bool:
        """Save a vote, or remove it with None. False if the question does not exist."""
        with closing(self._connect()) as db, db:
            return (
                db.execute("UPDATE questions SET vote = ? WHERE id = ?", (value, id)).rowcount > 0
            )

    def summary(self) -> dict:
        with closing(self._connect()) as db:
            rows = [dict(row) for row in db.execute("SELECT * FROM questions ORDER BY id DESC")]
        times = [r["first_token_ms"] for r in rows if r["first_token_ms"] is not None]
        return {
            "total": len(rows),
            "by_status": count(r["status"] for r in rows),
            "votes": {
                "up": sum(r["vote"] == 1 for r in rows),
                "down": sum(r["vote"] == -1 for r in rows),
            },
            "median_first_token_ms": round(statistics.median(times)) if times else None,
            "unanswered": group_questions(r for r in rows if r["status"] == "refused"),
            "disliked": group_questions(r for r in rows if r["vote"] == -1),
            "recent": rows[:20],
        }


def count(values) -> dict[str, int]:
    totals: dict[str, int] = {}
    for value in values:
        totals[value] = totals.get(value, 0) + 1
    return totals


def group_questions(rows) -> list[dict]:
    """Most asked first. "How do I X?" and "how do i x" count as the same question."""
    groups: dict[str, dict] = {}
    for row in rows:
        key = " ".join(row["question"].lower().split()).rstrip("?!. ")
        group = groups.setdefault(key, {"question": row["question"], "times": 0})
        group["times"] += 1
    return sorted(groups.values(), key=lambda g: g["times"], reverse=True)[:20]
