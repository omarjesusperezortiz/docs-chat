"""Wire the real models together. Everything heavy is created here and nowhere else."""

import os
from pathlib import Path

from docs_chat.cache import AnswerCache, CachedChat, fingerprint
from docs_chat.chat import DocsChat
from docs_chat.chunking import load_folder
from docs_chat.retrieval import HybridRetriever, Reranker

ROOT = Path(__file__).resolve().parents[3]
DOCS_DIR = Path(os.getenv("DOCS_CHAT_DOCS", ROOT / "corpus" / "httpx"))
INDEX_DIR = Path(os.getenv("DOCS_CHAT_INDEX", ROOT / ".index"))
WEB_DIR = ROOT / "frontend" / "dist"
LOG_FILE = Path(os.getenv("DOCS_CHAT_LOG", ROOT / ".data" / "questions.db"))
# "off", "exact" or "semantic". eval/cache_pairs.py shows why "semantic" is not the default.
CACHE_MODE = os.getenv("DOCS_CHAT_CACHE", "exact")
CACHE_FILE = LOG_FILE.with_name("answers.db")
CHAT_MODEL = os.getenv("DOCS_CHAT_MODEL", "ollama:llama3.2:3b")
# Chosen on the `dev` questions by eval/run.py.
MIN_SCORE = float(os.getenv("DOCS_CHAT_MIN_SCORE", "0.95"))

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def open_store():
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings

    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL, encode_kwargs={"normalize_embeddings": True}
    )
    return Chroma("docs", embeddings, persist_directory=str(INDEX_DIR))


def build_index() -> int:
    """Read the docs folder and replace the whole index."""
    chunks = load_folder(DOCS_DIR)
    if not chunks:
        raise SystemExit(f"No markdown files found in {DOCS_DIR}")
    store = open_store()
    store.reset_collection()
    store.add_documents(chunks, ids=[str(i) for i in range(len(chunks))])
    return len(chunks)


def load_reranker() -> Reranker:
    from sentence_transformers import CrossEncoder
    from torch.nn import Sigmoid

    model = CrossEncoder(RERANK_MODEL)

    def rerank(question: str, texts: list[str]) -> list[float]:
        pairs = [(question, text) for text in texts]
        return model.predict(pairs, activation_fn=Sigmoid()).tolist()

    return rerank


def build_retriever() -> HybridRetriever:
    from langchain_core.documents import Document

    store = open_store()
    saved = store.get()
    if not saved["ids"]:
        raise RuntimeError("The index is empty. Run: uv run python -m docs_chat.ingest")
    documents = [
        Document(id=id, page_content=text, metadata=meta)
        for id, text, meta in zip(saved["ids"], saved["documents"], saved["metadatas"], strict=True)
    ]
    return HybridRetriever(documents, store, load_reranker())


def build_chat() -> DocsChat:
    """The chat service without the answer cache. The evaluation uses this one."""
    from langchain.chat_models import init_chat_model

    # "provider:model", so another provider is a setting, not a code change.
    model = init_chat_model(CHAT_MODEL, temperature=0)
    return DocsChat(build_retriever(), model, min_score=MIN_SCORE)


def open_answers(mode: str = CACHE_MODE, path: Path = CACHE_FILE) -> AnswerCache | None:
    if mode not in ("off", "exact", "semantic"):
        raise ValueError(f"DOCS_CHAT_CACHE must be off, exact or semantic, not {mode!r}")
    return None if mode == "off" else AnswerCache(path)


def build_app_chat(answers: AnswerCache | None, mode: str = CACHE_MODE) -> DocsChat | CachedChat:
    """What the API uses: the chat service, behind the answer cache if it is on."""
    chat = build_chat()
    if answers is None:
        return chat
    # The search already loaded this embedding model, so semantic mode loads nothing new.
    embed = chat.retriever.vector_store.embeddings.embed_query if mode == "semantic" else None
    return CachedChat(chat, answers, fingerprint(chat, CHAT_MODEL), embed)
