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


# 拒否の記録に残す対象の大きさの上限（文字数）。本文の値をそのまま入れるため、大きすぎるものは要約にする
DENIED_TARGET_MAX = 500


def safe_target(target: dict[str, Any]) -> dict[str, Any]:
    """拒否の記録の対象を、必ず jsonb に入る小さな形にする（NaN・Infinity は jsonb に入らず、記録が抜けていた）。"""
    try:
        s = json.dumps(target, ensure_ascii=False, allow_nan=False)
        s.encode("utf-8")  # 単独のサロゲートは UTF-8 にできない
    except (TypeError, ValueError, UnicodeEncodeError):
        return {"target_invalid": True}
    if "\\u0000" in s:  # jsonb は NUL を受け付けない
        return {"target_invalid": True}
    if len(s) > DENIED_TARGET_MAX:
        return {"target_truncated": True, "size": len(s)}
    return target


def write_denied(actor_kind: str, actor_id: str, action: str, target: dict[str, Any], kind: str) -> None:
    """拒否を、業務のトランザクションとは別に残す（業務の取り消しに巻き込まれないように）。"""
    try:
        with tx(kind) as conn:
            write(conn, actor_kind, actor_id, action, safe_target(target), "denied")
        return
    except Exception:  # 対象の形で書けなかったときは、対象を伏せて書き直す（拒否は必ず残す。F-1）
        log.warning("audit denied target rejected by db; retry without target: %s", action)
    try:
        with tx(kind) as conn:
            write(conn, actor_kind, actor_id, action, {"target_invalid": True}, "denied")
    except Exception:  # 記録の失敗で、拒否の応答を変えない
        log.exception("audit write failed for denied %s", action)
