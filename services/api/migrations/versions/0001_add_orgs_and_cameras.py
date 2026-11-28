"""Create organizations and cameras."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "orgs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
    )
    op.create_table(
        "cameras",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("rtsp_url_encrypted", sa.Text(), nullable=False),
        sa.Column("location", sa.Text()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true()),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"], name="fk_cameras_org_id"),
        sa.UniqueConstraint("org_id", "id", name="uq_cameras_org_id_id"),
    )


def downgrade() -> None:
    op.drop_table("cameras")
    op.drop_table("orgs")
