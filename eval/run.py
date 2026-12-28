"""Measure the system on real questions. Run from `backend/`:

    uv run python ../eval/run.py

- `dev` questions choose the refusal threshold.
- `test` questions are only used to report the results.
"""

import json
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


def best_threshold(retriever, questions) -> dict:
    """Threshold with the best balance of answering and refusing."""
    scored = [(retriever.search(q["question"], 1)[0].score, bool(q["gold"])) for q in questions]
    good = [s for s, answerable in scored if answerable]
    bad = [s for s, answerable in scored if not answerable]

    def balance(t):
        return (sum(s >= t for s in good) / len(good) + sum(s < t for s in bad) / len(bad)) / 2

    grid = [i / 100 for i in range(1, 100)]
    top = max(balance(t) for t in grid)
    winners = [t for t in grid if balance(t) == top]
    return {
        "threshold": winners[len(winners) // 2],  # middle of the winning range
        "balanced_accuracy": top,
        "answerable_scores": sorted(round(s, 3) for s in good),
        "unanswerable_scores": sorted(round(s, 3) for s in bad),
    }


def has_facts(answer: str, facts: list[list[str]]) -> bool:
    """Every group must appear; inside a group any spelling is fine."""
    answer = answer.lower()
    return all(any(option.lower() in answer for option in group) for group in facts)


def ask(chat: DocsChat, q: dict) -> dict:
    events = list(chat.stream(q["question"]))
    answer = "".join(e["text"] for e in events if e["type"] == "token")
    sources = events[0]["sources"]
    done = events[-1]
    cited = [s for s in sources if s["id"] in done["cited"]]
    return {
        "question": q["question"],
        "answerable": bool(q["gold"]),
        "status": done["status"],
        "refused_by": None if done["status"] != "refused" else "model" if sources else "gate",
        "correct": bool(q["gold"]) and done["status"] != "refused" and has_facts(answer, q["facts"]),
        "answer": answer,
        "cited": [f"{s['file']} > {s['section']}" for s in cited],
    }


def main():
    questions = json.loads((HERE / "questions.json").read_text())
    dev = [q for q in questions if q["split"] == "dev"]
    test = [q for q in questions if q["split"] == "test"]
    answerable = [q for q in test if q["gold"]]

    chat = build_chat()
    r = chat.retriever
    searches = {
        "keyword (BM25)": r.keyword_search,
        "vector": r.vector_search,
        "hybrid": r.hybrid_search,
        "hybrid + reranker": lambda q, k: [hit.document for hit in r.search(q, k)],
    }
    retrieval = {name: retrieval_metrics(s, answerable) for name, s in searches.items()}
    threshold = best_threshold(r, dev)
    rows = [ask(chat, q) for q in test]

    good = [row for row in rows if row["answerable"]]
    bad = [row for row in rows if not row["answerable"]]
    answers = {
        "answerable_questions": len(good),
        "correct": sum(row["correct"] for row in good),
        "wrongly_refused": sum(row["status"] == "refused" for row in good),
        "answered_with_citation": sum(row["status"] == "answered" for row in good),
        "unanswerable_questions": len(bad),
        "correctly_refused": sum(row["status"] == "refused" for row in bad),
        "refused_by_gate": sum(row["refused_by"] == "gate" for row in bad),
    }
    report = {
        "model": CHAT_MODEL,
        "min_score": MIN_SCORE,
        "threshold_from_dev": threshold,
        "retrieval_on_test": retrieval,
        "answers_on_test": answers,
        "rows": rows,
    }
    (HERE / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
