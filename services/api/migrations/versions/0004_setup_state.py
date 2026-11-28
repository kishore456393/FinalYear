"""Add permanent first-run setup state."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "setup_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("orgs.id"), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_setup_state_singleton"),
    )
    op.execute(
        "INSERT INTO setup_state (id, completed) SELECT 1, EXISTS (SELECT 1 FROM users)"
    )


def downgrade() -> None:
    op.drop_table("setup_state")
