"""Measure the system on real questions. Run from `backend/`:

    uv run python ../eval/run.py

- `dev` questions choose the refusal threshold.
- `test` questions are only used to report the results.
"""

import json
import statistics
import time
from pathlib import Path

from docs_chat.chat import DocsChat
from docs_chat.setup import CHAT_MODEL, MIN_SCORE, build_chat

HERE = Path(__file__).parent
K = 4


def is_gold(document, gold: list[str]) -> bool:
    """`gold` items look like "file.md" or "file.md#Start of the section path"."""
    meta = document.metadata
    for item in gold:
        file, _, section = item.partition("#")
        if meta["file"] == file and section in meta["section"]:
            return True
    return False


def retrieval_metrics(search, questions) -> dict:
    """hit@k: was a correct section in the first k results? MRR: how high was it?"""
    ranks = []
    for q in questions:
        found = [is_gold(d, q["gold"]) for d in search(q["question"], K)]
        ranks.append(found.index(True) + 1 if True in found else None)
    n = len(ranks)
    return {
        "hit@1": sum(r == 1 for r in ranks) / n,
        f"hit@{K}": sum(r is not None for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
    }


def best_threshold(chat: DocsChat, questions) -> dict:
    """The score from which we trust a match without the yes/no check."""
    always_check = DocsChat(chat.retriever, chat.model, min_score=2, top_k=chat.top_k)
    scored = []
    for q in questions:
        hits = chat.retriever.search(q["question"], K)
        enough = always_check.sources_are_enough(q["question"], hits)
        scored.append((hits[0].score, enough, bool(q["gold"])))

    def balance(t):
        passed = [(score >= t or enough, answerable) for score, enough, answerable in scored]
        good = [p for p, answerable in passed if answerable]
        bad = [not p for p, answerable in passed if not answerable]
        return (sum(good) / len(good) + sum(bad) / len(bad)) / 2

    grid = [i / 100 for i in range(1, 100)]
    top = max(balance(t) for t in grid)
    winners = [t for t in grid if balance(t) == top]
    return {"threshold": winners[len(winners) // 2], "balanced_accuracy": top}


def has_facts(answer: str, facts: list[list[str]]) -> bool:
    """Every group must appear; inside a group any spelling is fine."""
    answer = answer.lower()
    return all(any(option.lower() in answer for option in group) for group in facts)


def ask(chat: DocsChat, q: dict) -> dict:
    started = time.perf_counter()
    events, first_token = [], None
    for event in chat.stream(q["question"]):
        if event["type"] == "token" and first_token is None:
            first_token = time.perf_counter() - started
        events.append(event)
    answer = "".join(e["text"] for e in events if e["type"] == "token")
    sources = events[0]["sources"]
    done = events[-1]
    cited = [s for s in sources if s["id"] in done["cited"]]
    return {
        "question": q["question"],
        "answerable": bool(q["gold"]),
        "status": done["status"],
        "refused_by": None if done["status"] != "refused" else "model" if sources else "gate",
        "correct": bool(q["gold"])
        and done["status"] != "refused"
        and has_facts(answer, q["facts"]),
        "first_token_s": round(first_token, 2),
        "answer": answer,
        "cited": [f"{s['file']} > {s['section']}" for s in cited],
    }


def summarize(rows: list[dict]) -> dict:
    good = [row for row in rows if row["answerable"]]
    bad = [row for row in rows if not row["answerable"]]
    return {
        "answerable_questions": len(good),
        "correct": sum(row["correct"] for row in good),
        "wrongly_refused": sum(row["status"] == "refused" for row in good),
        "answered_with_citation": sum(row["status"] == "answered" for row in good),
        "unanswerable_questions": len(bad),
        "correctly_refused": sum(row["status"] == "refused" for row in bad),
        "refused_by_gate": sum(row["refused_by"] == "gate" for row in bad),
        "median_first_token_s": statistics.median(row["first_token_s"] for row in rows),
    }


def main():
    questions = json.loads((HERE / "questions.json").read_text())
    dev = [q for q in questions if q["split"] == "dev"]
    test = [q for q in questions if q["split"] == "test"]
    answerable = [q for q in test if q["gold"]]

    chat = build_chat()
    r = chat.retriever
    r.search("warm up", 1)
    searches = {
        "keyword (BM25)": r.keyword_search,
        "vector": r.vector_search,
        "hybrid": r.hybrid_search,
        "hybrid + reranker": lambda q, k: [hit.document for hit in r.search(q, k)],
    }
    versions = {
        "score only": DocsChat(r, chat.model, min_score=0.63, check_weak=False),
        "score + check": chat,
    }
    rows = {name: [ask(version, q) for q in test] for name, version in versions.items()}
    report = {
        "model": CHAT_MODEL,
        "min_score": MIN_SCORE,
        "threshold_from_dev": best_threshold(chat, dev),
        "retrieval_on_test": {n: retrieval_metrics(s, answerable) for n, s in searches.items()},
        "answers_on_test": {name: summarize(rows[name]) for name in versions},
        "rows": rows,
    }
    (HERE / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
