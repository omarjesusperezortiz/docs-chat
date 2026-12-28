"""How often would a semantic cache give the answer of ANOTHER question? Run from `backend/`:

    uv run python ../eval/cache_pairs.py      (needs Ollama)

Each pair is a saved question and a new one. `same` says if one answer is right for both.

- `dev` pairs choose the lowest similarity that gives no wrong hit, for each policy.
- `test` pairs are only used to report the results.
"""

import json
import time
from pathlib import Path

import numpy as np

from docs_chat.cache import MIN_SIMILARITY, same_details
from docs_chat.log import question_key
from docs_chat.setup import CHAT_MODEL, EMBEDDING_MODEL, build_chat

HERE = Path(__file__).parent
GRID = [i / 100 for i in range(70, 102)]  # 1.01 is above every similarity: "never hit"

ASK = (
    "Question A: {a}\nQuestion B: {b}\n\n"
    "Would one answer be correct and complete for both questions? Reply with one word: yes or no."
)

# Every policy except "exact" also needs a minimum similarity.
POLICIES = {
    "exact": lambda s: s["exact"],
    "similarity": lambda s: True,
    "similarity + same source": lambda s: s["same_source"],
    "similarity + same words": lambda s: s["same_words"],
    "similarity + model": lambda s: s["model_says_same"],
    "similarity + same words + model": lambda s: s["same_words"] and s["model_says_same"],
}


def measure(chat, pair: dict) -> dict:
    """Collect every signal once. The policies below only combine them."""
    a, b = pair["a"], pair["b"]
    embed = chat.retriever.vector_store.embeddings.embed_query
    top_a, top_b = (chat.retriever.search(q, k=1)[0].document.id for q in (a, b))
    started = time.perf_counter()
    reply = chat.model.invoke(ASK.format(a=a, b=b)).text
    return {
        **pair,
        "similarity": round(float(np.dot(embed(a), embed(b))), 4),
        "exact": question_key(a) == question_key(b),
        "same_words": same_details(a, b),
        "same_source": top_a == top_b,
        "model_says_same": reply.strip().lower().startswith("yes"),
        "model_seconds": round(time.perf_counter() - started, 2),
    }


def score(rows: list[dict], policy: str, threshold: float) -> dict:
    accepts = POLICIES[policy]
    hits = [r for r in rows if accepts(r) and (policy == "exact" or r["similarity"] >= threshold)]
    correct = sum(r["same"] for r in hits)
    return {
        "correct_hits": correct,
        "missed_hits": sum(r["same"] for r in rows) - correct,
        "wrong_hits": len(hits) - correct,
        "wrong_pairs": [f"{r['a']} | {r['b']}" for r in hits if not r["same"]],
    }


def safest_threshold(rows: list[dict], policy: str) -> float:
    """The lowest similarity with no wrong hit. Fewer hits is fine, a wrong one is not."""
    return next(t for t in GRID if score(rows, policy, t)["wrong_hits"] == 0)


def main():
    pairs = json.loads((HERE / "cache_pairs.json").read_text())
    chat = build_chat()
    chat.model.invoke("warm up")
    rows = [measure(chat, pair) for pair in pairs]
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]

    report = {
        "model": CHAT_MODEL,
        "embedding_model": EMBEDDING_MODEL,
        "min_similarity_in_the_app": MIN_SIMILARITY,
        "test_pairs": {
            "same": sum(r["same"] for r in test),
            "different": sum(not r["same"] for r in test),
        },
        "median_model_seconds": float(np.median([r["model_seconds"] for r in rows])),
        "policies": {},
    }
    for policy in POLICIES:
        threshold = None if policy == "exact" else safest_threshold(dev, policy)
        report["policies"][policy] = {
            "threshold_from_dev": threshold,
            "dev": score(dev, policy, threshold),
            "test": score(test, policy, threshold),
        }
    # Not used to choose anything. It shows the price of more hits with similarity alone.
    report["similarity_alone_on_test"] = {
        t: {k: v for k, v in score(test, "similarity", t).items() if k != "wrong_pairs"}
        for t in (0.75, 0.8, 0.85, 0.9, 0.95)
    }
    report["rows"] = rows
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    (HERE / "cache_pairs_results.json").write_text(text)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
