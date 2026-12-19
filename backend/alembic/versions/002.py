from alembic import op

revision = "002"
down_revision = "001"
timestamps = "created_at timestamptz default now() not null, updated_at timestamptz default now() not null"


def upgrade():
    op.execute(
        f"""CREATE TABLE users(id uuid primary key default gen_random_uuid(), username text unique not null,email text unique not null,password_hash text not null,{timestamps})"""
    )
    op.execute(
        f"""CREATE TABLE boards(id uuid primary key default gen_random_uuid(),owner_id uuid not null references users on delete restrict,title text not null,description text,room_code text unique not null,room_password_hash text not null,is_locked boolean default false not null,current_revision bigint default 0 not null,{timestamps})"""
    )
    op.execute("CREATE INDEX owned ON boards(owner_id)")
    op.execute(
        f"""CREATE TABLE board_members(board_id uuid references boards on delete cascade,user_id uuid references users on delete cascade,role text not null check(role in ('owner','editor','viewer')),membership_status text not null default 'active' check(membership_status in ('active','blocked')),primary key(board_id,user_id),{timestamps})"""
    )
    op.execute("CREATE INDEX memberships ON board_members(user_id,board_id)")
    op.execute(
        f"""CREATE TABLE board_objects(board_id uuid references boards on delete cascade,id uuid,object_type text not null,data jsonb not null,version bigint not null,primary key(board_id,id),{timestamps})"""
    )
    op.execute(
        """CREATE TABLE board_events(id bigint generated always as identity primary key, board_id uuid not null references boards on delete cascade,actor_id uuid not null references users on delete restrict,operation_id uuid not null,revision bigint not null,event_type text not null,payload jsonb not null,created_at timestamptz default now() not null,unique(board_id,revision),unique(board_id,operation_id))"""
    )


def downgrade():
    op.execute("DROP TABLE board_events,board_objects,board_members,boards,users")
