"""Camera rectangles and manual shift assignments."""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE cameras ADD COLUMN regions json NOT NULL DEFAULT '[]'")
    op.execute("""CREATE TABLE shift_assignments (
        org_id uuid NOT NULL,id uuid NOT NULL,department_id uuid NOT NULL,station_id uuid NOT NULL,
        employee_id uuid NOT NULL,starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,
        PRIMARY KEY(org_id,id),CHECK(ends_at>starts_at),
        FOREIGN KEY(org_id,employee_id) REFERENCES employees(org_id,id) ON DELETE CASCADE,
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id),
        UNIQUE(org_id,department_id,station_id,starts_at))""")


def downgrade() -> None:
    op.execute("DROP TABLE shift_assignments")
    op.execute("ALTER TABLE cameras DROP COLUMN regions")
