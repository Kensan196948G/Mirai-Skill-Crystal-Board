"""人の所属する本部

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-17
"""

from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0005_person_section.sql"


def upgrade() -> None:
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 何もしない。追加だけの列は、古いアプリが使わないので残してよい。
    pass
