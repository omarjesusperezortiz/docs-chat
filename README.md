# docs-chat

**Ask your docs a question. Get an answer you can check, or an honest "I don't know".**

[![Animated explainer: an invented answer, how docs-chat finds and checks sources, and the test results](docs/video.gif)](docs/video.mp4)

<sub>40-second explainer, no sound. Click it for the Full HD version.</sub>

Ask a small language model how to parse HTML with HTTPX and it will tell you to call
`response.html()`. It sounds right. It comes with a code example. **That method does not exist.**

That is the real problem with chatting with documentation: a wrong answer looks exactly
like a right one. docs-chat is built around that problem:

- **Every citation opens.** Click `[1]` and read the exact section the model was given.
- **Weak match, no answer.** If the docs do not cover the question, the model is never called.
- **No citation, visible warning.** The invented `response.html()` above is a real answer from
  this project's evaluation. It cited nothing, so the UI flags it.
- **Measured, not assumed.** 40 test questions, 14 of them with no answer in the docs.
  The failures are listed below too.

It runs on your machine, with no API key: LangChain, FastAPI, Chroma, Ollama and React.

## The real app

![Asking two questions: one is answered with a source, the other is refused](docs/demo.gif)

## Does it work?

Tested on the real [HTTPX](https://github.com/encode/httpx) documentation (22 files, 231 chunks).

**Finding the right section** (26 questions that the docs answer)

| Search | Right section first | Right section in top 4 |
|---|---|---|
| Vector only | 73% | 92% |
| Keyword only (BM25) | 77% | 92% |
| Both, merged | 77% | 100% |
| **Both, merged, then reranked** | **96%** | **100%** |

**Answering** (Llama 3.2 3B, running locally)

| | Result |
|---|---|
| Questions with an answer: contains the expected facts | 21 of 26 |
| Questions with an answer: wrongly refused | 5 of 26 |
| Questions without an answer: correctly refused | 13 of 14 |

**What goes wrong**

- **It is too cautious.** All 5 misses are refusals, and in all 5 the right section had been
  found. The reranker gave it a low score, so the threshold blocked it. "Why am I getting a
  301 instead of the final page?" is one: the docs talk about redirects, not about 301.
- **It forgets to cite.** 5 of the 21 good answers had no citation, so they show the warning too.
- **The check is simple.** It looks for expected words. At least one of the 21
  should not count: the `.netrc` answer names the right class but shows different code.
- **It is a small test**, on one set of docs. One question moves a result by about 4 points.

The threshold was chosen on 16 separate questions and was not adjusted after seeing these
results. Every answer is in [`eval/results.json`](eval/results.json).

## How it works

```mermaid
flowchart TD
    Q[Question] --> V[Vector search<br/>same meaning]
    Q --> K[Keyword search<br/>exact names]
    V --> M[Merge]
    K --> M
    M --> R[Reranker<br/>scores each match]
    R --> G{Good enough?}
    G -- no --> N["I don't know"]
    G -- yes --> L[LLM writes<br/>from 4 sources]
    L --> C{Cites a source?}
    C -- yes --> A[Answer + sources]
    C -- no --> W[Answer + warning]
```

[docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) explains each step and the reason behind it.

## Run it

You need [uv](https://docs.astral.sh/uv/), Node 22+ and [Ollama](https://ollama.com).
The models take about 2.5 GB.

```bash
ollama pull llama3.2:3b          # with Ollama running

cd backend
uv sync
uv run python -m docs_chat.ingest
uv run uvicorn docs_chat.api:app
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

The first question is slow because it loads the models. After that, answers took about
2 seconds on an Apple M4.

**Use your own docs:** set `DOCS_CHAT_DOCS=/path/to/markdown` and run the ingest step again.
The threshold was chosen for the HTTPX docs, so check it with your own questions
(`DOCS_CHAT_MIN_SCORE`).

**Use another model:** set `DOCS_CHAT_MODEL`, for example `ollama:qwen3:8b`. Other LangChain
providers need their package installed. Only `llama3.2:3b` has been tested.

## Tests

```bash
cd backend && uv run pytest              # fast, no models needed
cd frontend && npm test
cd backend && uv run python ../eval/run.py   # the evaluation, needs Ollama (about 2 minutes)
```

The explainer is code too: [`video/index.html`](video/index.html), rendered with
[HyperFrames](https://github.com/heygen-com/hyperframes) (`cd video && npm run render`).

## Security alerts

GitHub lists open alerts for two dependencies, `chromadb` and `orjson`. On 28 December 2026
neither had a fixed release.

- **chromadb:** the alerts are about its HTTP server. This project never starts that server: it
  uses Chroma inside the Python process, with files on disk.
- **orjson:** installed by Chroma. I checked a normal question and the app made no calls to it.

This is a local demo. Review these alerts before putting it on a public server.

## Not included

No login, no chat memory (each question stands alone), no cloud deployment.

I first built the same idea without a framework, to understand each part:
[mini-rag](https://github.com/omarjesusperezortiz/mini-rag).

The files in `corpus/httpx` come from HTTPX and keep their
[BSD licence](corpus/HTTPX_LICENSE.txt).
