"""技の共有（本部）と、本人の申告（あと何年この仕事を続けるか）

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-18
"""

from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parent.parent / "sql" / "0006_sphere.sql"


def upgrade() -> None:
    raw = op.get_bind().connection.driver_connection
    assert raw is not None
    raw.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    # 何もしない。追加だけの表・列は、古いアプリが使わないので残してよい。
    pass
