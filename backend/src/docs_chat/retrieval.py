"""Find the chunks that answer a question.

Two searches run side by side and a third model has the last word:

1. vector search   -> finds the same meaning in different words
2. keyword search  -> finds exact names such as `HTTP_PROXY` (BM25)
3. reranker        -> reads question and chunk together and scores the match
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

# Scores each text against the question, from 0 (unrelated) to 1 (relevant).
Reranker = Callable[[str, list[str]], list[float]]


@dataclass
class Hit:
    document: Document
    score: float


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def reciprocal_rank_fusion(rankings: list[list[Document]], k: int = 60) -> list[Document]:
    """Merge rankings by position, because their raw scores are not comparable."""
    scores: dict[str, float] = {}
    documents: dict[str, Document] = {}
    for ranking in rankings:
        for position, document in enumerate(ranking, start=1):
            documents[document.id] = document
            scores[document.id] = scores.get(document.id, 0) + 1 / (k + position)
    best_first = sorted(scores, key=scores.get, reverse=True)
    return [documents[id] for id in best_first]


class HybridRetriever:
    def __init__(self, documents: list[Document], vector_store, rerank: Reranker):
        self.documents = documents
        self.vector_store = vector_store
        self.rerank = rerank
        self.bm25 = BM25Okapi([tokenize(d.page_content) for d in documents])

    def vector_search(self, question: str, k: int) -> list[Document]:
        return self.vector_store.similarity_search(question, k=k)

    def keyword_search(self, question: str, k: int) -> list[Document]:
        words = tokenize(question)
        scores = self.bm25.get_scores(words)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        wanted = set(words)
        found = [self.documents[i] for i in order]
        return [d for d in found if wanted & set(tokenize(d.page_content))]

    def hybrid_search(self, question: str, k: int) -> list[Document]:
        rankings = [self.vector_search(question, 20), self.keyword_search(question, 20)]
        return reciprocal_rank_fusion(rankings)[:k]

    def search(self, question: str, k: int = 4) -> list[Hit]:
        candidates = self.hybrid_search(question, 20)
        if not candidates:
            return []
        scores = self.rerank(question, [d.page_content for d in candidates])
        hits = [Hit(d, float(s)) for d, s in zip(candidates, scores, strict=True)]
        return sorted(hits, key=lambda hit: hit.score, reverse=True)[:k]
