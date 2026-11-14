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
    # 何もしない。追加だけの列は、古いアプリが使わないので残してよい（データを消す操作を migration に置かない）。
    # 試験の環境で作り直すときは、0001 の downgrade がスキーマごと消す。0002 を当て直しても IF NOT EXISTS で重ならない
    pass
