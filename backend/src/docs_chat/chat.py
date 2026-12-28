"""Answer a question from the docs, streaming the result as small events."""

import re
from collections.abc import Iterator

from langchain_core.prompts import ChatPromptTemplate

from docs_chat.retrieval import Hit

REFUSAL = "I don't know. I couldn't find anything in the docs that answers this."

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You answer questions about software documentation.\n"
            "Rules:\n"
            "- Use only the numbered sources. Never use outside knowledge.\n"
            "- After every claim, cite its source like this: [1].\n"
            "- If the sources do not answer the question, reply only: I don't know.\n"
            "- Be brief: one to three sentences, plus a short code example if it helps.",
        ),
        ("human", "Sources:\n\n{sources}\n\nQuestion: {question}"),
    ]
)


def find_citations(answer: str, source_count: int) -> list[int]:
    """Return the source numbers cited in the prose, skipping code such as `items[1]`."""
    prose = re.sub(r"```.*?(```|$)|`[^`\n]*`", "", answer, flags=re.DOTALL)
    cited = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", prose):
        cited.update(int(number) for number in group.split(","))
    return sorted(n for n in cited if 1 <= n <= source_count)


def is_refusal(answer: str) -> bool:
    return answer.strip().lower().replace("\u2019", "'").startswith("i don't know")


def format_sources(hits: list[Hit]) -> str:
    return "\n\n".join(f"[{i}] {hit.document.page_content}" for i, hit in enumerate(hits, start=1))


class DocsChat:
    def __init__(self, retriever, model, min_score: float, top_k: int = 4):
        self.retriever = retriever
        self.model = model
        self.min_score = min_score
        self.top_k = top_k

    def stream(self, question: str) -> Iterator[dict]:
        """Yield one `sources` event, many `token` events and one `done` event."""
        hits = self.retriever.search(question, k=self.top_k)

        # Gate: if even the best source is a weak match, do not let the model guess.
        if not hits or hits[0].score < self.min_score:
            yield {"type": "sources", "sources": []}
            yield {"type": "token", "text": REFUSAL}
            yield {"type": "done", "status": "refused", "cited": []}
            return

        yield {"type": "sources", "sources": [to_source(i, h) for i, h in enumerate(hits, 1)]}

        answer = ""
        messages = PROMPT.format_messages(sources=format_sources(hits), question=question)
        for chunk in self.model.stream(messages):
            if chunk.text:
                answer += chunk.text
                yield {"type": "token", "text": chunk.text}

        cited = find_citations(answer, len(hits))
        if is_refusal(answer):
            status = "refused"
        else:
            status = "answered" if cited else "uncited"
        yield {"type": "done", "status": status, "cited": cited}


def to_source(number: int, hit: Hit) -> dict:
    meta = hit.document.metadata
    return {
        "id": number,
        "file": meta["file"],
        "section": meta["section"],
        "text": meta["body"],
        "score": round(hit.score, 3),
    }
