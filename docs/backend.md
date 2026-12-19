# Backend completion report

Two async FastAPI replicas sit behind Nginx. SQLAlchemy binds query values and Alembic owns the schema. PostgreSQL serializes each board and keeps events. Redis carries notifications to both processes. Each process checks membership before queued delivery. Previously authorized bytes in transit may still arrive.

Open [Swagger](http://localhost:8080/docs). Register with username, email and password. Login with email and password, copy access_token into Authorize. POST /api/v1/boards with title and password. A second account sends room_code and password to /api/v1/boards/join. GET the board's state, events?after=0 or members. PATCH members/{user_id} with role editor or viewer. DELETE that path blocks rejoining. DELETE members blocks all guests. PATCH room/lock with is_locked or room/password with password. POST room/regenerate-code to rotate. POST leave to relinquish a guest grant.

Run from the root in PowerShell.

```powershell
docker compose up -d --build
docker compose ps
docker compose exec backend-1 python -m pytest -q
docker compose exec postgres psql -U postgres -c "select id,title,current_revision from boards"
docker compose exec postgres psql -U postgres -c "select board_id,revision,event_type from board_events order by board_id,revision"
docker compose exec redis redis-cli pubsub numpat
docker compose exec redis redis-cli psubscribe 'board:*:presence'
# Ctrl+C exits the listener
uv venv
uv pip install httpx websockets pytest pytest-asyncio playwright ruff
.venv/Scripts/python scripts/swagger.py
.venv/Scripts/python scripts/ws_client.py BOARD_UUID
.venv/Scripts/python scripts/failure.py
```

In three terminals sign in as different members of the same board. Compare auth.success instance fields, enter /dot or paste JSON and watch acknowledgements and revisions. Use a disposable local database for tests. Test users and history remain. The failure script assumes an otherwise idle proxy and restarts a replica and Redis.

Phase 7 run had seven passed, zero failed, zero skipped. Ruff passed. Edge Swagger registration, duplicate, login and bad password passed. The expanded Swagger run subsequently exercised all board routes in a 24-request suite. Expiration was tested in Pytest. Three simultaneous Python clients plus an isolated socket ran on a single API. A separate smoke run drove three ws_client.py subprocesses through piped terminal input. The outage script passed again after changing subscriber polling to avoid idle timeouts and using asyncio to avoid an unhandled DNS lookup error logged during an earlier Redis stop. No throughput claim.

Limitations include single PostgreSQL, Redis and proxy nodes, per-recipient SQL checks, unbounded history and snapshots, wildcard subscription on every server, transient presence, and a commit-to-publish gap repaired by client synchronization. A transactional outbox would support reliable publication retries. No exactly-once delivery. Use TLS, private service networking, gateway limits and backups before Internet exposure.
