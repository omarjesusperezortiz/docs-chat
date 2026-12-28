import sqlite3
from contextlib import closing

from docs_chat.log import QuestionLog

# The table as it was before answers and sources were saved.
OLD_SCHEMA = """
CREATE TABLE questions (
    id INTEGER PRIMARY KEY,
    asked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    first_token_ms INTEGER,
    vote INTEGER
)
"""


def make(tmp_path):
    return QuestionLog(tmp_path / "data" / "log.db")


def test_unanswered_questions_are_grouped_and_sorted(tmp_path):
    log = make(tmp_path)
    log.add("Does it do HTTP/3?", "refused", 10)
    log.add("How do I X?", "refused", 10)
    log.add("how do i  x", "refused", 10)
    log.add("Works?", "answered", 10)
    unanswered = log.summary()["unanswered"]
    assert [(g["question"], g["times"]) for g in unanswered] == [
        ("how do i  x", 2),
        ("Does it do HTTP/3?", 1),
    ]


def test_votes_can_be_changed_and_removed(tmp_path):
    log = make(tmp_path)
    id = log.add("Q", "answered", 10)
    assert log.vote(id, 1)
    assert log.summary()["votes"] == {"up": 1, "down": 0}
    log.vote(id, -1)
    assert log.summary()["votes"] == {"up": 0, "down": 1}
    assert log.summary()["disliked"][0]["question"] == "Q"
    log.vote(id, None)
    assert log.summary()["votes"] == {"up": 0, "down": 0}


def test_vote_for_an_unknown_question(tmp_path):
    assert make(tmp_path).vote(99, 1) is False


def test_median_time_ignores_questions_without_text(tmp_path):
    log = make(tmp_path)
    assert log.summary()["median_first_token_ms"] is None
    for ms in (100, 300, 9000, None):
        log.add("Q", "answered", ms)
    assert log.summary()["median_first_token_ms"] == 300


def test_questions_survive_a_restart(tmp_path):
    make(tmp_path).add("Q", "answered", 10)
    assert make(tmp_path).summary()["total"] == 1


def test_a_database_from_an_older_version_keeps_working(tmp_path):
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(OLD_SCHEMA)
        db.execute("INSERT INTO questions (question, status, vote) VALUES ('Old', 'refused', -1)")
    QuestionLog(path).add("New", "answered", 10, "Yes [1].", [{"file": "a.md", "text": "A"}])
    new, old = QuestionLog(path).rows()  # opening it a second time must work too
    assert (old["question"], old["vote"], old["answer"], old["sources"]) == ("Old", -1, None, None)
    assert (new["answer"], new["sources"]) == ("Yes [1].", '[{"file": "a.md", "text": "A"}]')
