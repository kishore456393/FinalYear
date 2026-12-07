"""Store source event IDs and evidence from individual camera views."""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE event_views (
        org_id uuid NOT NULL, view_id uuid NOT NULL, event_id uuid NOT NULL,
        camera_id uuid NOT NULL, area_id uuid NOT NULL, station_id uuid,
        snapshot_key text, clarity_score double precision NOT NULL,
        is_primary boolean NOT NULL, captured_at timestamptz NOT NULL,
        PRIMARY KEY(org_id,view_id), UNIQUE(org_id,event_id,camera_id),
        FOREIGN KEY(org_id,event_id) REFERENCES events(org_id,event_id),
        FOREIGN KEY(org_id,camera_id) REFERENCES cameras(org_id,id),
        FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id),
        CHECK (clarity_score BETWEEN 0 AND 1))""")
    op.execute("""CREATE UNIQUE INDEX uq_event_primary ON event_views(org_id,event_id)
                  WHERE is_primary""")
    op.execute("""INSERT INTO event_views(org_id,view_id,event_id,camera_id,area_id,
                  snapshot_key,clarity_score,is_primary,captured_at)
                  SELECT org_id,event_id,event_id,camera_id,recorded_area_id,snapshot_key,
                  0,true,rule_fired_at FROM events""")


def downgrade() -> None:
    op.execute("DROP TABLE event_views")
