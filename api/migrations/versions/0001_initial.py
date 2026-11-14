"""初期スキーマ（盤、灯、認定、戦い、操作ログ、権限）

Revision ID: 0001
Revises:
Create Date: 2026-11-14
"""

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0001_initial.sql"


def upgrade() -> None:
    # text() は ":MI" を、ドライバーの引数つき実行は "%" を置き換えの印と解釈するため、
    # psycopg の接続へ引数なしでそのまま渡す（同じトランザクションの中で動く）
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 開発・試験の環境だけで使う。本番では downgrade しない（runbook/migration.md）
    op.execute("DROP SCHEMA IF EXISTS mscb CASCADE")
