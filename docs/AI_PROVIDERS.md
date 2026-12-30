# AI provider configuration

MediaForge talks to any **OpenAI-compatible Chat Completions** endpoint — a model vendor, a self-hosted gateway, or your own relay/中转站. AI is optional: local outlines, local platform adaptation, checklists, calendar and diagnosis work without any AI configuration.

## Two ways to configure

### 1. In the app (recommended for beginners)

Open **设置 → AI 模型** in the workspace:

1. Pick one of the 8 presets: DeepSeek, 通义千问 DashScope, 智谱 BigModel, Moonshot Kimi, 硅基流动, OpenAI, OpenRouter, or **自定义 / 中转站**.
2. Adjust Base URL / Model / API Key if needed (a custom relay is just an OpenAI-compatible Base URL + model + key).
3. Click **测试连接** — MediaForge sends a small real request (`max_tokens=16`) to verify the address, key and model before you save. You can test an unsaved form directly.
4. Save. The key is stored atomically in `ai_settings.json` in the MediaForge data directory with file mode `0600` (owner-only). The API **never returns the key**; the UI shows only whether a key is saved and clears the input field.
5. **清除本机配置** deletes the entire local `ai_settings.json` (address, model and key). If you only want to drop the key while keeping address/model, call `PUT /api/ai/settings` with `{"clear_api_key": true}`.

Presets:

| Preset | Base URL | Default model |
|---|---|---|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 通义千问 DashScope | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| 智谱 BigModel | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| Moonshot Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| 硅基流动 | `https://api.siliconflow.cn/v1` | `Qwen/Qwen2.5-7B-Instruct` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| 自定义 / 中转站 | (your URL) | (your model) |

### 2. Environment variables (higher priority)

| Variable | Purpose |
|---|---|
| `MEDIAFORGE_AI_BASE_URL` | Provider API base URL, usually ending in `/v1` |
| `MEDIAFORGE_AI_MODEL` | Model identifier accepted by that provider |
| `MEDIAFORGE_AI_API_KEY` | User-owned provider key; optional only for trusted local endpoints |
| `MEDIAFORGE_AI_TIMEOUT` | Request timeout in seconds (default 45, clamped 5–120) |
| `MEDIAFORGE_AI_ALLOW_LOCAL_HTTP` | Explicit opt-in for loopback HTTP model servers (`1`/`true`/`yes`) |

When environment variables fully define a provider, they take precedence over the local settings file: `/api/ai/status` reports `env_locked: true`, and attempts to overwrite/clear the local key return **409** with a Chinese explanation. Remove the environment variables and restart to return to the local file settings.

See [config/ai.example.env](../config/ai.example.env). Do not put real keys in Git, browser storage, SQLite, screenshots, issue reports or logs.

## API summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/ai/status` | `configured`, `source` (`environment` / `local_settings` / `none`), `env_locked`, `presets`, `credential_storage` (`environment_only` / `local_file_0600` / `none`). When configured it also returns provider status fields such as `model`, `provider_host` and `api_key_configured`. |
| `GET` | `/api/ai/settings` | Returns `{"settings": {...}}` where settings contains `configured`, `source`, `env_locked`, `base_url`, `model`, `timeout`, `allow_local_http`, `api_key_configured`, `credential_present`, `credential_storage`, `presets`, and (for local file) `updated_at`. Never returns the key. |
| `PUT` | `/api/ai/settings` | Save `{base_url, model, api_key?, allow_local_http?, timeout?}`. Omitting `api_key` keeps the saved key; `clear_api_key: true` removes it. Returns `{"settings": ..., "notice": ...}`; 409 when environment variables lock the configuration. Presets are UI shortcuts only and are not stored as a `preset_id`. |
| `DELETE` | `/api/ai/settings` | Delete `ai_settings.json` and return `{"settings": ..., "notice": ...}` (409 when env-locked) |
| `POST` | `/api/ai/settings/test` | Test an unsaved `{base_url, model, api_key?, allow_local_http?}` payload, or the saved/environment config when the body is empty. Returns `{ok, model, provider_host, latency_ms, reply}`. |

## Security behavior

- Remote AI endpoints must use HTTPS.
- HTTP is accepted only for loopback addresses (`127.0.0.1` / `localhost`) and only when explicitly enabled (`allow_local_http` in the form or `MEDIAFORGE_AI_ALLOW_LOCAL_HTTP=true`).
- The status/settings APIs return whether a credential is present; they never return the credential.
- Provider error response bodies are not echoed to the browser because they can contain sensitive request details; 401 responses produce a clear Chinese hint mentioning the API Key.
- The adapter sends the selected research brief and creator instruction only when the user explicitly requests AI generation/analysis. Local outline and local platform adaptation send **zero** AI requests.
- Generated drafts are stored locally and are not automatically published.
- AI profile suggestions are not saved automatically; the creator must review, apply and explicitly save them.
- Local AI settings are excluded from `/api/backup` exports.

## Compatibility and limitations

Any provider exposing the expected Chat Completions request/response shape may be configured, including website relay stations. Provider-specific base URLs, model names, authentication and rate limits are controlled by the user. Non-compatible proprietary APIs require separate adapters and tests.

For local model servers, use a loopback URL and explicitly enable local HTTP. Do not expose an unauthenticated local model endpoint to a public network.

The model receives a source-grounded brief and is instructed not to invent claims. That instruction is not a guarantee. Review every factual statement, open the original source links, and check numbers, quotes, dates and counter-evidence before publishing.