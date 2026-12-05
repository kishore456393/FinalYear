"""Department hierarchy, scoped managers and immutable recording location."""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

# Default department and area use their organization's ID in separate tables.
UPGRADE = (
    """CREATE TABLE departments (
        org_id uuid REFERENCES orgs(id), id uuid NOT NULL, name text NOT NULL,
        PRIMARY KEY(org_id,id), UNIQUE(org_id,name))""",
    """CREATE TABLE areas (
        org_id uuid NOT NULL, id uuid NOT NULL, department_id uuid NOT NULL,
        name text NOT NULL, PRIMARY KEY(org_id,id), UNIQUE(org_id,department_id,name),
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id))""",
    """CREATE TABLE manager_departments (
        org_id uuid NOT NULL, user_id uuid NOT NULL, department_id uuid NOT NULL,
        PRIMARY KEY(org_id,user_id,department_id),
        FOREIGN KEY(org_id,user_id) REFERENCES users(org_id,id) ON DELETE CASCADE,
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id) ON DELETE CASCADE)""",
    """CREATE TABLE department_access_changes (
        org_id uuid NOT NULL,id uuid NOT NULL,manager_id uuid NOT NULL,
        restricted boolean NOT NULL, department_count integer NOT NULL,
        at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(org_id,id),
        FOREIGN KEY(org_id,manager_id) REFERENCES users(org_id,id))""",
    "ALTER TABLE users ADD COLUMN department_restricted boolean NOT NULL DEFAULT false",
    "INSERT INTO departments SELECT id,id,'Unassigned' FROM orgs",
    "INSERT INTO areas SELECT id,id,id,'Unassigned' FROM orgs",
    """INSERT INTO departments SELECT org_id,gen_random_uuid(),department
        FROM (SELECT DISTINCT org_id,department FROM employees WHERE department <> '') AS names
        ON CONFLICT (org_id,name) DO NOTHING""",
    "ALTER TABLE cameras ADD COLUMN area_id uuid",
    "UPDATE cameras SET area_id=org_id",
    "ALTER TABLE cameras ALTER COLUMN area_id SET NOT NULL",
    "ALTER TABLE cameras ADD FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id)",
    "CREATE INDEX ix_cameras_org_area ON cameras(org_id,area_id)",
    "ALTER TABLE employees ADD COLUMN department_id uuid",
    """UPDATE employees e SET department_id=d.id FROM departments d
        WHERE e.org_id=d.org_id AND d.name=COALESCE(NULLIF(e.department,''),'Unassigned')""",
    "ALTER TABLE employees ALTER COLUMN department_id SET NOT NULL",
    "ALTER TABLE employees ADD FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id)",
    "CREATE INDEX ix_employees_org_department ON employees(org_id,department_id)",
    "ALTER TABLE events ADD COLUMN recorded_area_id uuid",
    "UPDATE events SET recorded_area_id=org_id",
    "ALTER TABLE events ALTER COLUMN recorded_area_id SET NOT NULL",
    "ALTER TABLE events ADD FOREIGN KEY(org_id,recorded_area_id) REFERENCES areas(org_id,id)",
    "CREATE INDEX ix_events_org_area_time ON events(org_id,recorded_area_id,rule_fired_at)",
)

DOWNGRADE = (
    "ALTER TABLE events DROP COLUMN recorded_area_id",
    "ALTER TABLE employees DROP COLUMN department_id",
    "ALTER TABLE cameras DROP COLUMN area_id",
    "ALTER TABLE users DROP COLUMN department_restricted",
    "DROP TABLE department_access_changes",
    "DROP TABLE manager_departments",
    "DROP TABLE areas",
    "DROP TABLE departments",
)


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
