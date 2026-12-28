import json

import pytest

from docs_chat.cases import draft, export, main, mask
from docs_chat.log import QuestionLog

SOURCES = [{"file": "timeouts.md", "text": "Timeouts\n\nThe default is five\nseconds."}]


@pytest.fixture
def log(tmp_path):
    return QuestionLog(tmp_path / "log.db")


def ask(log, question, status="answered", answer="An answer", vote=None):
    log.vote(log.add(question, status, 10, answer, SOURCES), vote)


def reviewed(**changes):
    entry = {
        "id": "log-1",
        "question": "How long?",
        "why": ["refused"],
        "status": "refused",
        "answer_given": "I don't know",
        "answerable": True,
        "facts": [["5", "five seconds"]],
        "critical": False,
        "ci": False,
        "sources": SOURCES,
    }
    return {**entry, **changes}


def test_draft_says_why_each_question_was_picked(log):
    ask(log, "Fine", vote=1)
    ask(log, "Bad", vote=-1)
    ask(log, "No source", "uncited")
    ask(log, "Unknown", "refused")
    ask(log, "Popular?")
    ask(log, "popular")
    assert {e["question"]: e["why"] for e in draft(log.rows())} == {
        "popular": ["asked 2 times"],
        "Unknown": ["refused"],
        "No source": ["answered without a citation"],
        "Bad": ["voted down"],
    }


def test_draft_leaves_the_right_answer_to_a_person(log):
    ask(log, "Q", "refused", answer="I don't know.")
    [entry] = draft(log.rows())
    assert (entry["answerable"], entry["facts"]) == (None, [])
    assert (entry["answer_given"], entry["sources"]) == ("I don't know.", SOURCES)


def test_draft_shows_the_worst_answer_of_a_repeated_question(log):
    ask(log, "Q", answer="disliked", vote=-1)
    ask(log, "q?", answer="newest")
    [entry] = draft(log.rows())
    assert entry["answer_given"] == "disliked"


def test_ids_do_not_change_when_the_log_grows(log):
    ask(log, "How do I X?", "refused")
    [before] = draft(log.rows())
    ask(log, "Other", "refused")
    ask(log, "how do i  x", "refused")
    after = draft(log.rows())
    assert after[0]["id"] == before["id"] != after[1]["id"]


def test_emails_and_long_tokens_are_masked(log):
    assert mask("I am ana.p+x@mail.example.com") == "I am [email]"
    assert mask("key sk-abc123def456ghi789jkl0 fails") == "key [token] fails"
    assert mask("RemoteProtocolErrorException and NO_PROXY") == (
        "RemoteProtocolErrorException and NO_PROXY"
    )
    ask(log, "Why can't bob@example.com log in?", "refused", answer="Ask bob@example.com")
    assert "bob@" not in json.dumps(draft(log.rows()))


def test_export_writes_exactly_the_prompt_gate_fields():
    refusal = reviewed(id="log-2", answerable=False, facts=[])
    untouched = reviewed(id="log-3", answerable=None, facts=[])
    cases = export([reviewed(), refusal, untouched])
    assert [case["id"] for case in cases] == ["log-1", "log-2"]
    assert cases[0] == {
        "id": "log-1",
        "question": "How long?",
        "answerable": True,
        "facts": [["5", "five seconds"]],
        "critical": False,
        "ci": False,
        "sources": SOURCES,
    }


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"answerable": None}, "must be true or false"),
        ({"answerable": "yes"}, "must be true or false"),
        ({"facts": []}, "needs at least one fact"),
        ({"answerable": False}, "must be empty"),
        ({"facts": ["five"]}, "list of lists"),
        ({"facts": [[""]]}, "list of lists"),
        ({"facts": [["five"], ["minutes"]]}, "no source contains ['minutes']"),
        ({"sources": []}, "`sources` is missing"),
        ({"question": ""}, "must be text"),
    ],
)
def test_export_refuses_an_entry_that_is_not_ready(changes, message):
    with pytest.raises(SystemExit) as stop:
        export([reviewed(id="log-0"), reviewed(**changes)])
    assert "log-1: " in str(stop.value)
    assert message in str(stop.value)


def test_export_refuses_repeated_ids_and_files_without_a_review():
    with pytest.raises(SystemExit, match="log-1: this id is repeated"):
        export([reviewed(), reviewed()])
    with pytest.raises(SystemExit, match="no entry has been reviewed"):
        export([reviewed(answerable=None, facts=[])])


def test_both_commands_from_a_log_to_a_file(log, tmp_path, capsys):
    drafts, cases = tmp_path / "drafts.json", tmp_path / "cases.json"
    log.add("Old row without sources", "refused", 10)
    log.add("Left early", "stopped", 10, "Half an", SOURCES)
    ask(log, "How long?", "refused")
    main(["draft", "--out", str(drafts)], log.path)
    assert "no finished answer): 2" in capsys.readouterr().out

    [entry] = json.loads(drafts.read_text())
    drafts.write_text(json.dumps([{**entry, "answerable": True, "facts": [["five"]]}]))
    main(["export", str(drafts), "--out", str(cases)])
    assert json.loads(cases.read_text())[0]["facts"] == [["five"]]

    with pytest.raises(SystemExit, match="already exists"):
        main(["draft", "--out", str(drafts)], log.path)
    drafts.write_text("[{,}]")
    with pytest.raises(SystemExit, match="not valid JSON"):
        main(["export", str(drafts), "--out", str(tmp_path / "other.json")])


def test_a_log_with_only_old_rows_writes_no_file(log, tmp_path):
    log.add("Old row without sources", "refused", 10)
    with pytest.raises(SystemExit, match="Nothing to review"):
        main(["draft", "--out", str(tmp_path / "d.json")], log.path)
    assert not (tmp_path / "d.json").exists()


def test_draft_without_a_log_does_not_create_one(tmp_path):
    missing = tmp_path / "missing.db"
    with pytest.raises(SystemExit, match="no question log"):
        main(["draft", "--out", str(tmp_path / "d.json")], missing)
    assert not missing.exists()
