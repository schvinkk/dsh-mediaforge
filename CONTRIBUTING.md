# Contributing

Thank you for helping improve DSH MediaForge. The project is in active early development; please open an issue or discussion before investing in a large change.

## Development setup

- Python 3.10 or newer
- Node.js for JavaScript syntax checks
- Docker (optional, for container validation)

Run the following from the repository root:

- python -m unittest discover -v
- node --check web/app.js
- node --check mediaforge/web/app.js
- python -m pip wheel . --no-deps -w dist

The tests use local fixtures and mock HTTP servers. They must not depend on live social-platform scraping or private accounts.

## Pull request expectations

1. Describe the user workflow and problem being solved.
2. Include automated tests for behavior and failure cases.
3. Update README, API docs and roadmap status when behavior changes.
4. Keep API keys and personal article content out of logs, test fixtures and commits.
5. Do not claim an integration works until its actual contract has been tested.
6. Keep the standalone core independent of DSH and any single AI provider.

## Third-party code and data

Before adding code, assets, datasets, prompts or dependencies from another project:
- identify the exact upstream repository and author/maintainer;
- verify the license at the exact version or commit being used;
- review redistribution and network-use obligations;
- record the exact material, modifications and attribution in CREDITS.md;
- do not copy code from archived mirrors or sources with incompatible terms.

Architecture inspiration is not the same as code reuse. Be explicit about which one applies.

## Security-sensitive changes

Changes to URL fetching, authentication, file import, AI credentials or publishing require tests for abuse cases and a clear statement of remaining limitations. Do not weaken SSRF protections or bypass platform access controls to make a demo work.
