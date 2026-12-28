# How it works

Follow one question through the code: *"Which env var disables the proxy for some hosts?"*

## 1. Before any question: build the index

`chunking.py` cuts each markdown file at its headings. A chunk remembers its file and its
section path (`Environment Variables > Proxies > NO_PROXY`), which later becomes the citation.
Sections over 1200 characters are cut again.

LangChain has a splitter for this (`MarkdownHeaderTextSplitter`), but it removes the
indentation inside code blocks. That breaks Python examples, so the heading split is our own
30 lines. A test covers it.

`setup.py` turns each chunk into a vector and stores it in Chroma, a local vector database.

## 2. Search twice (`retrieval.py`)

| | Good at | Bad at |
|---|---|---|
| Vector search | "skip certificate checks" finds "disable SSL verification" | exact names |
| Keyword search (BM25) | `NO_PROXY`, `trust_env` | different words, same meaning |

The two give scores on different scales, so we do not add them up. **Reciprocal rank fusion**
uses only the position: each list gives a chunk `1 / (60 + position)` points. Chunks found by
both searches rise to the top.

## 3. Rerank

The searches are fast because the chunks were processed before the question existed. The
reranker is a slower model that reads the question and one chunk **together**, and scores the
pair from 0 to 1. It is too slow for every chunk, but fine for the best 20.

In the evaluation this moved "right section first" from 77% to 96%.

## 4. Decide whether to answer (`chat.py`)

If the best score is under 0.63, the answer is "I don't know" and the model is never called.
It cannot invent an answer it was never asked for.

`eval/run.py` chose 0.63 using 16 `dev` questions. The 40 `test` questions were kept apart:
choosing a threshold and measuring it on the same questions would make the result look better
than it is.

## 5. Write the answer

The four best chunks go to the model, numbered, with three rules: use only these sources, cite
them as `[1]`, and say "I don't know" if they do not help.

A prompt is a request, not a guarantee. So the code checks the result:

- citations to sources that do not exist are ignored
- `items[1]` inside code is not counted as a citation
- an answer with no citation gets the status `uncited`, and the UI shows a warning

This proves that a source was cited, **not** that the source supports the sentence. That
would need a second check.

## 6. Stream it to the browser

`api.py` sends one JSON object per line:

```json
{"type": "sources", "sources": [{"id": 1, "file": "environment_variables.md"}]}
{"type": "token", "text": "Use "}
{"type": "token", "text": "`NO_PROXY` [1]."}
{"type": "done", "status": "answered", "cited": [1]}
```

In the frontend, `api.ts` reads those lines. Network chunks can end in the middle of a line, or
even of a character, so it keeps the unfinished part until the rest arrives. `App.tsx` applies
each event to the current answer and `Answer.tsx` draws it.

## Questions to expect in an interview

- **Why LangChain?** For the parts where it saves work: one interface for any chat model, and
  the Chroma and embeddings integrations. The search logic is plain Python, because that is
  the part I need to understand and test.
- **Why not only vector search?** Measured: 73% right section first, against 96% for the full
  pipeline.
- **How do the tests run without models?** `DocsChat` and `HybridRetriever` receive the model
  and the database as arguments, so tests pass small fakes. It is dependency injection, as in
  NestJS or Spring.
- **What is the weakest part?** The threshold. It wrongly refused 5 of 26 questions, and in
  all 5 the right section had been found.
- **What would you do next?** Use more `dev` questions to choose the threshold, try a stronger
  reranker, and check that each cited source really supports the sentence.
- **What if there were a million chunks?** BM25 lives in memory and is rebuilt at start. I would
  move it to a search engine that does keyword and vector search together.
