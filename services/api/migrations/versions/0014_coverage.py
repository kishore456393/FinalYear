"""Coverage intervals and counts-only retention audit."""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE coverage_periods(org_id uuid NOT NULL,camera_id uuid NOT NULL,
        area_id uuid NOT NULL,starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,
        live boolean NOT NULL,PRIMARY KEY(org_id,camera_id,starts_at),
        FOREIGN KEY(org_id,camera_id) REFERENCES cameras(org_id,id),
        FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id),CHECK(ends_at>=starts_at))""")
    op.execute("""CREATE TABLE retention_runs(org_id uuid REFERENCES orgs(id),at timestamptz NOT NULL,
        removed integer NOT NULL,failed integer NOT NULL,PRIMARY KEY(org_id,at))""")


def downgrade() -> None:
    op.execute("DROP TABLE retention_runs")
    op.execute("DROP TABLE coverage_periods")
