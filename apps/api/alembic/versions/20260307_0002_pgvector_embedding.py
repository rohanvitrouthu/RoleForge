"""enable pgvector and add vector embedding column

Revision ID: 20260307_0002
Revises: 20260304_0001
Create Date: 2026-03-07 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20260307_0002"
down_revision = "20260304_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding_vec vector(256)")
    op.execute(
        """
        UPDATE document_chunks AS dc
        SET embedding_vec = (
            '[' || array_to_string(ARRAY(SELECT jsonb_array_elements_text(dc.embedding)), ',') || ']'
        )::vector
        WHERE dc.embedding IS NOT NULL
          AND jsonb_typeof(dc.embedding) = 'array'
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_vec_ivfflat "
        "ON document_chunks USING ivfflat (embedding_vec vector_cosine_ops) "
        "WITH (lists = 100)"
    )
    op.execute("ANALYZE document_chunks")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_vec_ivfflat")
    op.execute("ALTER TABLE document_chunks DROP COLUMN IF EXISTS embedding_vec")
