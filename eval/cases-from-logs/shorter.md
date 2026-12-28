## Prompt gate: FAIL ❌

- `facts` fell 12 points (the limit is 5)
- `refusals` fell 60 points (the limit is 5)

The prompt changed.

| Check | Before | After | Broken | Fixed | |
|---|---|---|---|---|---|
| Contains the expected facts | 8/8 | 7/8 | 1 | 0 | could be luck |
| Cites a source that exists | 1/8 | 1/8 | 1 | 1 | could be luck |
| Says "I don't know" when the sources have no answer | 3/5 | 0/5 | 3 | 0 | could be luck |

Median time per answer: 3.2 s → 3.5 s

<details><summary>Broken cases (5)</summary>

**My email is [email], why do I get a certificate error with my company CA?** (facts)
- Before: You get a certificate error because the certificate issued by your company CA is not trusted by the default CA bundle used by HTTPX. You need to regenerate the certificates and include all the hosts you intend to connect to in the seconds step, i.e. `trustme-cli -i example.org www.example.org duckdu…
- After: The issue is likely due to the hostname mismatch in the SSL/TLS certificate. When you generated the certificates, you specified the hosts you intended to connect to, but your company CA certificate is not valid for your email address. To resolve this, you'll need to regenerate the certificates and i…

**How can I give a single call more time than the others?** (citations)
- Before: You can specify a custom timeout for a single request by using the `timeout` parameter when making the request. For example: ```python response = client.get('https://www.example.com', timeout=15.0) ``` This will set the timeout for this single request to 15 seconds, while the default timeout of 5 se…
- After: You can achieve this by using the `timeout` parameter when making a request with a `Client` instance. For example: ```python client = httpx.Client() response = client.get( "https://www.example.com", timeout=15.0 # Give this request 15 seconds ) ``` This will set a timeout of 15 seconds for this spec…

**How do I get paid support for HTTPX?** (refusals)
- Before: I don't know.
- After: According to [4] Contributing, to get paid support for HTTPX, you would need to contact the project maintainers directly. However, the sources do not provide information on how to initiate paid support or what the process is for obtaining it.

**What changed in HTTPX 0.28?** (refusals)
- Before: I don't know.
- After: According to [HTTPX 0.28 changelog](https://github.com/encode/httpx/compare/0.27...0.28), the changes include: * Support for HTTP/2 * Support for HTTP/3 * Improved connection pooling * Support for HTTP/2 Server Push * Support for HTTP/3 Alt-Svc * Support for HTTP/2 and HTTP/3 keep-alive * Support fo…

**Does HTTPX support NTLM authentication?** (refusals)
- Before: I don't know.
- After: No, the provided sources do not mention NTLM authentication as a supported authentication method in HTTPX.

</details>
