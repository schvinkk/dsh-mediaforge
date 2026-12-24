# AI provider configuration

MediaForge uses an OpenAI-compatible Chat Completions interface for its first AI writing adapter. This is an interoperability layer, not a claim that every model provider implements identical behavior.

## Environment variables

| Variable | Purpose |
|---|---|
| MEDIAFORGE_AI_BASE_URL | Provider API base URL, usually ending in /v1 |
| MEDIAFORGE_AI_MODEL | Model identifier accepted by that provider |
| MEDIAFORGE_AI_API_KEY | User-owned provider key; optional only for trusted local endpoints |
| MEDIAFORGE_AI_TIMEOUT | Request timeout in seconds (default 45) |
| MEDIAFORGE_AI_ALLOW_LOCAL_HTTP | Explicit opt-in for loopback HTTP model servers |

See [config/ai.example.env](../config/ai.example.env). Configure these variables in the environment that starts MediaForge. Do not put real keys in Git, browser storage, SQLite, screenshots, issue reports or logs.

## Security behavior

- Remote AI endpoints must use HTTPS.
- HTTP is accepted only for loopback addresses and only when MEDIAFORGE_AI_ALLOW_LOCAL_HTTP=true.
- The status API returns whether a credential is present; it never returns the credential.
- Provider error response bodies are not echoed to the browser because they can contain sensitive request details.
- The current adapter sends the selected research brief and creator instruction only when the user explicitly requests draft generation. The optional profile-analysis action sends up to 10 recently imported article excerpts (up to 5,000 characters each) only after the user clicks the analysis button.
- Generated drafts are stored locally and are not automatically published.\n- AI profile suggestions are not saved automatically; the creator must review, apply and explicitly save them.

## Compatibility

Any provider exposing the expected Chat Completions request/response shape may be configured. Provider-specific base URLs, model names, authentication and rate limits are controlled by the user. This initial adapter does not claim native support for proprietary non-compatible APIs; those require separate adapters and tests.

For local model servers, use a loopback URL and explicitly enable local HTTP. Do not expose an unauthenticated local model endpoint to a public network.

## Output limitations

The model receives a source-grounded brief and is instructed not to invent claims. That instruction is not a guarantee. Review every factual statement, open the original source links, and check numbers, quotes, dates and counter-evidence before publishing.
