"""Online-safe additions for existing Prompt 1 cloud databases."""
from alembic import op
import sqlalchemy as sa

revision = "0002_api_foundations"
down_revision = "0001_cloud_core"
branch_labels = None
depends_on = None

USER_TABLES = (
    "user_srs_cards", "user_documents", "document_chunks", "learning_attempts",
    "vietnamese_pronunciation_samples", "refresh_tokens",
)


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "privacy_consent_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audio_sample_consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("policy_version", sa.String(32), nullable=False, server_default="privacy-v1"),
        sa.Column("action", sa.String(32), nullable=False, server_default="set"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_privacy_consent_owner", "privacy_consent_events", ["user_id", "created_at"])
    op.create_index("ix_refresh_tokens_family", "refresh_tokens", ["family_id"])
    if bind.dialect.name == "postgresql":
        op.execute(
            "INSERT INTO privacy_consent_events "
            "(id, user_id, audio_sample_consent, policy_version, action, created_at) "
            "SELECT gen_random_uuid(), id, audio_sample_consent, "
            "COALESCE(consent_policy_version, 'privacy-v1'), 'backfill', "
            "COALESCE(consent_recorded_at, created_at) FROM users"
        )
        for table in USER_TABLES:
            for fk in sa.inspect(bind).get_foreign_keys(table):
                if fk.get("referred_table") == "users":
                    op.drop_constraint(fk["name"], table, type_="foreignkey")
                    op.create_foreign_key(
                        f"fk_{table}_owner_cascade", table, "users",
                        [fk["constrained_columns"][0]], ["id"], ondelete="CASCADE",
                    )
        # Existing rows stay commercial_safe for the new Python-side licensed defaults;
        # the explicit predicates below remain the authoritative public API filters.
        for table in ("lessons", "vocab_entries"):
            op.execute(f"ALTER TABLE public.{table} ALTER COLUMN commercial_safe SET DEFAULT true")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in USER_TABLES:
            op.drop_constraint(f"fk_{table}_owner_cascade", table, type_="foreignkey")
            op.create_foreign_key(f"fk_{table}_owner", table, "users", ["user_id"], ["id"])
    op.drop_index("ix_refresh_tokens_family", table_name="refresh_tokens")
    op.drop_index("ix_privacy_consent_owner", table_name="privacy_consent_events")
    op.drop_table("privacy_consent_events")
