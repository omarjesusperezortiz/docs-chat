from langchain_core.documents import Document

from docs_chat.retrieval import HybridRetriever, reciprocal_rank_fusion, tokenize


def doc(name, text):
    return Document(id=name, page_content=text, metadata={"file": name})


DOCS = [
    doc("proxy", "Set HTTP_PROXY to route traffic through a proxy"),
    doc("timeout", "The default timeout is five seconds"),
    doc("cookies", "Cookies persist across requests"),
]


class FakeStore:
    """Vector search that always returns the documents in a fixed order."""

    def __init__(self, order):
        self.order = order

    def similarity_search(self, query, k):
        return self.order[:k]


def word_overlap(query, texts):
    words = set(tokenize(query))
    return [len(words & set(tokenize(t))) / len(words) for t in texts]


def test_tokenize_keeps_identifiers_whole():
    assert tokenize("Use `HTTP_PROXY` now.") == ["use", "http_proxy", "now"]


def test_fusion_prefers_documents_found_by_both_searches():
    a, b, c = DOCS
    assert reciprocal_rank_fusion([[a, b], [b, c]])[0] is b


def test_fusion_does_not_repeat_documents():
    a, b, _ = DOCS
    assert len(reciprocal_rank_fusion([[a, b], [b, a]])) == 2


def test_keyword_search_finds_exact_identifiers():
    retriever = HybridRetriever(DOCS, FakeStore(DOCS), word_overlap)
    assert retriever.keyword_search("HTTP_PROXY", 3)[0].id == "proxy"


def test_keyword_search_ignores_documents_without_any_query_word():
    retriever = HybridRetriever(DOCS, FakeStore(DOCS), word_overlap)
    assert retriever.keyword_search("zebra", 3) == []


def test_reranker_decides_the_final_order():
    wrong_order = [DOCS[2], DOCS[0], DOCS[1]]
    retriever = HybridRetriever(DOCS, FakeStore(wrong_order), word_overlap)
    hits = retriever.search("default timeout", k=2)
    assert hits[0].document.id == "timeout"
    assert hits[0].score == 1.0
    assert len(hits) == 2
