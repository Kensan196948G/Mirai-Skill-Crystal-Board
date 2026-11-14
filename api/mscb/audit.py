"""操作ログ（FR-AD-03、SEC-06）。追記のみ。hash のつながりはデータベースの引き金がつくる。"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import Connection, text

from .db import tx

log = logging.getLogger("mscb.audit")


def write(conn: Connection, actor_kind: str, actor_id: str, action: str, target: dict[str, Any], result: str = "ok") -> None:
    conn.execute(
        text(
            "INSERT INTO audit_log (actor_kind, actor_id, action, target, result, hash) "
            "VALUES (:k, :a, :act, CAST(:t AS jsonb), :r, '')"
        ),
        {"k": actor_kind, "a": actor_id, "act": action, "t": json.dumps(target, ensure_ascii=False), "r": result},
    )


def write_denied(actor_kind: str, actor_id: str, action: str, target: dict[str, Any], kind: str) -> None:
    """拒否を、業務のトランザクションとは別に残す（業務の取り消しに巻き込まれないように）。"""
    try:
        with tx(kind) as conn:
            write(conn, actor_kind, actor_id, action, target, "denied")
    except Exception:  # 記録の失敗で、拒否の応答を変えない
        log.exception("audit write failed for denied %s", action)
