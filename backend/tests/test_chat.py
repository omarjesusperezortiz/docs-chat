from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel

from docs_chat.chat import REFUSAL, DocsChat, find_citations
from docs_chat.retrieval import Hit


class FakeRetriever:
    def __init__(self, score):
        self.score = score

    def search(self, question, k):
        meta = {"file": "timeouts.md", "section": "Timeouts", "body": "Default is 5s."}
        return [Hit(Document(page_content="Default is 5s.", metadata=meta), self.score)]


class ExplodingModel:
    def stream(self, messages):
        raise AssertionError("the model must not be called")


def run(answer, score=0.9):
    model = FakeListChatModel(responses=[answer])
    events = list(DocsChat(FakeRetriever(score), model, min_score=0.5).stream("timeout?"))
    text = "".join(e["text"] for e in events if e["type"] == "token")
    return events, text, events[-1]


def test_streams_sources_then_tokens_then_done():
    events, text, done = run("It is 5 seconds [1].")
    assert events[0]["type"] == "sources"
    assert events[0]["sources"][0] == {
        "id": 1,
        "file": "timeouts.md",
        "section": "Timeouts",
        "text": "Default is 5s.",
        "score": 0.9,
    }
    assert text == "It is 5 seconds [1]."
    assert done == {"type": "done", "status": "answered", "cited": [1]}


def test_weak_matches_are_refused_without_calling_the_model():
    chat = DocsChat(FakeRetriever(0.1), ExplodingModel(), min_score=0.5)
    events = list(chat.stream("capital of Peru?"))
    assert [e["type"] for e in events] == ["sources", "token", "done"]
    assert events[0]["sources"] == []
    assert events[1]["text"] == REFUSAL
    assert events[-1]["status"] == "refused"


def test_model_can_also_refuse():
    _, _, done = run("I don\u2019t know based on these docs.")
    assert done["status"] == "refused"


def test_answer_without_citations_is_flagged():
    _, _, done = run("It is 5 seconds.")
    assert done["status"] == "uncited"


def test_citations_to_sources_that_do_not_exist_are_ignored():
    assert find_citations("Yes [1], also [7] and [1].", source_count=2) == [1]


def test_grouped_citations():
    assert find_citations("Yes [1, 2].", source_count=2) == [1, 2]


def test_list_indexes_in_code_are_not_citations():
    assert find_citations("Use `items[1]`.\n```python\nx = a[2]\n```", source_count=2) == []
