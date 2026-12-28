"""HTTP API. POST /api/chat streams the answer as one JSON event per line."""

import json
import logging
import os
import time
from collections.abc import Callable, Iterator
from functools import cache
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from docs_chat.cache import AnswerCache
from docs_chat.log import QuestionLog
from docs_chat.setup import LOG_FILE, WEB_DIR, build_app_chat, open_answers

logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class VoteRequest(BaseModel):
    id: int
    vote: Literal[1, -1] | None


def create_app(
    get_chat: Callable,
    log: QuestionLog,
    origins: list[str] | None = None,
    answers: AnswerCache | None = None,
) -> FastAPI:
    app = FastAPI(title="docs-chat")
    # The widget lives on other websites, so the browser asks if those may call this API.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or [],
        allow_methods=["POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        started = time.perf_counter()
        service = get_chat()  # before streaming, so setup errors are a normal HTTP 500

        def lines() -> Iterator[str]:
            status = "stopped"  # stays like this if the reader leaves before the end
            first_token_ms = None
            done = None
            answer = ""
            retrieved = []
            cached_from = None
            try:
                for event in service.stream(request.question):
                    if event["type"] == "token":
                        answer += event["text"]
                        if first_token_ms is None:
                            first_token_ms = round((time.perf_counter() - started) * 1000)
                    if event["type"] == "done":
                        status, done = event["status"], event
                    elif event["type"] == "retrieved":
                        retrieved = event["sources"]  # for the log, never for the browser
                        cached_from = event.get("cached_from")
                    else:
                        yield json.dumps(event) + "\n"
            except Exception:
                logger.exception("Chat failed")
                status = "error"
                message = "The language model failed. Is Ollama running?"
                yield json.dumps({"type": "error", "message": message}) + "\n"
            finally:
                id = log.add(
                    request.question, status, first_token_ms, answer, retrieved, cached_from
                )
            if done:
                yield json.dumps({**done, "id": id}) + "\n"  # the id is needed to vote

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.post("/api/vote", status_code=204)
    def vote(request: VoteRequest):
        if not log.vote(request.id, request.vote):
            raise HTTPException(404, "Unknown question")
        if answers and request.vote == -1:
            answers.forget(log.answer(request.id))

    @app.get("/api/insights")
    def insights():
        return log.summary()

    return app


answers = open_answers()  # None when the answer cache is off

# The models are loaded once, on the first question.
app = create_app(
    cache(lambda: build_app_chat(answers)),
    QuestionLog(LOG_FILE),
    origins=[o for o in os.getenv("DOCS_CHAT_ORIGINS", "").split(",") if o],
    answers=answers,
)

# After `npm run build`, this server also gives out the pages and the widget script.
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True))
