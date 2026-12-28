# Example: from logged questions to test cases

This is a test of the tool, not production data. An AI agent wrote the 19 questions, voted on the
answers and did the review by reading the HTTPX docs. No reader and no maintainer was involved.
The e-mail address in one question was made up to test the masking.

| File | What it is |
|---|---|
| `drafts.json` | output of `draft`: 13 entries from 19 logged questions |
| `reviewed.json` | the same entries with `answerable`, `facts` and `critical` filled in |
| `cases.json` | output of `export`, in the prompt-gate format |
| `before.json` | prompt-gate `run` with its current prompt |
| `shorter.json`, `shorter.md` | run and `compare` report with `experiments/shorter.txt` |
| `cite-first.json`, `cite-first.md` | run and `compare` report with `experiments/cite-first.txt` |

The prompts are in [prompt-gate](https://github.com/omarjesusperezortiz/prompt-gate). The model was
`llama3.2:3b` in Ollama. The page texts come from HTTPX
([BSD licence](../../corpus/HTTPX_LICENSE.txt)).
