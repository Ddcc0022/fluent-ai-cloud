"""Cloud-safe baseline schema: full PostgreSQL migration adds extensions/indexes."""
from alembic import op
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects import postgresql
from fluent_api.models import Base, LICENSE_TIER_TYPE, CEFR_TYPE, SKILL_TYPE
from fluent_api import models  # noqa: F401

revision = "0001_cloud_core"
down_revision = None
branch_labels = None
depends_on = None


# This pre-0002 revision imported live models. Keep only its historical contract:
# revisions after 0001 own their new DDL so an upgrade from 0001 cannot be skipped.
MIGRATED_AFTER_0001 = {"privacy_consent_events"}


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute("CREATE SCHEMA IF NOT EXISTS research_only")
        for enum_type in (LICENSE_TIER_TYPE, CEFR_TYPE, SKILL_TYPE):
            postgresql.ENUM(
                *enum_type.enums, name=enum_type.name
            ).create(bind, checkfirst=False)
    for table in Base.metadata.sorted_tables:
        if table.name in MIGRATED_AFTER_0001:
            continue
        # PostgreSQL enums were explicitly created once above; do not emit them again.
        for column in table.columns:
            if bind.dialect.name == "postgresql" and isinstance(column.type, SAEnum):
                column.type.create_type = False
        table.create(bind, checkfirst=False)
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_document_chunks_search "
                       "ON document_chunks USING GIN (search_vector)")
            op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_document_chunks_embedding "
                       "ON document_chunks USING hnsw (embedding vector_cosine_ops)")
        # Research records never reside in the production schema; no cross-schema API view.
        op.execute("ALTER SCHEMA research_only OWNER TO CURRENT_USER")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_document_chunks_search")
            op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_document_chunks_embedding")
    if bind.dialect.name == "postgresql":
        for enum_type in (LICENSE_TIER_TYPE, CEFR_TYPE, SKILL_TYPE):
            postgresql.ENUM(*enum_type.enums, name=enum_type.name).drop(bind, checkfirst=True)
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in MIGRATED_AFTER_0001:
            continue
        table.drop(bind, checkfirst=True)
