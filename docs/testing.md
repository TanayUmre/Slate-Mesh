# Reproduce the tests

Use a local disposable stack. Tests register random accounts and create real boards. They leave records in the local volume. Run the scripts sequentially. Close unrelated sockets first so the least-connections demonstration starts balanced.

```powershell
docker compose build
docker compose up -d
docker compose exec nginx nginx -t
docker compose exec backend-1 python -m pytest -q
docker compose run --rm --no-deps -T -v "${PWD}/scripts:/lab:ro" backend-1 python /lab/cli_smoke.py
```

The smoke script opens three ws_client.py subprocesses against backend-1 and pipes generated credentials through stdin. Python may warn about terminal echo in the noninteractive container. Each client sends /dot in turn and all three must apply each revision.

On Windows with Edge and uv, set up a test environment once if .venv is absent.

```powershell
uv venv
uv pip install ruff pytest pytest-asyncio websockets httpx playwright
.venv/Scripts/ruff check backend scripts
.venv/Scripts/python scripts/swagger.py
.venv/Scripts/python scripts/failure.py
.venv/Scripts/python scripts/browser.py
# Run with the SQLite launcher on port 8090, or set $env:API to http://localhost:8080
.venv/Scripts/python scripts/editor.py
cd frontend
npm ci
npm run lint
npm test
npm run build
```

The Swagger UI uses CDN assets and the script attaches the login bearer token only to local API routes. Browser scripts launch fresh Edge contexts. The failure and browser scripts temporarily stop services using Compose. They attempt to restore them in finally blocks. Run docker compose up -d after an interrupted test.

| Check | Observed locally |
|---|---|
| FastAPI integration | 10 passed on PostgreSQL. SQLite passed 9 with the replica case deselected |
| Swagger UI | 24 matching HTTP statuses covering auth and all board routes |
| Three CLI processes on one replica | All applied revisions 1, 2, 3 |
| Vitest | 5 passed covering event ordering, duplicates and eraser geometry |
| Browser | Four accounts, three simultaneous artists, two distinct API instance labels, one conflict, refresh, viewer change, removal, room lock, full-board and selected-object PNG/JPEG/PDF downloads, isolation |
| Recovery | Redis stopped during write, SQL replay succeeded, subscriber resumed, one API stopped and client recovered on peer |
| Tooling | Ruff, ESLint, TypeScript, production build, Compose and nginx -t passed |

Mobile verification covered a 390 × 844 viewport, not a physical touch device. The browser connectivity check toggles offline mode then reloads. The API stop separately tests automatic socket reconnection. Browser viewer controls and server rejection were tested in separate checks. Token expiration uses a deliberately expired test JWT in Pytest. No cloud, sustained load or browser matrix results are claimed.
