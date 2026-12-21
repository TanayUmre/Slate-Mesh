# Live protocol

Connect to ws://localhost:8080/ws/boards/BOARD_UUID or use wss on a TLS host. Send JSON text. The browser Origin must be allowed. CLI clients may omit Origin. Send this first frame within five seconds.

```json
{"type":"auth","token":"ACCESS_TOKEN"}
```

The first two responses are auth.success (instance, username, user_id, role) and board.state (revision and objects). Clients must wait for the snapshot. Each object contains id, object_type, data and version. The server derives the actor. Never put the JWT in a URL.

## Create, update and delete

Copy the following lines separately into scripts/ws_client.py. These examples assume a new empty board and no intervening edits. Always generate fresh UUIDs for new intentions.

```json
{"type":"object.create","operation_id":"5358416e-cb6a-46e2-8579-49efe14748ce","id":"4678cfe2-9c32-4bc8-807b-e23782091c65","object_type":"rectangle","data":{"x":50,"y":150,"w":100,"h":80,"color":"#644bee"}}
{"type":"object.update","operation_id":"b527a6a8-bd82-4460-bbf9-c1961421c962","id":"4678cfe2-9c32-4bc8-807b-e23782091c65","version":1,"object_type":"rectangle","data":{"x":250,"y":150,"w":100,"h":80}}
{"type":"object.delete","operation_id":"34a56369-7195-4580-8112-b490a4b21286","id":"4678cfe2-9c32-4bc8-807b-e23782091c65","version":2}
```

An update replaces all attributes. Send the version of the target object, which can be older than the board revision. Object types are pen, highlighter, rectangle, circle, line, arrow, text and sticky. Coordinates are relative to logical board space. Pen and highlighter points are local x/y pairs. Highlighter strokes require an `opacity` value from 0.01 to 1 inclusive. Text and sticky require non-empty text. See [validation rules](../backend/app/operations.py).

An ack reports operation_id and committed revision. A board.event carries revision, actor_id and normalized payload. An acknowledgement alone does not apply the drawing. Use revision order for rendering. Retry the same operation ID only with the identical operation and account. An error can indicate a stale version, denied write, invalid message or conflicting operation ID.

## Partial strokes and grouped changes

Pen data can include `breaks`, an increasing list of even offsets into the flat points array. Each offset starts a disconnected fragment of at least two points. For example, points [0,0,40,0,60,0,100,0] with breaks [4] leave a gap between x=40 and x=60. The fragments share one object ID and transform. Erasing the entire stroke deletes the object.

An `objects.edit` message has one operation_id and a changes array. Each entry uses the fields of an object.create, object.update or object.delete without an operation_id. A batch accepts 1–500 distinct targets within the frame limit. The server locks the board, verifies write access and applies every change in a single transaction. A stale version rolls back the batch. The response is one acknowledgement and one board.event. Every created or updated object in that event takes the event revision as its version. Older clients need a refresh.

## Personal undo and redo

Send a fresh operation ID for each intentional shortcut. Reuse it only for a retry.

```json
{"type":"history.undo","operation_id":"76f58777-27ba-4a10-96c4-7a15ac0fa2e2"}
{"type":"history.redo","operation_id":"70bd3284-39cb-4c03-83dc-c5b0b067efab"}
```

The server derives the actor from authentication and reconstructs that user's history from the board log under the existing write lock. Each successful command appends a new revision containing an objects.edit payload. The history and origins fields identify the command and restored logical edit for each object, including deleted objects. Clients render the changes like any batch. The physical version advances even when the contents return to a previous state.

An intervening edit to a target blocks the entire command until that edit is undone. Other users' unrelated edits leave the history intact. Undo and redo currently scan the board log on demand, so long histories may benefit from indexed checkpoints.

## Transient and recovery messages

```json
{"type":"cursor.move","x":120,"y":350}
{"type":"ping"}
{"type":"board.sync","after":2}
{"type":"board.sync"}
```

Cursor messages include the derived user_id on delivery. presence.update identifies a session, user and active flag. pong includes the latest revision and current role. Ignore repeats, hold gaps and request the events after your last contiguous revision. Omit after for a complete snapshot. Reconnect with exponential backoff and jitter, authenticate again, then restore the new snapshot. The browser retries unconfirmed operations kept in memory. The CLI prints applied events and allows manual retries.

A revoked client can receive access.revoked before closure. Code 4401 indicates a token issue. Policy errors can close with 4403. Slow queues close with 1013. Limit frames to 64 KiB and at most 60 messages per second. Send a ping every 5–10 seconds. Idle inbound timeout is 45 seconds.
