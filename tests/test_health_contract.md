# MVP smoke test

Run from repository root:

```bash
python -m mediaforge
```

In another terminal:

```bash
curl http://127.0.0.1:8765/api/health
curl -I http://127.0.0.1:8765/
```

Expected health JSON includes `ok: true`, `name: DSH MediaForge`, and `stage: mvp-foundation`.

This is a manual smoke-test contract, not a claim that automated CI tests already exist.
