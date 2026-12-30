# Security policy

DSH MediaForge is a local-first application. Do not expose it as an unauthenticated public multi-tenant service.

## Supported versions

Security fixes target the latest `main` / `v0.7.x` release. Older tags may not receive backports.

## Reporting a vulnerability

Please report suspected vulnerabilities through GitHub **Private vulnerability reporting** (enabled for this repository) or a **Security Advisory**, rather than publishing exploit details in a public issue.

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the repository maintainer rather than publishing exploit details in a public issue. Include:
- affected version or commit;
- deployment mode (local Python, Docker Compose, reverse proxy);
- concise reproduction steps;
- impact and any relevant logs with secrets and personal data removed.

Do not include API keys, session tokens, private article archives or personal information in reports.

## Current security boundaries

- The default Python server binds to 127.0.0.1.
- Docker Compose binds its host port to 127.0.0.1 by default and explicitly opts into the local-container bind exception. The Dockerfile does not enable that exception; a direct container run must provide MEDIAFORGE_AUTH_TOKEN for a non-loopback bind, or explicitly opt in only when its published host port is loopback-only.
- Public feed fetching rejects non-HTTP(S), localhost, private, loopback, link-local and reserved addresses. It validates every DNS answer and pins the outbound socket to a validated numeric IP; redirects are revalidated and environment proxies are disabled.
- Feed response size and timeout limits plus per-host request spacing are applied.
- AI API keys are read from environment variables and are not persisted in SQLite or returned by the status API.
- Local article imports are stored in the local SQLite database.

## Known limitations

- Docker Compose’s local-container exception assumes the host port mapping remains bound to `127.0.0.1`; changing it to a public interface requires removing `MEDIAFORGE_ALLOW_LOCAL_CONTAINER_BIND` and configuring `MEDIAFORGE_AUTH_TOKEN`. Do not copy the Compose exception into a deployment whose published port is reachable from a network.
- Loopback API requests validate Host and Origin headers to mitigate browser-based DNS rebinding. Non-loopback binds require `MEDIAFORGE_AUTH_TOKEN`; all API routes then require a Bearer token. Docker Compose has an explicit local-container exception because its published host port is pinned to `127.0.0.1`.
- The bundled browser UI does not yet provide a token-entry/session flow. Remote bearer-token access is currently intended for API clients, not a finished remote interactive web experience.
- AI provider endpoints are configured by the local operator; generated text can still contain unsupported claims.
- No social-platform publishing automation is enabled.

Use a trusted network and review the code before handling sensitive content.
