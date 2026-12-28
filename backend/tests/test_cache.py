import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from docs_chat import cache as cache_module
from docs_chat import setup
from docs_chat.api import create_app
from docs_chat.cache import AnswerCache, CachedChat, fingerprint, same_details
from docs_chat.cases import is_usable
from docs_chat.log import QuestionLog

ON, OFF = "How do I turn redirects on?", "How do I turn redirects off?"
OTHER_WORDS = "How can I make HTTPX follow redirects?"

# Small made-up vectors of length 1. As with the real model, the opposite question is closer
# to ON than the same question in other words.
VECTORS = {
    ON: [1.0, 0.0],
    OFF: [0.96, 0.28],
    OTHER_WORDS: [0.8, 0.6],
    "Is it free?": [0.0, 1.0],
}


class FakeChat:
    """Counts its calls. Every answer is different, so a test can see where one came from."""

    def __init__(self, status="answered"):
        self.status = status
        self.calls = 0

    def stream(self, question):
        self.calls += 1
        yield {"type": "sources", "sources": [{"id": 1, "file": "a.md"}]}
        yield {"type": "retrieved", "sources": [{"file": "a.md", "text": "A"}]}
        yield {"type": "token", "text": f"Answer {self.calls} "}
        if self.status == "error":
            raise ConnectionError("ollama is not running")
        yield {"type": "token", "text": "[1]."}
        yield {"type": "done", "status": self.status, "cited": [1]}


@pytest.fixture
def answers(tmp_path):
    return AnswerCache(tmp_path / "answers.db")


def exact(chat, answers, version="v1"):
    return CachedChat(chat, answers, version)


def semantic(chat, answers):
    return CachedChat(chat, answers, "v1", embed=VECTORS.get)


def ask(service, question):
    return list(service.stream(question))


def test_a_repeated_question_gets_the_same_events_without_the_model(answers):
    chat = FakeChat()
    first = ask(exact(chat, answers), "How do I X?")
    second = ask(exact(chat, answers), "  how do i  x ")
    assert chat.calls == 1
    # Only the event for the log is different: it says where the answer came from.
    assert second[1].pop("cached_from") == "How do I X?"
    assert second == first


def test_exact_mode_does_not_match_other_words(answers):
    chat = FakeChat()
    ask(exact(chat, answers), ON)
    ask(exact(chat, answers), OTHER_WORDS)
    assert chat.calls == 2


@pytest.mark.parametrize("status", ["refused", "uncited"])
def test_only_answers_with_a_source_are_saved(answers, status):
    chat = FakeChat(status)
    ask(exact(chat, answers), ON)
    ask(exact(chat, answers), ON)
    assert chat.calls == 2


def test_a_failed_answer_is_not_saved(answers):
    with pytest.raises(ConnectionError):
        ask(exact(FakeChat("error"), answers), ON)
    chat = FakeChat()
    ask(exact(chat, answers), ON)
    assert chat.calls == 1


def test_an_answer_the_reader_stopped_is_not_saved(answers):
    chat = FakeChat()
    stream = exact(chat, answers).stream(ON)
    for _ in range(3):
        next(stream)
    stream.close()  # what the server does when the browser goes away
    ask(exact(chat, answers), ON)
    assert chat.calls == 2


def test_a_new_fingerprint_ignores_old_answers(answers):
    chat = FakeChat()
    ask(exact(chat, answers, "v1"), ON)
    ask(exact(chat, answers, "v2"), ON)
    assert chat.calls == 2


def test_the_fingerprint_changes_with_the_docs_the_model_and_the_prompt(monkeypatch):
    def chat(text="A", min_score=0.5, metadata=None):
        metadata = metadata or {"file": "a.md", "section": "A"}
        documents = [Document(page_content=text, metadata=metadata)]
        retriever = SimpleNamespace(documents=documents)
        return SimpleNamespace(retriever=retriever, min_score=min_score, top_k=4)

    before = fingerprint(chat(), "llama")
    assert fingerprint(chat(), "llama") == before
    # Chroma changes the order of the keys after a restart. That is not a change in the docs.
    assert fingerprint(chat(metadata={"section": "A", "file": "a.md"}), "llama") == before
    assert fingerprint(chat(text="B"), "llama") != before
    assert fingerprint(chat(min_score=0.6), "llama") != before
    assert fingerprint(chat(), "qwen") != before
    monkeypatch.setattr(cache_module, "PROMPT", cache_module.CHECK)
    assert fingerprint(chat(), "llama") != before


def test_semantic_mode_matches_other_words(answers):
    chat = FakeChat()
    ask(semantic(chat, answers), ON)
    events = ask(semantic(chat, answers), OTHER_WORDS)
    assert chat.calls == 1
    assert events[1]["cached_from"] == ON


def test_semantic_mode_does_not_match_the_opposite_question(answers):
    chat = FakeChat()
    ask(semantic(chat, answers), ON)
    ask(semantic(chat, answers), OFF)  # similarity 0.96, higher than the good match above
    assert chat.calls == 2


