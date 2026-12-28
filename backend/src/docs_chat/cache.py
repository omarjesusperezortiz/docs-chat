"""Give a saved answer when a question comes back, so the slow model does not run again.

The danger is a wrong hit. "How do I turn redirects on?" and "How do I turn redirects off?" are
almost the same text for the embedding model, but the answers are opposite. So there are two modes:

- exact:    only the same question, ignoring case, spaces and the final "?"
- semantic: also a similar question, if no important word is different
"""

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import numpy as np

from docs_chat.chat import CHECK, PROMPT, DocsChat
from docs_chat.log import question_key

# Chosen on the `dev` pairs by eval/cache_pairs.py.
MIN_SIMILARITY = 0.78

SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL,  -- which docs, model and prompt wrote the answer
    key TEXT NOT NULL,          -- the question in its simplest form, for exact matches
    question TEXT NOT NULL,
    vector BLOB,                -- NULL when it was saved in exact mode
    answer TEXT NOT NULL,       -- the text alone, to find it again after a bad vote
    events TEXT NOT NULL,       -- JSON list of what the chat service sent
    UNIQUE (fingerprint, key)
)
"""

NEGATIONS = set("no not never without off disable skip ignore stop don't".split())
# Words that choose one of several options in these docs. The list comes from the `dev` pairs,
# and it can only catch the options that somebody thought of.
CHOICES = set(
    "one all connect read write pool request response upload download text bytes basic digest "
    "alive".split()
)
SAME_WORD = {"every": "all", "requests": "request", "responses": "response"}


def details(question: str) -> set[str]:
    """The words that change the answer: negations, options, names and numbers."""
    found = set()
    for word in re.findall(r"[\w/']+", question.replace("\u2019", "'")):
        small = SAME_WORD.get(word.lower(), word.lower())
        if small in NEGATIONS:
            found.add("not")  # "disable" and "turn off" mean the same here
        # A digit, "_" or a capital inside the word: HTTP/2, NO_PROXY, AsyncClient, GET.
        elif small in CHOICES or (re.search(r"\d|_|.[A-Z]", word) and small != "httpx"):
            found.add(small)
    return found


def same_details(a: str, b: str) -> bool:
    return details(a) == details(b)


def fingerprint(chat: DocsChat, model_name: str) -> str:
    """Changes when the docs, the model or a prompt change, so old answers stop matching."""
    parts = [
        model_name,
        PROMPT.pretty_repr(),
        CHECK.pretty_repr(),
        chat.min_score,
        chat.top_k,
        [[d.page_content, d.metadata] for d in chat.retriever.documents],
    ]
    # sort_keys: Chroma returns the metadata keys in another order after every restart.
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


class AnswerCache:
    """The saved answers, in SQLite like the question log, so they survive a restart."""

    def __init__(self, path: str | Path, max_entries: int = 500):
        self.path = Path(path)
        self.max_entries = max_entries
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        # One connection per call: requests run in different threads.
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def find(self, fingerprint: str, question: str, vector=None) -> sqlite3.Row | None:
        """The same question, or else the most similar one that is safe. None if there is none."""
        with closing(self._connect()) as db:
            query = "SELECT * FROM answers WHERE fingerprint = ?"
            rows = db.execute(query, (fingerprint,)).fetchall()
        for row in rows:
            if row["key"] == question_key(question):
                return row
        if vector is None:
            return None
        best, best_similarity = None, MIN_SIMILARITY
        for row in rows:
            if row["vector"] is None:
                continue
            # The vectors have length 1, so the dot product is the cosine similarity.
            similarity = np.dot(np.frombuffer(row["vector"], np.float32), vector)
            if similarity >= best_similarity and same_details(question, row["question"]):
                best, best_similarity = row, similarity
        return best

    def add(self, fingerprint: str, question: str, vector, events: list[dict]) -> None:
        answer = "".join(event["text"] for event in events if event["type"] == "token")
        blob = None if vector is None else np.asarray(vector, np.float32).tobytes()
        row = (fingerprint, question_key(question), question, blob, answer, json.dumps(events))
        with closing(self._connect()) as db, db:
            # REPLACE: two readers can ask the same new question at the same time.
            db.execute(
                "INSERT OR REPLACE INTO answers"
                " (fingerprint, key, question, vector, answer, events) VALUES (?, ?, ?, ?, ?, ?)",
                row,
            )
            # Keep the newest ones, so the file cannot grow for ever.
            db.execute(
                "DELETE FROM answers WHERE id NOT IN"
                " (SELECT id FROM answers ORDER BY id DESC LIMIT ?)",
                (self.max_entries,),
            )

    def forget(self, answer: str) -> None:
        """Remove an answer that a reader voted down."""
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM answers WHERE answer = ?", (answer,))


class CachedChat:
    """Looks like DocsChat from outside, so the API does not know which one it has."""

    def __init__(
        self,
        chat: DocsChat,
        cache: AnswerCache,
        fingerprint: str,
        embed: Callable[[str], list[float]] | None = None,  # None means exact mode
    ):
        self.chat = chat
        self.cache = cache
        self.fingerprint = fingerprint
        self.embed = embed

    def stream(self, question: str) -> Iterator[dict]:
        vector = self.embed(question) if self.embed else None
        saved = self.cache.find(self.fingerprint, question, vector)
        if saved:
            for event in json.loads(saved["events"]):
                if event["type"] == "retrieved":  # goes to the log, never to the browser
                    event["cached_from"] = saved["question"]
                yield event
            return

        events = []
        for event in self.chat.stream(question):
            events.append(event)
            yield event
        # Only a finished answer with a source. If the reader leaves or the model fails, the
        # loop above stops with an exception, so half an answer cannot get here.
        if events[-1].get("status") == "answered":
            self.cache.add(self.fingerprint, question, vector, events)
