import sqlalchemy as sa

from alembic import op

revision = "f3a1c0ab9d27"
down_revision = "a70920260f76"
branch_labels = None
depends_on = None

# Root resources owned by a user. NULL owner_id means platform/global data
# (bootstrap API key, development mode, system-created rows).
OWNER_TABLES = [
    "queues",
    "jobs",
    "workers",
    "schedules",
    "workflows",
    "api_keys",
    "webhook_endpoints",
    "alert_rules",
    "trace_spans",
]

# (table, old constraint, new constraint, old columns, new columns)
PER_OWNER_UNIQUES = [
    ("queues", "uq_queues_name", "uq_queues_owner_name", ["name"], ["owner_id", "name"]),
    ("workers", "uq_workers_name", "uq_workers_owner_name", ["name"], ["owner_id", "name"]),
    (
        "schedules",
        "uq_schedules_name",
        "uq_schedules_owner_name",
        ["name"],
        ["owner_id", "name"],
    ),
    (
        "workflows",
        "uq_workflows_name",
        "uq_workflows_owner_name",
        ["name"],
        ["owner_id", "name"],
    ),
    (
        "alert_rules",
        "uq_alert_rules_name",
        "uq_alert_rules_owner_name",
        ["name"],
        ["owner_id", "name"],
    ),
]


def upgrade() -> None:
    for table in OWNER_TABLES:
        op.add_column(table, sa.Column("owner_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_owner_id_users"),
            table,
            "users",
            ["owner_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index(op.f(f"ix_{table}_owner_id"), table, ["owner_id"], unique=False)

    # Hand existing rows to the earliest account so nothing is orphaned.
    # No-op when no users exist yet (fresh deployments).
    for table in OWNER_TABLES:
        op.execute(
            f"UPDATE {table} SET owner_id = "
            "(SELECT id FROM users ORDER BY created_at ASC, id ASC LIMIT 1)"
        )

    # NULLS NOT DISTINCT keeps platform rows (owner_id IS NULL) in one shared
    # namespace, preserving pre-multitenancy behavior for unowned data.
    for table, old_name, new_name, _old_cols, new_cols in PER_OWNER_UNIQUES:
        op.drop_constraint(op.f(old_name), table, type_="unique")
        op.create_unique_constraint(
            op.f(new_name),
            table,
            new_cols,
            postgresql_nulls_not_distinct=True,
        )

    # Idempotency keys are optional: keep them ignored when absent, but unique
    # per owner (and within the platform namespace) when present.
    op.drop_constraint(op.f("uq_jobs_idempotency_key"), "jobs", type_="unique")
    op.create_index(
        op.f("uq_jobs_owner_idempotency"),
        "jobs",
        ["owner_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    # Accept both the constraint and the index form of the per-owner idempotency key.
    op.execute("ALTER TABLE jobs DROP CONSTRAINT IF EXISTS uq_jobs_owner_idempotency")
    op.execute("DROP INDEX IF EXISTS uq_jobs_owner_idempotency")
    op.create_unique_constraint(op.f("uq_jobs_idempotency_key"), "jobs", ["idempotency_key"])

    for table, old_name, new_name, old_cols, _new_cols in PER_OWNER_UNIQUES:
        op.drop_constraint(op.f(new_name), table, type_="unique")
        op.create_unique_constraint(op.f(old_name), table, old_cols)

    for table in reversed(OWNER_TABLES):
        op.drop_index(op.f(f"ix_{table}_owner_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_owner_id_users"), table, type_="foreignkey")
        op.drop_column(table, "owner_id")
