# docs-chat

**Ask your docs a question. Get an answer you can check, or an honest "I don't know".**

[![Animated explainer: an invented answer, how docs-chat finds and checks sources, and the test results](docs/video.gif)](docs/video.mp4)

<sub>40-second explainer, no sound. Click it for the Full HD version.</sub>

Ask a small language model how to parse HTML with HTTPX and it will tell you to call
`response.html()`. It sounds right. It comes with a code example. **That method does not exist.**

That is the real problem with chatting with documentation: a wrong answer looks exactly
like a right one. docs-chat is built around that problem:

- **Every citation opens.** Click `[1]` and read the exact section the model was given.
- **Weak match, one question first.** If the best section scores low, the model must first say
  whether the sources contain the answer. If not, the reader gets "I don't know".
- **No citation, visible warning.** The invented `response.html()` above is a real answer from
  this project. It cited nothing, so the UI flags it.
- **The gaps become a to-do list.** Every unanswered question is counted, so the docs team can
  see what to write next.
- **Measured, not assumed.** 100 questions, and the failures are listed below too.

It runs on your machine, with no API key: LangChain, FastAPI, Chroma, Ollama and React.

## The real app

![Asking two questions: one is answered with a source, the other is refused](docs/demo.gif)

## Put it on any website

One script tag. The widget lives in a shadow root, so the website's CSS cannot break it.

```html
<script src="https://your-server/ask-ai.js" data-title="Ask the docs"
        data-examples="How do I start?|Is it free?" defer></script>
```

![The widget open on a page with very different styles](docs/widget.png)

List the websites that may use it in `DOCS_CHAT_ORIGINS`, separated by commas.

## See what the docs are missing

`/insights.html` shows the questions that got no answer, the answers readers voted down, and the
time until the first word appears.

![Insights page: totals, unanswered questions and unhelpful answers](docs/insights.png)

## Turn those questions into tests

