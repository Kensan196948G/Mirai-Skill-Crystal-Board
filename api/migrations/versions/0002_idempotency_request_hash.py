"""Idempotency-Key に要求の本文のハッシュを持たせる（追加だけ・後方互換）

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-15
"""

from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0002_idempotency_request_hash.sql"


def upgrade() -> None:
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 開発・試験の環境だけで使う。本番では downgrade しない（列は残してもアプリは動く）
    op.execute("ALTER TABLE mscb.idempotency DROP COLUMN IF EXISTS request_hash")
