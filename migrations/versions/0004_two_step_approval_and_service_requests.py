"""Двухшаговое согласование (проректор), обращения и журнал решений

- роль users.role расширена значением vice_rector;
- статус брони admin_approved (согласовано администратором, ждёт проректора);
- таблицы service_requests (обращения) и approvals (журнал решений);
- в PostgreSQL защита от пересечений учитывает и статус admin_approved.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

OLD_RES_STATUS = "status IN ('pending', 'approved', 'rejected', 'cancelled')"
NEW_RES_STATUS = "status IN ('pending', 'admin_approved', 'approved', 'rejected', 'cancelled')"
OLD_ROLE = "role IN ('student', 'teacher', 'admin')"
NEW_ROLE = "role IN ('student', 'teacher', 'admin', 'vice_rector')"


def _recreate_exclusion(statuses: str) -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE reservations DROP CONSTRAINT IF EXISTS ex_reservations_no_overlap")
    op.execute(
        "ALTER TABLE reservations ADD CONSTRAINT ex_reservations_no_overlap "
        "EXCLUDE USING gist (equipment_id WITH =, tsrange(start_time, end_time) WITH &&) "
        f"WHERE (status IN ({statuses}))"
    )


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_role", type_="check")
        batch.create_check_constraint("ck_users_role", NEW_ROLE)
    with op.batch_alter_table("reservations") as batch:
        batch.drop_constraint("ck_reservations_status", type_="check")
        batch.create_check_constraint("ck_reservations_status", NEW_RES_STATUS)
    _recreate_exclusion("'pending', 'admin_approved', 'approved'")

    op.create_table(
        "service_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(10), nullable=False),
        sa.Column("equipment_id", sa.Integer(), sa.ForeignKey("equipment.id"), nullable=True),
        sa.Column("lab_id", sa.Integer(), sa.ForeignKey("laboratories.id"), nullable=True),
        sa.Column("estimated_cost", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "request_type IN ('software_install', 'new_equipment', 'repair', 'access', 'other')",
            name="ck_service_requests_type",
        ),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_service_requests_priority"),
        sa.CheckConstraint(
            "status IN ('pending', 'admin_approved', 'approved', 'rejected', 'in_progress', 'done', 'cancelled')",
            name="ck_service_requests_status",
        ),
    )
    op.create_index("ix_service_requests_user_id", "service_requests", ["user_id"])
    op.create_index("ix_service_requests_status", "service_requests", ["status"])

    op.create_table(
        "approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("subject_type", sa.String(20), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("subject_type IN ('reservation', 'request')", name="ck_approvals_subject"),
        sa.CheckConstraint("action IN ('approved', 'rejected', 'reset')", name="ck_approvals_action"),
    )
    op.create_index("ix_approvals_subject", "approvals", ["subject_type", "subject_id"])


def downgrade() -> None:
    op.drop_table("approvals")
    op.drop_table("service_requests")

    op.execute("UPDATE reservations SET status = 'pending' WHERE status = 'admin_approved'")
    op.execute("UPDATE users SET role = 'teacher' WHERE role = 'vice_rector'")
    _recreate_exclusion("'pending', 'approved'")
    with op.batch_alter_table("reservations") as batch:
        batch.drop_constraint("ck_reservations_status", type_="check")
        batch.create_check_constraint("ck_reservations_status", OLD_RES_STATUS)
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_role", type_="check")
        batch.create_check_constraint("ck_users_role", OLD_ROLE)
