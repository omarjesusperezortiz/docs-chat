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

On the first test set this moved "right section first" from 77% to 96%. On the second one, from 75%
to 86%, and there plain vector search did slightly better (89%). Small tests move a lot.

## 4. Decide whether to answer (`chat.py`)

A score of 0.95 or more means a strong match, and the model answers directly. Below that, we first
ask the model one small question: *do these sources contain the answer, yes or no?* Only a "yes"
continues.

The first version had no second question: a low score was a refusal. That refused good questions
that use other words. "Why am I getting a 301?" scored 0.00 against the section about redirects,
because the section never says "301". I tried two bigger rerankers first, and they made the same
mistakes. Asking the model fixed most of them, for about half a second more.

`eval/run.py` chose the threshold on 56 `dev` questions. The 44 `test` questions were kept apart:
choosing a value and measuring it on the same questions makes the result look better than it is.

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
{"type": "done", "status": "answered", "cited": [1], "id": 42}
```

In the frontend, `api.ts` reads those lines. Network chunks can end in the middle of a line, or
even of a character, so it keeps the unfinished part until the rest arrives. `useChat.ts` applies
each event to the current answer and `Answer.tsx` draws it.

## 7. Remember what was asked

`log.py` saves each question in SQLite with its result, the answer, the sources, the time until the
first word, and later the vote. The `id` in the `done` event is what the browser sends back to vote. If the reader leaves
halfway, the question is saved as `stopped`.

The insights page groups the unanswered questions. "How do I X?" and "how do i x" count as one, but
two different ways of asking the same thing do not.

The sources in the log are the exact text the model was shown. `chat.py` sends them in a separate
`retrieved` event, also when the question is refused before the answer. `api.py` keeps that event for
the log and never sends it to the browser. The insights page does not get answers or sources either.
The median time on that page includes saved answers (step 10), because that is what readers see.

An older database has no columns for this. `QuestionLog` looks at the columns when it opens the
file and adds the missing ones. Old rows stay, with empty values.

## 8. From a logged question to a test case (`cases.py`)

`draft` groups the finished questions and keeps a group if it was voted down, refused, answered
without a citation or asked more than once. If a question was asked several times, the draft shows a
voted down answer first. The id is a hash of the question, so it stays the same when the log grows.

A person then sets `answerable` and `facts`. `export` checks the work and writes nothing if one
entry is wrong. A fact must appear in the saved sources. prompt-gate shows the model only those
sources, so any other fact would ask for outside knowledge, which the prompt forbids. If the search
found the wrong pages, the honest value is `answerable: false`: with these sources, the right reply is
"I don't know".

Neither command replaces a file, because that file may hold a person's review.

## 9. The widget

`widget-entry.tsx` is the same React chat, built as one plain script. It creates a **shadow root**, a
part of the page with its own CSS, so the website and the widget cannot break each other's styles.
Browsers block calls to other websites by default, so the server lists who may call it (CORS).

## 10. Reuse a saved answer (`cache.py`)

`CachedChat` has the same `stream` method as `DocsChat`, so `api.py` does not know which one it has. It
looks for a saved answer first. If there is none, it calls the real service, passes the events on, and
saves them if the final status is `answered`. Refused, uncited, failed and stopped answers are not saved.

**On a hit** the browser gets the same events as the first time. The `retrieved` event also says which
question the answer came from. `api.py` writes that in the `cached_from` column of the log, so a person
can look for wrong hits. `cases.py` skips a row if the answer came from a different question, because
its sources were found for that other question.

**When is a saved answer old?** Each row has a fingerprint: a hash of the docs, the model name, the
prompts and the search settings. If one of them changes, the fingerprint changes and the old rows do not
match any more. Nobody has to remember to empty the cache. The app reads the docs when it starts, so
restart it after a new ingest.

A bug here only appeared when the real app was restarted: nothing matched. Chroma returns the metadata
keys in a different order each time, so the hash was different. The fix is `sort_keys=True`.

**Threads.** Requests run in different threads. The cache opens one SQLite connection per call, like the
question log, and SQLite does the locking. If two readers ask the same new question at the same time, the
model runs twice and the second answer replaces the first. That is wasteful, but not wrong.

**Semantic mode** also accepts a similar question. An embedding turns a text into a list of numbers, and
similar texts get similar numbers. `same_details` then compares the words that change an answer:
negations, options such as connect/read, names and numbers. It is off by default, because half of its
hits on the test pairs were wrong (8 of 16).

## Questions to expect in an interview

- **Why LangChain?** For the parts where it saves work: one interface for any chat model, and
  the Chroma and embeddings integrations. The search logic is plain Python, because that is
  the part I need to understand and test.
- **Why not only vector search?** Over 54 questions the full pipeline puts the right section first
  91% of the time, against 81%. On one of the two test sets vector search alone was slightly better,
  so I would measure again on other docs.
- **How do the tests run without models?** `DocsChat` and `HybridRetriever` receive the model
  and the database as arguments, so tests pass small fakes. It is dependency injection, as in
  NestJS or Spring.
- **What is the weakest part?** The small model. It forgets to cite in about half of its answers and
  sometimes invents code. The checks catch a missing citation, not a wrong sentence.
- **What would you do next?** Test prompt changes with an automatic comparison, so an improvement in
  citations cannot quietly break something else.
- **Why not use the logged answer as the expected answer?** Because the model wrote it, and it may be
  wrong. The test would then protect the mistake. In the example run, the answer about switching off
  HTTP/1.1 looked fine and did not answer the question.
- **How do you handle personal data in the log?** Only a little. Drafts hide e-mail addresses and
  long tokens with two regular expressions. Names pass through, and the log itself is not masked. For
  real readers I would add a time limit for old rows and a login on the insights page.
- **Why is the semantic cache off by default?** Because of the measurements. "Turn it on" and "turn it
  off" can be closer for the embedding model than two good ways to ask the same thing. The word check
  had no wrong hits on the pairs it was built with, and 8 on 30 new ones. A wrong hit has a source and
  looks right, so I prefer to run the model again.
- **What would make a semantic cache safe?** Something better than similarity to compare the meaning. The
  small model as a judge had no wrong hits, but accepted only 2 of 22 good pairs. I would try a bigger
  judge, with new test pairs, because I have already seen the results of these.
- **What does the cache save?** Time and model calls. The model runs on the same machine, so there is no
  bill to make smaller.
- **What if there were a million chunks?** BM25 lives in memory and is rebuilt at start. I would
  move it to a search engine that does keyword and vector search together.
