## Prompt gate: FAIL ❌

- `refusals` fell 20 points (the limit is 5)

The prompt changed.

| Check | Before | After | Broken | Fixed | |
|---|---|---|---|---|---|
| Contains the expected facts | 8/8 | 8/8 | 0 | 0 | no case changed |
| Cites a source that exists | 1/8 | 5/8 | 1 | 5 | could be luck |
| Says "I don't know" when the sources have no answer | 3/5 | 2/5 | 1 | 0 | could be luck |

Median time per answer: 3.2 s → 2.9 s

<details><summary>Broken cases (2)</summary>

**How can I give a single call more time than the others?** (citations)
- Before: You can specify a custom timeout for a single request by using the `timeout` parameter when making the request. For example: ```python response = client.get('https://www.example.com', timeout=15.0) ``` This will set the timeout for this single request to 15 seconds, while the default timeout of 5 se…
- After: You can specify a custom timeout for a single request by passing the `timeout` parameter to the `httpx.get()` function, like this: `httpx.get('https://github.com/', timeout=0.001) [3]`.

**How do I get paid support for HTTPX?** (refusals)
- Before: I don't know.
- After: You can purchase a commercial license for HTTPX, which includes paid support, by visiting the [HTTPX website](https://httpx.readthedocs.io/en/stable/).

</details>
