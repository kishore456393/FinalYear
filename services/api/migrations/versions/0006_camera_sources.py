"""Support masked private camera sources and capture status."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, value in (
        ("source_type", "rtsp"),
        ("source_label", "RTSP camera"),
        ("last_status", "offline"),
    ):
        op.add_column(
            "cameras",
            sa.Column(name, sa.String(), nullable=False, server_default=value),
        )


def downgrade() -> None:
    for name in ("last_status", "source_label", "source_type"):
        op.drop_column("cameras", name)