def test_semantic_mode_does_not_match_a_distant_question(answers):
    chat = FakeChat()
    ask(semantic(chat, answers), OTHER_WORDS)
    ask(semantic(chat, answers), "Is it free?")  # similarity 0.6
    assert chat.calls == 2


def test_semantic_mode_takes_the_closest_question(answers):
    vectors = {"a": [0.8, 0.6], "b": [0.96, 0.28], "c": [0.9, 0.435], "new": [1.0, 0.0]}
    service = CachedChat(FakeChat(), answers, "v1", embed=vectors.get)
    answers.add("v1", "saved in exact mode", None, [])  # has no vector: must be skipped
    for question in ("a", "b", "c"):
        answers.add("v1", question, vectors[question], ask(FakeChat(), question))
    assert ask(service, "new")[1]["cached_from"] == "b"


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (ON, OFF, False),
        ("How do I disable it?", "How do I turn it off?", True),
        ("Why don\u2019t I see it?", "Why do I see it?", False),
        ("What does NO_PROXY do?", "What does ALL_PROXY do?", False),
        ("How do I use HTTP/2?", "How do I use HTTP/1.1?", False),
        ("How do I close Client?", "How do I close AsyncClient?", False),
        ("Set the connect timeout", "Set the read timeout", False),
        ("Can HTTPX retry?", "Can it retry?", True),
        ("Set it for every request", "Set it for all requests", True),
        # A known hole: nobody put these two words in the list.
        ("Which package adds caching?", "Which package adds retries?", True),
    ],
)
def test_same_details(a, b, same):
    assert same_details(a, b) is same


def test_the_oldest_answers_are_dropped(tmp_path):
    small = AnswerCache(tmp_path / "answers.db", max_entries=2)
    for question in ("one", "two", "three"):
        ask(exact(FakeChat(), small), question)
    assert small.find("v1", "one") is None
    assert small.find("v1", "two") and small.find("v1", "three")


def test_answers_survive_a_restart(tmp_path):
    ask(exact(FakeChat(), AnswerCache(tmp_path / "a.db")), ON)
    assert AnswerCache(tmp_path / "a.db").find("v1", ON)


def test_many_threads_can_use_the_cache(answers):
    service = exact(FakeChat(), answers)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda i: ask(service, f"Question {i % 5}"), range(40)))
    assert all(events[-1]["status"] == "answered" for events in results)
    assert all(answers.find("v1", f"Question {i}") for i in range(5))


# With the API and the log


def post(api, question):
    response = api.post("/api/chat", json={"question": question})
    return [json.loads(line) for line in response.text.splitlines()]


@pytest.fixture
def log(tmp_path):
    return QuestionLog(tmp_path / "log.db")


def test_a_hit_is_marked_in_the_log_but_not_in_the_browser(answers, log):
    service = semantic(FakeChat(), answers)
    api = TestClient(create_app(lambda: service, log, answers=answers))
    first, second = post(api, ON), post(api, OTHER_WORDS)
    assert first[-1].pop("id") != second[-1].pop("id")
    assert first == second
    hit, new = log.rows()
    assert (new["cached_from"], hit["cached_from"]) == (None, ON)
    assert (hit["status"], hit["answer"], hit["sources"]) == (
        "answered",
        new["answer"],
        new["sources"],
    )
    # The sources were found for the other question, so this row is no good as a test case.
    assert is_usable(new) and not is_usable(hit)


def test_a_vote_down_removes_the_answer_and_a_vote_up_does_not(answers, log):
    chat = FakeChat()
    api = TestClient(create_app(lambda: exact(chat, answers), log, answers=answers))
    post(api, ON)
    hit = post(api, ON)[-1]
    api.post("/api/vote", json={"id": hit["id"], "vote": 1})
    post(api, ON)
    assert chat.calls == 1
    api.post("/api/vote", json={"id": hit["id"], "vote": -1})
    post(api, ON)
    assert chat.calls == 2


def test_the_mode_decides_what_the_api_uses(monkeypatch, tmp_path):
    embeddings = SimpleNamespace(embed_query=VECTORS.get)
    store = SimpleNamespace(embeddings=embeddings)
    retriever = SimpleNamespace(documents=[], vector_store=store)
    plain = SimpleNamespace(retriever=retriever, min_score=0.5, top_k=4)
    monkeypatch.setattr(setup, "build_chat", lambda: plain)

    assert setup.CACHE_MODE == "exact"
    assert setup.open_answers("off", tmp_path / "a.db") is None
    assert setup.build_app_chat(None, "off") is plain
    answers = setup.open_answers("exact", tmp_path / "a.db")
    assert setup.build_app_chat(answers, "exact").embed is None
    assert setup.build_app_chat(answers, "semantic").embed is embeddings.embed_query
    with pytest.raises(ValueError, match="off, exact or semantic"):
        setup.open_answers("sematic", tmp_path / "a.db")
