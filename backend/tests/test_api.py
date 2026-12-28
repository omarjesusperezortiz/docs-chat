import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel

from docs_chat.api import create_app
from docs_chat.chat import REFUSAL, DocsChat
from docs_chat.log import QuestionLog
from docs_chat.retrieval import Hit


class FakeChat:
    def stream(self, question):
        yield {"type": "token", "text": f"echo {question}"}
        yield {"type": "done", "status": "answered", "cited": [1]}


class BrokenChat:
    def stream(self, question):
        yield {"type": "sources", "sources": []}
        raise ConnectionError("ollama is not running")


@pytest.fixture
def log(tmp_path):
    return QuestionLog(tmp_path / "log.db")


def client(chat, log, origins=None):
    return TestClient(create_app(lambda: chat, log, origins))


def ask(chat, log, question="hi"):
    response = client(chat, log).post("/api/chat", json={"question": question})
    return response, [json.loads(line) for line in response.text.splitlines()]


def test_chat_streams_one_json_event_per_line(log):
    response, events = ask(FakeChat(), log)
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert events[0]["text"] == "echo hi"
    assert events[-1]["type"] == "done"


def test_blank_question_is_rejected(log):
    response = client(FakeChat(), log).post("/api/chat", json={"question": "   "})
    assert response.status_code == 422


def test_model_failure_becomes_an_error_event_without_internal_details(log):
    _, events = ask(BrokenChat(), log)
    assert events[-1]["type"] == "error"
    assert "ConnectionError" not in events[-1]["message"]
    assert log.summary()["by_status"] == {"error": 1}


def test_question_is_logged_and_can_be_voted(log):
    _, events = ask(FakeChat(), log)
    api = client(FakeChat(), log)
    assert api.post("/api/vote", json={"id": events[-1]["id"], "vote": -1}).status_code == 204
    insights = api.get("/api/insights").json()
    assert insights["votes"] == {"up": 0, "down": 1}
    assert insights["median_first_token_ms"] >= 0


def chat_with(replies):
    """The real DocsChat with a weak match, so the first reply answers "are they enough?"."""
    meta = {"file": "a.md", "section": "Secret section", "body": "Secret body"}
    hit = Hit(Document(page_content="Secret section\n\nSecret body", metadata=meta), 0.1)
    retriever = SimpleNamespace(search=lambda question, k: [hit])
    return DocsChat(retriever, FakeListChatModel(responses=replies), min_score=0.5)


def test_refusal_logs_the_sources_but_does_not_send_them(log):
    response, events = ask(chat_with(["No"]), log)
    assert [e["type"] for e in events] == ["sources", "token", "done"]
    assert events[0]["sources"] == []
    assert "Secret" not in response.text
    [row] = log.rows()
    assert (row["status"], row["answer"]) == ("refused", REFUSAL)
    assert json.loads(row["sources"]) == [{"file": "a.md", "text": "Secret section\n\nSecret body"}]


def test_answer_is_logged_whole(log):
    response, _ = ask(chat_with(["Yes", "It is five [1]."]), log)
    assert "retrieved" not in response.text
    assert log.rows()[0]["answer"] == "It is five [1]."


def test_insights_do_not_send_answers_or_sources(log):
    ask(chat_with(["No"]), log)
    [recent] = client(FakeChat(), log).get("/api/insights").json()["recent"]
    assert set(recent) == {"id", "asked_at", "question", "status", "first_token_ms", "vote"}


def test_vote_errors(log):
    api = client(FakeChat(), log)
    assert api.post("/api/vote", json={"id": 99, "vote": 1}).status_code == 404
    assert api.post("/api/vote", json={"id": 1, "vote": 5}).status_code == 422


def test_reader_who_leaves_early_is_logged_as_stopped(log):
    import asyncio

    from docs_chat.api import ChatRequest

    app = create_app(lambda: FakeChat(), log)
    route = next(r for r in app.routes if getattr(r, "path", "") == "/api/chat")

    async def read_one_line_and_leave():
        body = route.endpoint(ChatRequest(question="hi")).body_iterator
        await anext(body)
        await body.aclose()

    asyncio.run(read_one_line_and_leave())
    import gc

    gc.collect()
    assert log.summary()["by_status"] == {"stopped": 1}


def test_only_listed_websites_may_call_the_api(log):
    api = client(FakeChat(), log, origins=["https://docs.example.com"])

    def allowed(origin):
        response = api.post("/api/chat", json={"question": "hi"}, headers={"Origin": origin})
        return response.headers.get("access-control-allow-origin")

    assert allowed("https://docs.example.com") == "https://docs.example.com"
    assert allowed("https://evil.example.com") is None
