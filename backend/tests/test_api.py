import json

from fastapi.testclient import TestClient

from docs_chat.api import create_app


class FakeChat:
    def stream(self, question):
        yield {"type": "token", "text": f"echo {question}"}
        yield {"type": "done", "status": "answered", "cited": [1]}


class BrokenChat:
    def stream(self, question):
        yield {"type": "sources", "sources": []}
        raise ConnectionError("ollama is not running")


def post(chat, body):
    return TestClient(create_app(lambda: chat)).post("/api/chat", json=body)


def test_chat_streams_one_json_event_per_line():
    response = post(FakeChat(), {"question": "hi"})
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events[0]["text"] == "echo hi"
    assert events[1]["type"] == "done"


def test_blank_question_is_rejected():
    assert post(FakeChat(), {"question": "   "}).status_code == 422


def test_model_failure_becomes_an_error_event_without_internal_details():
    last = json.loads(post(BrokenChat(), {"question": "hi"}).text.splitlines()[-1])
    assert last["type"] == "error"
    assert "ConnectionError" not in last["message"]
