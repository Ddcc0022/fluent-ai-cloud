"""Cloud-safe baseline schema: full PostgreSQL migration adds extensions/indexes."""
from alembic import op
from fluent_api.models import Base
from fluent_api import models  # noqa: F401

revision = "0001_cloud_core"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute("CREATE SCHEMA IF NOT EXISTS research_only")
    for table in Base.metadata.sorted_tables:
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
    for table in reversed(Base.metadata.sorted_tables):
        table.drop(bind, checkfirst=True)
