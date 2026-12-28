from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel

from docs_chat.chat import REFUSAL, DocsChat, find_citations
from docs_chat.retrieval import Hit


class FakeRetriever:
    def __init__(self, score):
        self.score = score

    def search(self, question, k):
        meta = {"file": "timeouts.md", "section": "Timeouts", "body": "Only the body."}
        return [Hit(Document(page_content="Default is 5s.", metadata=meta), self.score)]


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
        "text": "Only the body.",
        "score": 0.9,
    }
    # The log gets the text the model was shown, which also has the section title.
    assert events[1]["sources"] == [{"file": "timeouts.md", "text": "Default is 5s."}]
    assert text == "It is 5 seconds [1]."
    assert done == {"type": "done", "status": "answered", "cited": [1]}


def ask_weak(replies, **options):
    model = FakeListChatModel(responses=replies)
    chat = DocsChat(FakeRetriever(0.1), model, min_score=0.5, **options)
    return list(chat.stream("capital of Peru?"))


def test_weak_match_is_refused_when_the_model_says_the_sources_are_not_enough():
    events = ask_weak(["No.", "Lima [1]."])
    assert [e["type"] for e in events] == ["sources", "retrieved", "token", "done"]
    assert events[0]["sources"] == []
    assert events[1]["sources"] == [{"file": "timeouts.md", "text": "Default is 5s."}]
    assert events[2]["text"] == REFUSAL
    assert events[-1]["status"] == "refused"


def test_weak_match_is_answered_when_the_model_says_the_sources_are_enough():
    events = ask_weak(["Yes", "It is 5 seconds [1]."])
    assert events[-1]["status"] == "answered"


def test_the_check_can_be_turned_off():
    assert ask_weak(["Yes", "Lima [1]."], check_weak=False)[-1]["status"] == "refused"


def test_strong_match_skips_the_check():
    _, text, _ = run("It is 5 seconds [1].")  # one reply only: a check would use it up
    assert text == "It is 5 seconds [1]."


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
