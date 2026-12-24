# Security policy

DSH MediaForge is an early-development local-first application. Do not expose it as an unauthenticated public multi-tenant service.

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the repository maintainer rather than publishing exploit details in a public issue. Include:
- affected version or commit;
- deployment mode (local Python, Docker Compose, reverse proxy);
- concise reproduction steps;
- impact and any relevant logs with secrets and personal data removed.

Do not include API keys, session tokens, private article archives or personal information in reports.

## Current security boundaries

- The default Python server binds to 127.0.0.1.
- Docker Compose binds its host port to 127.0.0.1 by default.
- Public feed fetching rejects non-HTTP(S), localhost, private, loopback, link-local and reserved addresses; redirects are revalidated.
- Feed response size and timeout limits plus per-host request spacing are applied.
- AI API keys are read from environment variables and are not persisted in SQLite or returned by the status API.
- Local article imports are stored in the local SQLite database.

## Known limitations

- DNS validation and the subsequent HTTP connection are separate operations; DNS rebinding and other production-grade network isolation risks remain.
- The local HTTP server has no user authentication or tenant isolation.
- AI provider endpoints are configured by the local operator; generated text can still contain unsupported claims.
- No social-platform publishing automation is enabled.

Use a trusted network and review the code before handling sensitive content.
