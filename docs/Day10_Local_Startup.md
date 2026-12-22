# Day 10.4 — Local startup

One command starts the API and the web app. The warehouse stays on the existing Render connection. The scheduler is separate.

Prerequisites:

- `pipelines/ingestion/.db_env` with the Render `External Database URL` (gitignored)
- `frontend/.env.local` copied from `frontend/.env.example` (gitignored)
- `python3 -m pip install -r backend/requirements.txt`
- `cd frontend && npm install`

```bash
./scripts/start_local.sh
```

The API listens on http://127.0.0.1:8001. The web app listens on http://127.0.0.1:3001. Ctrl+C stops both.

```bash
./scripts/start_local.sh --check
```

`--check` confirms the env files, token, and local tools without starting either process.

Release batches with `./orchestration/run_demo_path.sh` or `./orchestration/run_schedule.sh`. Those commands are not part of startup.
