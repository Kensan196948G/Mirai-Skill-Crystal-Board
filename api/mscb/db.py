"""データベースへの接続。人用（mscb_person）とエージェント用（mscb_agent）を分ける（詳細設計書 5.3）。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, text

from .config import get_settings


def _engine(dsn: str, app_name: str) -> Engine:
    return create_engine(
        dsn,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"options": "-c search_path=mscb -c timezone=Asia/Tokyo", "application_name": app_name},
    )


@lru_cache(maxsize=1)
def person_engine() -> Engine:
    return _engine(get_settings().db_dsn_person, "mscb-api-person")


@lru_cache(maxsize=1)
def agent_engine() -> Engine:
    return _engine(get_settings().db_dsn_agent, "mscb-api-agent")


def reset_engines() -> None:
    for f in (person_engine, agent_engine):
        if f.cache_info().currsize:
            f().dispose()
        f.cache_clear()


@contextmanager
def tx(kind: str = "person") -> Iterator[Connection]:
    """1つのまとまり（トランザクション）。例外で、すべて取り消す。"""
    eng = person_engine() if kind == "person" else agent_engine()
    with eng.begin() as conn:
        yield conn


def rows(conn: Connection, sql: str, **params: Any) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in conn.execute(text(sql), params)]


def row(conn: Connection, sql: str, **params: Any) -> dict[str, Any] | None:
    r = conn.execute(text(sql), params).first()
    return dict(r._mapping) if r is not None else None


def scalar(conn: Connection, sql: str, **params: Any) -> Any:
    return conn.execute(text(sql), params).scalar()


def execute(conn: Connection, sql: str, **params: Any) -> int:
    return conn.execute(text(sql), params).rowcount
