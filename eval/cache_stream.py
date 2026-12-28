"""Send the same questions to the real app with the answer cache off, exact and semantic.

    uv run python ../eval/cache_stream.py      (from `backend/`, needs Ollama)

The questions are made up, with many repeats on purpose. The number of hits says nothing about
real readers. Questions with the same `meaning` can share one answer, so a hit between two
different meanings is a wrong answer.
"""

import json
import statistics
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from docs_chat.api import create_app
from docs_chat.log import QuestionLog, count
from docs_chat.setup import CHAT_MODEL, build_app_chat, open_answers

HERE = Path(__file__).parent


class CountingModel:
    """Passes everything to the real model and counts the calls."""

    def __init__(self, model):
        self.model = model
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return self.model.invoke(messages)

    def stream(self, messages):
        self.calls += 1
        return self.model.stream(messages)


def run(mode: str, questions: list[dict], folder: Path) -> dict:
    # Temporary files, so the real question log and the real cache are not touched.
    log = QuestionLog(folder / f"{mode}-log.db")
    answers = open_answers(mode, folder / f"{mode}-answers.db")
    service = build_app_chat(answers, mode)
    # Ollama remembers the prompts it has read. Without this, the second mode would look faster
    # only because it runs second. The warm up below loads the model again.
    subprocess.run(["ollama", "stop", CHAT_MODEL.removeprefix("ollama:")], check=True)
    chat = service if answers is None else service.chat
    list(chat.stream("warm up"))  # do not count the time to load the models
    chat.model = model = CountingModel(chat.model)

    api = TestClient(create_app(lambda: service, log, answers=answers))
    for item in questions:
        api.post("/api/chat", json={"question": item["question"]}).raise_for_status()

    meaning = {item["question"]: item["meaning"] for item in questions}
    rows = [
        {
            "question": row["question"],
            "status": row["status"],
            "first_token_ms": row["first_token_ms"],
            "cached_from": row["cached_from"],
            "wrong_hit": bool(row["cached_from"])
            and meaning[row["cached_from"]] != meaning[row["question"]],
            "answer": row["answer"],
        }
        for row in reversed(log.rows())  # oldest first
    ]
    hits = [r["first_token_ms"] for r in rows if r["cached_from"]]
    misses = [r["first_token_ms"] for r in rows if not r["cached_from"]]
    return {
        "model_calls": model.calls,
        "hits": len(hits),
        "wrong_hits": sum(r["wrong_hit"] for r in rows),
        "median_first_token_ms_hits": statistics.median(hits) if hits else None,
        "median_first_token_ms_misses": statistics.median(misses),
        "median_first_token_ms_all": statistics.median(hits + misses),
        "by_status": count(r["status"] for r in rows),
        "rows": rows,
    }


def main():
    questions = json.loads((HERE / "cache_stream.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        modes = {m: run(m, questions, Path(folder)) for m in ("off", "exact", "semantic")}
    report = {
        "model": CHAT_MODEL,
        "questions": len(questions),
        "meanings": len({q["meaning"] for q in questions}),
        "modes": modes,
    }
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    (HERE / "cache_stream_results.json").write_text(text)
    for mode, result in modes.items():
        print(mode, {k: v for k, v in result.items() if k != "rows"})
        for r in result["rows"]:
            if r["cached_from"]:
                print(
                    "  WRONG" if r["wrong_hit"] else "  ok   ",
                    r["cached_from"],
                    "->",
                    r["question"],
                )


if __name__ == "__main__":
    main()