A question that went wrong is a good test case. Two commands turn the question log into cases for
[prompt-gate](https://github.com/omarjesusperezortiz/prompt-gate), which checks if a new prompt
makes the answers worse. A person works in the middle.

```bash
cd backend
uv run python -m docs_chat.cases draft --out drafts.json
# open drafts.json: fill in `answerable` and `facts`, and remove personal data
uv run python -m docs_chat.cases export drafts.json --out cases.json
```

`draft` picks questions that were voted down, refused, answered without a citation or asked more
than once. It says why, and shows the answer and the sources. It does not guess the right answer.
Entries you do not touch are left out of the export.

**A real example.** Asked "How do I switch off HTTP/1.1 and use only HTTP/2?", the app explained how
to turn HTTP/2 on. That does not switch HTTP/1.1 off. HTTPX has an option for it (`http1=False`),
but no source mentions it, so `export` refused that fact. The right reply from these docs is "I don't
know", and that is now the test.

**One test run.** 19 questions gave 13 cases: 8 with an answer in the sources and 5 without. An AI
agent wrote the questions and did the review, so this shows that the steps work, not what readers ask.

| Prompt in prompt-gate | Expected facts | Cites a source | Says "I don't know" | Gate |
|---|---|---|---|---|
| Current | 8 of 8 | 1 of 8 | 3 of 5 | |
| `shorter.txt` | 7 of 8 | 1 of 8 | 0 of 5 | FAIL |
| `cite-first.txt` | 8 of 8 | 5 of 8 | 2 of 5 | FAIL |

With this few cases every difference could be luck, and the report says so. All files are in
[`eval/cases-from-logs`](eval/cases-from-logs).

**Limits**

- The log keeps questions and answers as they are. Drafts hide e-mail addresses and long tokens with
  a digit, but not names, phone numbers or addresses. A person must check before sharing a draft.
- Only exact repeats are grouped. The same question in other words gives two drafts.
- The cases test the answer prompt with the saved sources. They do not test the search or the
  yes/no check that runs before the answer.
- The facts are words to look for. An answer can contain them and still be wrong.
- Questions logged before this feature have no saved sources, so they are skipped.

## Does it work?

Tested on the real [HTTPX](https://github.com/encode/httpx) documentation (22 files, 231 chunks).

**Answering** (44 new questions, Llama 3.2 3B running locally)

| | First version: score only | Now: score + check |
|---|---|---|
| Has an answer: contains the expected facts | 24 of 28 | **26 of 28** |
| Has an answer: wrongly refused | 4 of 28 | **1 of 28** |
| No answer in the docs: correctly refused | **16 of 16** | 15 of 16 |
| First word appears after (median, busy Apple M4) | **1.4 s** | 1.9 s |

**Finding the right section** (54 questions, two test sets)

| Search | Right section first | Right section in top 4 |
|---|---|---|
| Vector only | 81% | 93% |
| Keyword only (BM25) | 65% | 85% |
| Both, merged | 76% | 96% |
| **Both, merged, then reranked** | **91%** | **98%** |

**What goes wrong**

- **The word check is too kind.** Read by hand, 3 of the 26 "correct" answers are wrong: two
  invent code (`httpx.SSE()`, `trustme.generate_ca_bundle()`), and one says an async client
  closes itself.
- **It often forgets to cite.** Only 12 of its 27 answers to these questions had a citation, so
  the warning appears more than it should. A bigger model or a better prompt is the next step.
- **The check can be fooled.** It let one question through that the docs do not answer
  (following `robots.txt`), and the model invented a `robots` parameter.
- **The reranker helped less the second time.** On the first test set it moved "right section
  first" from 73% to 96%. On the second, vector search alone got 89% and the full pipeline 86%.
  The table above joins both.
- **It is a small test** on one set of docs. One question moves a result by about 4 points.

The threshold was chosen on 56 other questions. The 44 test questions were written before trying
the change and nothing was adjusted after seeing the results. Every answer is in
[`eval/results.json`](eval/results.json).

## Saved answers: why only exact repeats

A semantic cache gives a saved answer when a new question *means* the same as an old one. It is fast,
and it can be wrong in a way that is hard to see. This is a real example from the test below:

> **How do I remove the default timeout in HTTPX?**
> The default timeout in HTTPX is 5 seconds. [1]

The saved answer belongs to "What is the default timeout in HTTPX?". It has a source, so nothing
looks wrong. Without the cache, the app gave the right answer: `timeout=None`.

I compared six ways to decide if two questions are the same, on 52 new pairs of questions. In 22
pairs one answer is right for both. In 30 pairs it is not (on/off, sync/async, PUT/DELETE).

| Give the saved answer if the questions... | Correct hits (of 22) | Missed (of 22) | **Wrong hits (of 30)** |
|---|---|---|---|
| **are the same text, ignoring case, spaces and the final "?"** | 0 | 22 | **0** |
| are similar (0.99 or more) | 0 | 22 | **0** |
| are similar (0.99) and find the same best source | 0 | 22 | **0** |
| are similar (0.78) and have the same important words | 8 | 14 | **8** |
| are similar (0.70) and the model says one answer fits both | 2 | 20 | **0** |
| are similar (0.70), same important words, and the model agrees | 0 | 22 | **0** |

Each number in brackets is the lowest similarity with no wrong hit on 36 other pairs.

**Similarity alone does not work here.** The median similarity is 0.87 in both groups. "Turn SSL
verification off" and "turn SSL verification on" score 0.94, as high as the best of the 22 good pairs.
With a limit of 0.85, similarity alone gives 12 correct hits and 16 wrong ones.

**The word check looked safe and was not.** It had 0 wrong hits on the 36 pairs used to build it, and
8 on the new ones. A list only catches the opposites that somebody thought of.

So the app only reuses answers for **exact repeats**. The table shows 0 hits for that because every
pair uses different words. The semantic mode (the word check) is there to try, and it is off.

**In the real app** (46 made-up questions, with repeats on purpose)

| | Off | **Exact (default)** | Semantic |
|---|---|---|---|
| Model calls | 49 | **41** | 31 |
| Saved answers given | 0 | **8** | 17 |
| Of those, for another question | 0 | **0** | 3 |
| First word, saved answer (median) | | **1 ms** | 23 ms |
| First word, new answer (median) | 1.2 s | **1.3 s** | 1.4 s |

Set `DOCS_CHAT_CACHE` to `off`, `exact` or `semantic`. A vote down removes the saved answer. New docs,
another model or another prompt make old answers invalid.

**Limits**

- An AI agent wrote the pairs, the word list and the questions. The number of hits says nothing about
  real readers.
- Each pair was tested alone. A full cache has more saved questions, so more chances to be wrong.
- The model check used one prompt and the same small model. A bigger model may do better.
- Only answers with a source are saved. The model often forgets to cite, so 4 of the 12 exact repeats in the
  46 questions still needed the model.
- A wrong answer from the model is also repeated, until somebody votes it down. The model may then
  write the same answer again.
- The cache keeps the 500 newest answers. They stay on disk, like the question log.
- The first question after a restart still waits for the models to load, even if its answer is saved.
- If you download a new version of a model with the same name, delete `.data/answers.db`.

The pairs and every result are in [`eval/cache_pairs_results.json`](eval/cache_pairs_results.json) and
[`eval/cache_stream_results.json`](eval/cache_stream_results.json). The evaluation in "Does it work?"
does not use the cache.

## How it works

```mermaid
flowchart TD
    Q[Question] --> V[Vector search<br/>same meaning]
    Q --> K[Keyword search<br/>exact names]
    V --> M[Merge]
    K --> M
    M --> R[Reranker<br/>scores each match]
    R --> G{Strong match?}
    G -- yes --> L
    G -- no --> K2{"Ask the model:<br/>do the sources answer it?"}
    K2 -- no --> N["I don't know"]
    K2 -- yes --> L[LLM writes<br/>from 4 sources]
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

Or build it once with `npm run build`, and the Python server gives out everything on
http://localhost:8000: the chat, `/insights.html`, `/widget-demo.html` and `/ask-ai.js`.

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
cd backend && uv run python ../eval/run.py   # the evaluation, needs Ollama (a few minutes)
cd backend && uv run python ../eval/cache_pairs.py    # wrong hits of each cache rule
cd backend && uv run python ../eval/cache_stream.py   # the app with the cache off and on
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

No chat memory (each question stands alone) and no cloud deployment. There is also **no login**:
anyone who can reach the server can read `/api/insights`, which contains what readers typed.
Protect that route before putting this online. The log file also keeps the full answers and their
sources, and nothing deletes old rows.

I first built the same idea without a framework, to understand each part:
[mini-rag](https://github.com/omarjesusperezortiz/mini-rag).

The files in `corpus/httpx` come from HTTPX and keep their
[BSD licence](corpus/HTTPX_LICENSE.txt).
