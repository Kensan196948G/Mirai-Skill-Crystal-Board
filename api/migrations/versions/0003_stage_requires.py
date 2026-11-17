"""段階と前提の辺を、版の中身に持たせる（面と深度のパイロット）

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-17
"""

from pathlib import Path

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0003_stage_requires.sql"


def upgrade() -> None:
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 何もしない。追加だけの列は、古いアプリが使わないので残してよい（データを消す操作を migration に置かない）。
    # 試験の環境で作り直すときは、0001 の downgrade がスキーマごと消す。0003 を当て直しても IF NOT EXISTS で重ならない
    pass
