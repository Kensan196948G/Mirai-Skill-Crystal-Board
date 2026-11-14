"""Alembic の環境。版の更新は mscb_ops の接続（MSCB_DB_DSN_OPS）だけで行う（詳細設計書 6.1）。"""

import os

from alembic import context
from sqlalchemy import create_engine, pool


def _dsn() -> str:
    dsn = os.environ.get("MSCB_DB_DSN_OPS")
    if not dsn:
        raise SystemExit("MSCB_DB_DSN_OPS が設定されていません")
    return dsn


def run_migrations_online() -> None:
    engine = create_engine(_dsn(), poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, version_table_schema="public", transactional_ddl=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("offline モードは使いません")
run_migrations_online()
