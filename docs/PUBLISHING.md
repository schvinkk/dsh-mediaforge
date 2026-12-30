# Publishing DSH MediaForge

This document describes the package and GitHub Release process. A release is not considered published merely because code was pushed to `main`.

## Release pipeline

The package version is maintained in both `pyproject.toml` and `mediaforge/__init__.py`. They must match the semantic Git tag, without the leading `v`.

For the current release candidate:

- Python distribution: `dsh-mediaforge==0.6.0`
- Git tag: `v0.6.0`
- PyPI project: `dsh-mediaforge`
- PyPI workflow: `.github/workflows/release.yml`
- GitHub Actions environment: `pypi`

Pushing a version tag starts `.github/workflows/release.yml`. The workflow checks the tag/version match, installs the tagged project, runs the full unit-test suite, validates JavaScript syntax and packaged web assets, builds the wheel and source distribution, and checks package metadata with Twine. It also packages the platform-agnostic Universal Skill separately.

After the build job succeeds, two independent jobs run:

1. **PyPI publishing** downloads only `dist/python/` and publishes it using PyPI Trusted Publishing (GitHub OIDC). No long-lived PyPI API token is stored in repository secrets.
2. **GitHub Release** downloads the same build artifact and attaches the wheel, source archive and Universal Skill ZIP to the versioned GitHub Release.

If PyPI trust has not been configured, the PyPI job will fail; the GitHub Release job is independent and can still complete. Do not describe the package as available from PyPI until the PyPI project page shows the version and files.

## One-time PyPI Trusted Publisher setup

This step requires access to the PyPI account that will own the package.

1. Create or reserve the PyPI project named `dsh-mediaforge` using PyPI's pending Trusted Publisher flow.
2. Add a **GitHub Actions** Trusted Publisher with these exact values:

   | Field | Value |
   |---|---|
   | Owner | `schvinkk` |
   | Repository | `dsh-mediaforge` |
   | Workflow filename | `release.yml` |
   | Environment | `pypi` |

3. In GitHub, open **Settings → Environments** for this repository and create an environment named `pypi`. Add deployment protection or required reviewers if desired. The name must match the environment registered with PyPI.
4. Do not add `PYPI_TOKEN`; the workflow uses OIDC with `id-token: write`.

Official references: [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/), [PyPI publisher setup](https://docs.pypi.org/trusted-publishers/adding-a-publisher/), and [PyPA's GitHub Actions publishing guide](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/).

## Creating version 0.6.0

> `v0.4.0`、`v0.4.1`、`v0.4.3`、`v0.5.0`、`v0.5.1` 已创建 GitHub Release；PyPI 尚未发布成功（需要在 PyPI 侧一次性配置 Trusted Publisher）。

Do not reuse a version that has already been uploaded to PyPI. First merge all release-ready changes to `main` and confirm the normal CI workflow is green. Then create and push the tag from the exact commit intended for release:

```bash
git checkout main
git pull --ff-only
git tag -a v0.6.0 -m "DSH MediaForge 0.6.0"
git push origin v0.6.0
```

The tag must point to a commit where both package version declarations are `0.6.0`. The workflow will reject a mismatch. The same workflow can also be run manually with an already-existing semantic tag under **Actions → Release Packages → Run workflow**.

After the workflow completes, verify all three outcomes independently:

- PyPI: `https://pypi.org/project/dsh-mediaforge/0.6.0/`
- GitHub Releases: `https://github.com/schvinkk/dsh-mediaforge/releases/tag/v0.6.0`
- GitHub Actions: the build, PyPI publishing and GitHub Release jobs all completed successfully.

Users can then install the published package with:

```bash
python -m pip install --upgrade dsh-mediaforge
mediaforge
```

Optional MCP tools:

```bash
python -m pip install --upgrade "dsh-mediaforge[mcp]"
mediaforge-mcp
```

## What gets released

| Asset | Purpose |
|---|---|
| `dsh_mediaforge-0.6.0-py3-none-any.whl` | Installable Python wheel, including bundled Web assets |
| `dsh_mediaforge-0.6.0.tar.gz` | Source distribution |
| `dsh-mediaforge-skill.zip` | Portable Universal Skill, adapters README, credits and license |

The Skill ZIP is a GitHub Release asset only; it is deliberately excluded from the PyPI upload directory.

## Website integration is a separate deployment

The static website module is maintained in `schvinkk/xiaokai-useful-box`. Its GitHub Pages deployment follows pushes to `main`; its Cloudflare Worker deployment is a separate step documented in that website repository's README. The MediaForge application itself still needs a secured, persistent backend host before a public online-workspace link should be enabled.

The current MediaForge service is local-first and single-user. Do not expose its administrative UI or API to the public Internet until authentication, per-user data isolation, authorization, persistent encrypted secret storage, backups and deployment monitoring have been implemented and reviewed.
