"""HTTP API: POST /api/chat streams the answer as one JSON event per line."""

import json
import logging
from collections.abc import Callable, Iterator
from functools import cache
from typing import Annotated

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints

from docs_chat.setup import build_chat

logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def create_app(get_chat: Callable) -> FastAPI:
    app = FastAPI(title="docs-chat")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        service = get_chat()  # before streaming, so setup errors are a normal HTTP 500

        def lines() -> Iterator[str]:
            try:
                for event in service.stream(request.question):
                    yield json.dumps(event) + "\n"
            except Exception:
                logger.exception("Chat failed")
                message = "The language model failed. Is Ollama running?"
                yield json.dumps({"type": "error", "message": message}) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    return app


# The models are loaded once, on the first question.
app = create_app(cache(build_chat))
