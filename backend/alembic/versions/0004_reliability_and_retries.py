"""add reliability, retries, attempts, and dead letters

Revision ID: 0004_reliability_and_retries
Revises: 0003_workers_and_assignments
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_reliability_and_retries"
down_revision = "0003_workers_and_assignments"
branch_labels = None
depends_on = None

_DEFAULT_RETRY_POLICY = (
    '\'{"max_attempts": 3, "strategy": "EXPONENTIAL", '
    '"initial_delay_seconds": 5.0, "max_delay_seconds": 300.0, '
    '"backoff_multiplier": 2.0, "jitter": 0.2}\'::jsonb'
)


def upgrade() -> None:
    op.add_column("queues", sa.Column("default_timeout_seconds", sa.Integer(), nullable=True))
    op.add_column(
        "queues",
        sa.Column(
            "default_retry_policy",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(_DEFAULT_RETRY_POLICY),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_queues_default_timeout_seconds_range"),
        "queues",
        "default_timeout_seconds IS NULL OR "
        "(default_timeout_seconds >= 1 AND default_timeout_seconds <= 86400)",
    )

    op.add_column(
        "jobs",
        sa.Column(
            "retry_policy",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(_DEFAULT_RETRY_POLICY),
            nullable=False,
        ),
    )
    op.add_column(
        "jobs",
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("jobs", sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "jobs", sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("jobs", sa.Column("idempotency_key", sa.String(length=255), nullable=True))
    op.add_column("jobs", sa.Column("request_fingerprint", sa.String(length=64), nullable=True))
    op.add_column("jobs", sa.Column("replayed_from_job_id", sa.UUID(), nullable=True))
    op.create_index(
        "ix_jobs_retry_due",
        "jobs",
        ["next_retry_at"],
        unique=False,
        postgresql_where=sa.text("status = 'RETRY_WAIT'"),
    )
    op.create_unique_constraint(op.f("uq_jobs_idempotency_key"), "jobs", ["idempotency_key"])
    op.create_foreign_key(
        op.f("fk_jobs_replayed_from_job_id_jobs"),
        "jobs",
        "jobs",
        ["replayed_from_job_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_jobs_attempt_count_non_negative"), "jobs", "attempt_count >= 0"
    )
    op.drop_constraint(op.f("ck_jobs_job_status"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_job_status"),
        "jobs",
        "status IN ('PENDING', 'QUEUED', 'RUNNING', 'RETRY_WAIT', "
        "'COMPLETED', 'FAILED', 'CANCELLED')",
    )

    op.add_column(
        "job_assignments", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "job_assignments", sa.Column("failure_reason", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "job_assignments", sa.Column("error_category", sa.String(length=32), nullable=True)
    )
    op.add_column("job_assignments", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.create_index(
        "ix_job_assignments_active_deadline",
        "job_assignments",
        ["deadline_at"],
        unique=False,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index(
        "ix_job_assignments_job_claimed",
        "job_assignments",
        ["job_id", "claimed_at"],
        unique=False,
    )
    op.create_check_constraint(
        op.f("ck_job_assignments_duration_ms_non_negative"),
        "job_assignments",
        "duration_ms IS NULL OR duration_ms >= 0",
    )
    op.drop_constraint(
        op.f("ck_job_assignments_assignment_status"), "job_assignments", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_job_assignments_assignment_status"),
        "job_assignments",
        "status IN ('ACTIVE', 'COMPLETED', 'FAILED', 'EXPIRED', 'TIMED_OUT', 'CANCELLED')",
    )

    op.create_table(
        "dead_letter_entries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("final_failure_reason", sa.String(length=64), nullable=True),
        sa.Column("error_category", sa.String(length=32), nullable=True),
        sa.Column("dead_lettered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requeued_job_id", sa.UUID(), nullable=True),
        sa.Column("requeued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discard_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(reason) > 0", name=op.f("ck_dead_letter_entries_reason_not_empty")
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_dead_letter_entries_job_id_jobs"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requeued_job_id"],
            ["jobs.id"],
            name=op.f("fk_dead_letter_entries_requeued_job_id_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dead_letter_entries")),
        sa.UniqueConstraint("job_id", name=op.f("uq_dead_letter_entries_job_id")),
    )
    op.create_index(
        "ix_dead_letter_entries_reason_dead_lettered_at",
        "dead_letter_entries",
        ["reason", "dead_lettered_at"],
        unique=False,
    )


def downgrade() -> None:
    # Collapse values that did not exist before this revision so the older
    # check constraints can be restored without deleting rows.
    op.execute("UPDATE jobs SET status = 'QUEUED' WHERE status = 'RETRY_WAIT'")
    op.execute(
        "UPDATE job_assignments SET status = 'EXPIRED' WHERE status IN ('TIMED_OUT', 'CANCELLED')"
    )

    op.drop_index(
        "ix_dead_letter_entries_reason_dead_lettered_at",
        table_name="dead_letter_entries",
    )
    op.drop_table("dead_letter_entries")

    op.drop_constraint(
        op.f("ck_job_assignments_assignment_status"), "job_assignments", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_job_assignments_assignment_status"),
        "job_assignments",
        "status IN ('ACTIVE', 'COMPLETED', 'FAILED', 'EXPIRED')",
    )
    op.drop_constraint(
        op.f("ck_job_assignments_duration_ms_non_negative"),
        "job_assignments",
        type_="check",
    )
    op.drop_index("ix_job_assignments_job_claimed", table_name="job_assignments")
    op.drop_index(
        "ix_job_assignments_active_deadline",
        table_name="job_assignments",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.drop_column("job_assignments", "duration_ms")
    op.drop_column("job_assignments", "error_category")
    op.drop_column("job_assignments", "failure_reason")
    op.drop_column("job_assignments", "deadline_at")

    op.drop_constraint(op.f("ck_jobs_job_status"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_job_status"),
        "jobs",
        "status IN ('PENDING', 'QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')",
    )
    op.drop_constraint(op.f("ck_jobs_attempt_count_non_negative"), "jobs", type_="check")
    op.drop_constraint(op.f("fk_jobs_replayed_from_job_id_jobs"), "jobs", type_="foreignkey")
    op.drop_constraint(op.f("uq_jobs_idempotency_key"), "jobs", type_="unique")
    op.drop_index(
        "ix_jobs_retry_due", table_name="jobs", postgresql_where=sa.text("status = 'RETRY_WAIT'")
    )
    op.drop_column("jobs", "replayed_from_job_id")
    op.drop_column("jobs", "request_fingerprint")
    op.drop_column("jobs", "idempotency_key")
    op.drop_column("jobs", "cancel_requested_at")
    op.drop_column("jobs", "next_retry_at")
    op.drop_column("jobs", "attempt_count")
    op.drop_column("jobs", "retry_policy")

    op.drop_constraint(op.f("ck_queues_default_timeout_seconds_range"), "queues", type_="check")
    op.drop_column("queues", "default_retry_policy")
    op.drop_column("queues", "default_timeout_seconds")
