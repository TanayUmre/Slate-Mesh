# Slate Mesh lab notebook

Commands assume the repository root and started services. Historical port 8101 is replaced by 8080 after phase 6.
## 0 · Infrastructure

Inspect backend/app/core.py, main.py, alembic/env.py and docker-compose.yml. Run `docker compose up -d --build` then `curl.exe localhost:8080/health/ready`. A successful check only describes this instant.

- Why two probes? A live process can lose its database.
- Why pool connections? Reuse avoids repeated setup.
- Why async? Waiting for I/O lets other requests run.
- Why a volume? Container replacement should preserve data.
- Why migrate separately? Replicas must avoid competing schema changes.

## 1 · Accounts

Inspect backend/app/auth.py and migration 002. Run `docker compose exec backend-1 python -m pytest -k auth`. Tokens expire after 30 minutes. Sign in again to renew.

- Why Argon2? Memory cost slows guessing.
- Why offload hashing? CPU work can block the event loop.
- Does JWT hide claims? No, signatures detect changes.
- Why constrain email in SQL? Two registrations can race.
- Where is identity derived? The verified subject claim.

## 2 · Private boards

Inspect boards.py and test_api.py. Run `docker compose exec backend-1 python -m pytest -k rooms`. Ten join attempts per account per minute include successful attempts. PATCH a blocked member by ID to restore access.

- Is a code enough? A signed account and room password are required.
- Why hash room passwords? A database leak should not reveal them.
- Why keep blocked rows? They prevent immediate reentry.
- Why lock during joining? Credentials could change during verification.
- Does a lock expel members? Existing grants remain valid.

## 3 · WebSockets

Inspect socket.py and scripts/ws_client.py. Run `python scripts/ws_client.py BOARD_UUID` in three terminals. Send `{"type":"cursor.move","x":42,"y":64}`. Cursors disappear on disconnect.

- How does a socket start? HTTP upgrades to a persistent connection.
- Why first-frame auth? Browsers cannot freely set upgrade headers.
- Who joins a room? Only a verified member.
- Why bound queues? A slow socket can otherwise exhaust memory.
- Why ping? Detect broken connections and compare revisions.

## 4 · Transactions

Inspect operations.py. Run `docker compose exec backend-1 python -m pytest -k order`. One busy board is serialized. Object version equals its last write revision.

- Why sequence per board? Independent boards can write in parallel.
- Why idempotency? A reply can be lost after commit.
- When acknowledge? After the transaction exits successfully.
- Why compare versions? Prevent silent overwrites.
- What rolls back? State, revision and history together.

## 5 · Recovery

Inspect socket.py and ws_client.py. Run `docker compose exec backend-1 python -m pytest -k recovery`. Reconnect starts with a fresh snapshot. No offline editing.

- Why buffer? Later revisions can arrive first.
- Which event applies next? Last applied plus one.
- Why poll revision? A final dropped message leaves no later gap.
- Why snapshot? Large gaps make replay expensive.
- Why jitter? Spread reconnection attempts after failure.

## 6 · Distribution

Inspect bus.py, nginx/nginx.conf and Compose. Run `docker compose exec backend-1 python -m pytest -k replicas` and `docker compose exec redis redis-cli pubsub numpat`. One shared wildcard pattern can have multiple subscribers.

- Why least connections? Long-lived sockets occupy servers unevenly.
- What does Redis fan out? Committed operations and transient notifications.
- Why tag the publisher? Avoid local echoes.
- What if publication fails? Clients reconcile against SQL revisions.
- Can revocation retract packets? No. Sends already in flight may arrive.

## 7 · Failure tests

Inspect scripts/failure.py. Run `.venv/Scripts/python scripts/failure.py` on an idle local demo. It temporarily stops services. No capacity or regional failover tests.

- What survives Redis loss? Committed objects and history.
- What needs Redis? Cross-server pushes and login/join limits.
- Can Nginx migrate sockets? No, clients reconnect.
- Why validate origin? Reject unintended browser origins.
- Why recheck grants? JWTs outlive permission changes.

## 8 · Editor

Inspect frontend/src/Editor.tsx, useBoard.ts and revisions.ts. Run `cd frontend; npm test; npm run build`. The initial bundle exceeds 500 KB. Stroke paths cap at 2,000 points.

- Why local preview? Pointer feedback should not wait for SQL.
- When commit? At pointer release.
- Why logical coordinates? Zoom and pan vary per client.
- Why stable operation IDs? Retries must have one effect.
- Is UI permission enough? Each write requires a server-side check.

## 9 · Browser verification

Inspect scripts/browser.py and docs/editor.png. Run `.venv/Scripts/python scripts/browser.py` with Edge installed. It stops one local replica briefly. The mobile screenshot uses a desktop browser viewport.

- Why separate contexts? Independent cookies and tokens.
- How prove distribution? Compare auth.success instance fields.
- How force a conflict? Start two drags before releasing either.
- How check persistence? Reload and inspect the new snapshot.
- Why isolate a fourth board? Detect accidental global broadcasts.

## 10 · Packaging

Inspect frontend/Dockerfile, render.yaml and .github/workflows/ci.yml. Run `docker compose build` then `docker compose up -d`. CI has not run on GitHub. No cloud resources provisioned.

- Why a multistage build? Serve compiled assets without Node.
- Where are signing keys? Deployment environment only.
- Why one migration job? Avoid schema races.
- Why WSS? Encrypt credentials and drawing data.
- Does CI publish? This workflow only validates.

## 11 · Demonstration

Start at README.md and docs/demo.md. Run `curl.exe http://localhost:8080/health/ready` then follow docs/testing.md. Cloud addresses and benchmarks are intentionally absent.

- What proves a cross-server event? Distinct instance labels and matching committed revisions.
- What proves persistence? SQL inspection and restored objects after reconnect.
- What limits scale? Hot board locks, SQL checks, broadcast volume and memory.
- Where can data be lost? Unconfirmed in-memory edits disappear on tab close.
- What would improve recovery? A transactional outbox plus retained replay history.

