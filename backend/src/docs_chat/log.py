"""Remember every question, so the docs team can see what their docs do not answer."""

import json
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
    vote INTEGER,               -- 1, -1 or NULL
    answer TEXT,                -- NULL in rows from before this column existed
    sources TEXT,               -- JSON list of {file, text}, also for refusals
    cached_from TEXT            -- the question that got this answer first, NULL if it is new
)
"""

# What the insights page gets. The answer and the sources stay on the server.
PUBLIC_COLUMNS = "id, asked_at, question, status, first_token_ms, vote"


class QuestionLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)
            # A database from an older version has the table, but not the new columns.
            existing = {column["name"] for column in db.execute("PRAGMA table_info(questions)")}
            for name in ("answer", "sources", "cached_from"):
                if name not in existing:
                    db.execute(f"ALTER TABLE questions ADD COLUMN {name} TEXT")

    def _connect(self) -> sqlite3.Connection:
        # One connection per call: requests run in different threads.
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def add(
        self,
        question: str,
        status: str,
        first_token_ms: int | None,
        answer: str | None = None,
        sources: list[dict] | None = None,
        cached_from: str | None = None,
    ) -> int:
        with closing(self._connect()) as db, db:
            row = db.execute(
                "INSERT INTO questions"
                " (question, status, first_token_ms, answer, sources, cached_from)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (question, status, first_token_ms, answer, json.dumps(sources or []), cached_from),
            )
            return row.lastrowid

    def vote(self, id: int, value: int | None) -> bool:
        """Save a vote, or remove it with None. False if the question does not exist."""
        with closing(self._connect()) as db, db:
            return (
                db.execute("UPDATE questions SET vote = ? WHERE id = ?", (value, id)).rowcount > 0
            )

    def answer(self, id: int) -> str | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT answer FROM questions WHERE id = ?", (id,)).fetchone()
            return row["answer"] if row else None

    def rows(self, columns: str = "*") -> list[dict]:
        """Newest first."""
        with closing(self._connect()) as db:
            query = f"SELECT {columns} FROM questions ORDER BY id DESC"
            return [dict(row) for row in db.execute(query)]

    def summary(self) -> dict:
        rows = self.rows(PUBLIC_COLUMNS)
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


def group_rows(rows) -> list[list[dict]]:
    """Most asked first. "How do I X?" and "how do i x" count as the same question."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(question_key(row["question"]), []).append(row)
    return sorted(groups.values(), key=len, reverse=True)


def question_key(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?!. ")


def group_questions(rows) -> list[dict]:
    groups = group_rows(rows)[:20]
    return [{"question": group[0]["question"], "times": len(group)} for group in groups]
