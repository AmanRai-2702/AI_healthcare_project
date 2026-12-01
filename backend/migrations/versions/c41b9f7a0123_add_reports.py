"""Add immutable patient report snapshots.

Revision ID: c41b9f7a0123
Revises: adb62a078ac1
"""
from alembic import op
import sqlalchemy as sa

revision = "c41b9f7a0123"
down_revision = "adb62a078ac1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_reports_patient_id", "reports", ["patient_id"])


def downgrade():
    op.drop_index("ix_reports_patient_id", table_name="reports")
    op.drop_table("reports")
