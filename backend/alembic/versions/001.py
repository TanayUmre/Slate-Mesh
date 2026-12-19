from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("SELECT 1")


def downgrade():
    pass
