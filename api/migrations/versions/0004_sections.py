"""本部（面）と、分野が属する本部

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-17
"""

from pathlib import Path

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0004_sections.sql"


def upgrade() -> None:
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 何もしない。追加だけの表は、古いアプリが使わないので残してよい（データを消す操作を migration に置かない）。
    pass
