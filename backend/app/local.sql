CREATE TABLE IF NOT EXISTS users (
 id UUID_TEXT PRIMARY KEY NOT NULL DEFAULT (gen_random_uuid()),
 username TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (now()), updated_at TEXT NOT NULL DEFAULT (now())
);
CREATE TABLE IF NOT EXISTS boards (
 id UUID_TEXT PRIMARY KEY NOT NULL DEFAULT (gen_random_uuid()),
 owner_id UUID_TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 title TEXT NOT NULL, description TEXT, room_code TEXT UNIQUE NOT NULL,
 room_password_hash TEXT NOT NULL, is_locked BOOLEAN NOT NULL DEFAULT 0,
 current_revision INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL DEFAULT (now()), updated_at TEXT NOT NULL DEFAULT (now())
);
CREATE TABLE IF NOT EXISTS board_members (
 board_id UUID_TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
 user_id UUID_TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 role TEXT NOT NULL CHECK(role IN ('owner','viewer','editor')),
 membership_status TEXT NOT NULL DEFAULT 'active' CHECK(membership_status IN ('active','blocked')),
 created_at TEXT NOT NULL DEFAULT (now()), updated_at TEXT NOT NULL DEFAULT (now()),
 PRIMARY KEY(board_id,user_id)
);
CREATE INDEX IF NOT EXISTS memberships ON board_members(user_id,board_id);
CREATE TABLE IF NOT EXISTS board_objects (
 board_id UUID_TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
 id UUID_TEXT NOT NULL, object_type TEXT NOT NULL,
 data JSON_TEXT NOT NULL CHECK(json_valid(data)), version INTEGER NOT NULL,
 created_at TEXT NOT NULL DEFAULT (now()), updated_at TEXT NOT NULL DEFAULT (now()),
 PRIMARY KEY(board_id,id)
);
CREATE TABLE IF NOT EXISTS board_events (
 id INTEGER PRIMARY KEY, board_id UUID_TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
 actor_id UUID_TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 operation_id UUID_TEXT NOT NULL, revision INTEGER NOT NULL, event_type TEXT NOT NULL,
 payload JSON_TEXT NOT NULL CHECK(json_valid(payload)), created_at TEXT NOT NULL DEFAULT (now()),
 UNIQUE(board_id,revision), UNIQUE(board_id,operation_id)
);
