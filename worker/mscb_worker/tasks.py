"""worker の仕事。AIエージェント（業務エージェント）として、エージェント用の接続で動く（AI機能詳細設計書 3章）。

- 認定票の作成（AI-04。PoC は規則でつくる）。申請のたびに。AIの停止中も規則の部分だけでつくる（12章）
- 認定票の時間切れ（MSCB_CERT_SHEET_WAIT_MIN 分たっても認定票ができない申請は、認定票なしで確認待ちに進める。SP-RT-02）
- 確認待ちの見回り（14日を超えた申請に印。自動では認めない。SP-RT-03）
- 操作ログの hash のつながりの確認（1日1回相当。ここでは毎回確かめ、結果だけを返す）
"""

from __future__ import annotations

import logging
from typing import Any

from mscb import audit, cert
from mscb.config import get_settings
from mscb.db import execute, rows, scalar, tx

log = logging.getLogger("mscb.worker")
AGENT_NAME = "mscb-worker"


class NotConfigured(RuntimeError):
    pass


def agent_id() -> str:
    with tx("agent") as conn:
        aid = scalar(conn, "SELECT id FROM agent_account WHERE name = :n AND enabled", n=AGENT_NAME)
    if aid is None:
        raise NotConfigured(f"エージェントのアカウント {AGENT_NAME} が無効か、ありません")
    return str(aid)


def make_sheets(aid: str, limit: int = 50) -> int:
    done = 0
    with tx("agent") as conn:
        ids = [
            str(r["id"])
            for r in rows(conn, "SELECT id FROM cert_request WHERE status = 'submitted' ORDER BY created_at LIMIT :n", n=limit)
        ]
    for rid in ids:
        try:
            with tx("agent") as conn:
                cert.write_sheet(conn, aid, rid)
            done += 1
        except Exception:  # 1件の失敗で、ほかの申請を止めない
            log.exception("sheet failed: %s", rid)
    return done


def timeout_unsheeted(aid: str) -> int:
    minutes = get_settings().cert_sheet_wait_min
    with tx("agent") as conn:
        ids = [
            str(r["id"])
            for r in rows(
                conn,
                "UPDATE cert_request SET status = 'waiting' WHERE status = 'submitted' AND sheet IS NULL "
                "AND created_at < now() - make_interval(mins => :m) RETURNING id",
                m=minutes,
            )
        ]
        for rid in ids:
            audit.write(conn, "agent", aid, "cert.sheet.timeout", {"request": rid})
    return len(ids)


def mark_stale(aid: str) -> int:
    days = get_settings().cert_stale_days
    with tx("agent") as conn:
        n = execute(
            conn,
            "UPDATE cert_request SET stale_marked_at = now() WHERE status = 'waiting' "
            "AND stale_marked_at IS NULL AND created_at < now() - make_interval(days => :d)",
            d=days,
        )
        if n:
            audit.write(conn, "agent", aid, "cert.stale_mark", {"count": n})
    return n


def audit_chain_ok() -> bool:
    with tx("agent") as conn:
        return scalar(conn, "SELECT audit_chain_broken()") is None


def run_once() -> dict[str, Any]:
    try:
        aid = agent_id()
    except NotConfigured:
        # 登録前の環境（空の preview など）では、毎分の失敗を繰り返さずに見送る。登録は scripts/mscb_ops.py add-agent
        log.warning("agent account %s is not configured; skipped", AGENT_NAME)
        return {"skipped": "agent_account_missing", "audit_chain_ok": audit_chain_ok()}

    out = {
        "sheets": make_sheets(aid),
        "sheet_timeouts": timeout_unsheeted(aid),
        "stale": mark_stale(aid),
        "audit_chain_ok": audit_chain_ok(),
    }
    if not out["audit_chain_ok"]:
        log.error("audit chain broken")
    return out
