"""Add employee directory, consent history, face templates and manager audit records."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def org() -> sa.Column:
    return sa.Column("org_id", sa.Uuid(), sa.ForeignKey("orgs.id"), primary_key=True)


def employee_reference() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["org_id", "employee_id"], ["employees.org_id", "employees.id"]
    )


def upgrade() -> None:
    op.create_table(
        "employees",
        org(),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("department", sa.String(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("org_id", "code"),
    )
    op.create_table(
        "consents",
        org(),
        sa.Column("employee_id", sa.Uuid(), primary_key=True),
        sa.Column("given_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("purpose", sa.String(), nullable=False),
        employee_reference(),
    )
    op.create_table(
        "face_embeddings",
        org(),
        sa.Column("employee_id", sa.Uuid(), primary_key=True),
        sa.Column("pose", sa.String(), primary_key=True),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("quality", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        employee_reference(),
    )
    op.create_table(
        "audit_log",
        org(),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target_id", sa.Uuid()),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["org_id", "user_id"], ["users.org_id", "users.id"]),
    )


def downgrade() -> None:
    for name in ("audit_log", "face_embeddings", "consents", "employees"):
        op.drop_table(name)
