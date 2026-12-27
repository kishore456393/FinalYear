"""Add optional interaction partner, rule threshold and rejection reason."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("events", sa.Column("partner_id", sa.Uuid(), nullable=True))
    op.add_column("events", sa.Column("threshold_seconds", sa.Float(), nullable=True))
    op.add_column("events", sa.Column("rejection_reason", sa.String(), nullable=True))
    op.create_foreign_key(
        "fk_event_partner",
        "events",
        "employees",
        ["org_id", "partner_id"],
        ["org_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_event_partner", "events", type_="foreignkey")
    op.drop_column("events", "rejection_reason")
    op.drop_column("events", "threshold_seconds")
    op.drop_column("events", "partner_id")
