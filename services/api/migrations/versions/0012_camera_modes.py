"""Configure workstation coverage per camera."""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE cameras ADD COLUMN mode text NOT NULL DEFAULT 'single' CHECK (mode IN ('single', 'several'))"
    )
    op.execute(
        "ALTER TABLE cameras ADD COLUMN station_id uuid CHECK (mode = 'single' OR station_id IS NULL)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE cameras DROP COLUMN station_id")
    op.execute("ALTER TABLE cameras DROP COLUMN mode")
