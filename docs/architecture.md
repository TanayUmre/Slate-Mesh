# Architecture and schema

## A stroke from one laptop to another

A browser asks Nginx to upgrade an HTTP connection. Nginx chooses an upstream with the fewest active connections and forwards the upgrade. The resulting WebSocket lets either endpoint send frames without creating another HTTP request. A socket stays on that server. Another tab may land on the other one.

The first frame supplies a token. The server validates its signature and expiry and looks up the board membership. It locks the board for shared reading, registers the local outgoing queue and reads objects and revision together. Writes require an exclusive lock. Events arriving while the snapshot is being sent wait in the queue.

The browser previews a stroke locally. On release it sends one operation with fresh UUIDs. If two clients update object version 12, the first successful writer assigns the next board revision as its new version. The second sees a mismatch and must resynchronize. Independent objects still receive distinct consecutive revisions. This central sequencer keeps conflict behavior explainable without merging arbitrary concurrent edits.

## Tables and integrity

See [migration 002](../backend/alembic/versions/002.py). Migration 001 is the initial connectivity baseline.

| Table | Identity and constraints | Purpose |
|---|---|---|
| users | UUID, unique lowercased username and email | Account and Argon2 digest |
| boards | UUID, unique random 48-bit room code, indexed owner | Title, description, lock, digest, revision |
| board_members | Board and user primary key, reverse lookup index | Owner, editor or viewer with active or blocked status |
| board_objects | Board and object primary key | Current JSONB geometry, content and last write revision |
| board_events | Identity key, unique board/revision and board/operation pairs | Actor, operation and JSONB payload for replay |

Board deletion cascades to members, objects and events. User deletion is restricted for owners and recorded actors. Other memberships cascade. Event IDs are internal. Clients use board revisions only. Queries bind values. Metadata updates choose column names from fixed server calls.

## Distribution and failure modes

Each process subscribes to board:* and fans out only to its own sockets for that UUID. A process UUID suppresses its own Pub/Sub echo. Channels end in events, cursors, presence or access. A role change publishes a prompt for an authoritative permission check. Even if Redis drops the prompt, sends, writes and heartbeat checks consult SQL. Already authorized in-flight bytes cannot be recalled.

Presence pulses every five seconds. The browser expires missing sessions after fifteen seconds. Cursor sends are throttled and skipped on overflow. Each socket has 128 queue slots. A saturated durable queue causes a reconnect. Per-recipient checks cost SQL traffic. Wildcard delivery costs bandwidth on idle replicas.

A commit and Redis publish cannot be atomic here. After a crash, an acknowledgement or publication may be lost. A client retry is deduplicated by board and operation ID. Heartbeats compare the last applied revision to PostgreSQL. Gaps up to 64 events use replay, larger gaps use a fresh snapshot. A future outbox could store a pending publication in the same transaction and retry it through a worker. Consumers would still need deduplication.

To add another server, use the same image, database, Redis, signing key and origin list. Give it a unique instance label and add its address to Nginx. Check total SQL pool capacity across replicas. New connections can retry a failed upstream. A broken existing socket requires client reconnection. There are no sticky sessions.
