# Slate Mesh

A private multiplayer whiteboard built around an ordered PostgreSQL event log. Draw together, change permissions while a room is live, and reconnect through either of two FastAPI servers.

![Three people on a live board](docs/editor.png)

[Landing page](docs/landing.png) · [Mobile viewport](docs/mobile.png) · [Backend report](docs/backend.md) · [Demo](docs/demo.md) · [Interview notebook](docs/phases.md)

## Quick Windows demo with SQLite

Double-click **Stop-Slate.cmd** to shut down the local SQLite server, even when it runs in the background. Wait for shutdown to finish before running **Start-Slate.cmd** again. This preserves saved boards and leaves Docker services on port 8080 alone.

Double-click **Start-Slate.cmd** and keep the window open. Visit [localhost:8090](http://localhost:8090) in Edge and Chrome or two separate browser profiles. Register different accounts. Create a board in the first window, open Share and copy the room code. In the second window choose Join room, then enter the code and the room password. Draw in both windows and refresh to check persistence. Press Ctrl+C in the launcher window to stop.

This mode uses one loopback-only server, a single serialized SQLite connection and in-process broadcasts and rate limits. It needs no running Docker, Redis or PostgreSQL services. Accounts, memberships and drawings live in `local-data/slate.sqlite3`, separate from port 8080. Open the file read-only in a SQLite viewer. Keep the local-data directory private, including signing.key. Test runs create disposable accounts and boards. To inspect revisions, run this query.

```sql
SELECT title, current_revision, updated_at FROM boards ORDER BY updated_at DESC;
```

First-time setup on another Windows machine needs uv and Node.js with npm. To rebuild after frontend changes, stop the local server and run `.venv\Scripts\python.exe scripts\local.py --build`. With Playwright and Edge installed, run `.venv\Scripts\python.exe scripts\browser.py --sqlite` against the running server for a multi-session check.

## Run locally with PostgreSQL and Redis

Use Docker Desktop with Linux containers, Compose v2, Python 3 and port 8080 free. From the repository root run the following commands. Skip the first command if .env already exists. It refuses to overwrite credentials.

```sh
python scripts/setup.py
docker compose build
docker compose up -d
docker compose ps
curl http://localhost:8080/health/ready
```

Open [Slate Mesh](http://localhost:8080) using localhost. Wait for the database health check, one-shot Alembic service and both servers. Refresh after a few seconds if the first probe fails. Only Nginx publishes a host port. Stop with `docker compose down`. Keep the named database volume and matching .env together. Rebuild after source changes.

Register with a unique email, a 3–32 character username using letters, digits or underscores, and an 8–128 character password. Create a board and open Share to copy its code or link. Send the room password separately. Use independent browser profiles to join as other people.

## Editing on the canvas

| Gesture | Result |
|---|---|
| Click the pixel value beside the color swatch | Drag the vertical slider, type a size from 1–40 px, or choose a preset. The pencil, highlighter and eraser each remember their size while the board is open. |
| Select the highlighter | Choose a color and size, then click the percentage to adjust opacity from 1% to 100%. Undo and redo work on each stroke. |
| Click or drag the eraser across pen or highlighter strokes | Cut a gap. The remaining pieces stay together as one selectable drawing. |
| Click a shape, text box or note with the eraser | Delete the whole object. |
| Choose Select and click an object | Show its handles. Drag to move or resize. |
| Shift-click, Ctrl-click or Command-click | Add or remove a selection member. |
| Drag from empty space | Select objects whose bounding boxes intersect the rectangle. Hold Shift to extend. |
| Drag a selected object | Move the selection together. |
| Ctrl+C and Ctrl+V | Copy selected objects and paste an offset, selected copy. A group paste is one undo step. Command works on macOS. |
| Ctrl+A | Switch to Select and select every object on the board. Selection leaves undo and redo history unchanged. |
| Ctrl+X | Cut the selection in one undo step. Ctrl+V pastes it at the original position first. Later pastes are offset. Oversized cuts leave the board unchanged. |
| Delete, Backspace or the trash button | Delete the selection. |
| Ctrl+Z | Undo your last committed edit on this board. |
| Ctrl+Y or Ctrl+Shift+Z | Redo your last undo. Command also works on macOS. |
| Click empty space or press Escape | Clear selection. |
| Double-click or double-tap text or a note in Select mode | Edit in place. Enter or clicking away saves, Shift+Enter adds a line, Escape cancels. |

History is personal to each account and board, including across refreshes. Other people's edits stay in place. If someone changed an object in your last action, the server refuses the whole undo or redo while that change stands. A new edit of your own clears your redo history. Inside text fields these keys control text editing.

A pen cut previews locally and commits on release. Reload older tabs after updating the server so they understand grouped changes and gaps. Very large edits split into batches, each with its own conflict check and undo step.

## Inside a board

Copied drawings stay in memory in the current board tab until you leave or refresh. Repeated pastes move diagonally by 24 screen pixels each time at a fixed zoom. Each paste must fit one batch of up to 500 objects and one 64 KiB message.

- Draw freehand, rectangles, circles or ellipses, lines, arrows, text and sticky notes. Select and drag to move. Drag a handle to resize, double-click text to change it, or press Delete. Pan with the hand and zoom with the wheel or buttons. Use the download button beside Share to export the entire drawing or only selected objects as PNG, JPEG or a single-page PDF.
- The dashboard lists owned and shared boards by latest activity. The owner can rename, delete, lock new joins, rotate credentials, change roles or revoke access. Changing a password preserves existing grants.
- Editors can write and export. Viewers can pan, watch and export. The server enforces membership even for manually crafted requests. A removed account remains blocked until explicitly restored through the member API.
- The UI tracks connected people, cursors, pending changes and the latest applied revision. Keep the tab open until changes are confirmed. Session storage holds a 30-minute bearer token. Sign in again after expiry.

## Design

```mermaid
flowchart TB
  UI[React · TypeScript · Konva] --> N[Nginx]
  CLI[Python client and Swagger UI] --> N
  N -->|least connections| A[FastAPI one]
  N --> B[FastAPI two]
  A --> P[(PostgreSQL)]
  B --> P
  A <--> R[Redis Pub/Sub]
  B <--> R
```

React-Konva draws in logical board coordinates. Vite bundles the client with Tailwind CSS. Uvicorn handles REST and WebSockets. Pydantic checks inputs, SQLAlchemy executes async parameterized queries, and Alembic upgrades the schema. Argon2 hashes account and room passwords. JWT signatures establish identity. Live permissions come from the database.

```mermaid
erDiagram
  USERS ||--o{ BOARDS : owns
  USERS ||--o{ BOARD_MEMBERS : joins
  BOARDS ||--|{ BOARD_MEMBERS : grants
  BOARDS ||--o{ BOARD_OBJECTS : contains
  BOARDS ||--o{ BOARD_EVENTS : sequences
  USERS ||--o{ BOARD_EVENTS : authors
  BOARDS {
    uuid id PK
    uuid owner_id FK
    text room_code UK
    bigint current_revision
  }
  BOARD_EVENTS {
    bigint id PK
    uuid board_id FK
    uuid operation_id
    bigint revision
    jsonb payload
  }
  BOARD_OBJECTS {
    uuid board_id PK
    uuid id PK
    bigint version
    jsonb data
  }
```

The server locks one board row, checks membership, recognizes retries and compares object versions. It updates the materialized drawing, event and revision in one transaction. After commit it queues an acknowledgement and publishes the change. A retry with identical content gets the original revision. A stale write fails and the UI requests fresh state.

Each replica broadcasts locally and listens to Redis. Cursors and presence are temporary. Clients buffer out-of-order events and request missing revisions. Heartbeats expose even a missed final event. A reconnect gets a consistent snapshot. See [architecture and schema](docs/architecture.md) and [wire protocol](docs/websocket_protocol.md).

## API

Open [Swagger UI](http://localhost:8080/docs). All REST paths below use /api/v1.

| Paths | Actions |
|---|---|
| /auth/register, /auth/login, /auth/me | Register, obtain a bearer token, inspect identity |
| /boards, /boards/join | Create, list and join |
| /boards/{b}, /boards/{b}/leave | Read, rename, delete or leave |
| /boards/{b}/members and /members/{target} | List, change role, block one or revoke all |
| /boards/{b}/room/{action} | password, lock or regenerate-code |
| /boards/{b}/state and /events?after=0 | Snapshot or next 200 committed changes |

Connect to `/ws/boards/{b}` and send auth within five seconds. After auth.success and board.state, send object.create, object.update, object.delete, cursor.move, ping or board.sync. Observe ack, board.event, presence.update, cursor.move, pong, access.revoked and error.

## Verification

```sh
docker compose exec backend-1 python -m pytest -q
cd frontend
npm ci
npm run lint
npm test
npm run build
```

Local results included **10 PostgreSQL Pytest tests and 5 Vitest tests passed**, no failures or skips in the successful runs. Ruff, ESLint, type checking, production build and Nginx validation passed. Edge exercised 24 Swagger requests and three concurrent drawing sessions across both servers. A fourth user tested locking and isolation. Three Python CLI processes applied the same three committed revisions. Redis interruption and API failover were exercised locally. These are functional checks, not capacity measurements. See [commands and caveats](docs/testing.md).

## Configuration and boundaries

The setup script generates POSTGRES_PASSWORD and JWT_SECRET in a Git-ignored .env. ORIGINS lists trusted browser origins separated by commas. DATABASE_URL and REDIS_URL override local service addresses. INSTANCE identifies a replica. VITE_API_URL selects a public API at frontend build time. See [deployment](docs/deployment.md).

The two API processes share single PostgreSQL, Redis and Nginx instances. Redis loss affects presence, login, joining and instant cross-server updates. In-flight messages can arrive after revocation. Full snapshots, growing event logs, SQL permission checks per recipient, and per-board serialization limit scale. No offline editing, durable client queue, exactly-once delivery or production availability guarantee. Long pen gestures cap at 2,000 points. The client bundle exceeds Vite's default size warning threshold.

Potential improvements include snapshots with retention, a transactional outbox, lazy-loading the editor, refresh-token rotation, gateway abuse controls and measured load tests. Advanced tools, history browsing, uploads and extra export formats are deferred. GitHub Actions is configured for CI only. No live deployment is claimed.
