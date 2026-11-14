"""ai-port: 生成AIにつなぐ、ただ1つの場所（P-06、IF-03）。

入力の検査とマスキング、出力の検査、停止スイッチ、記録（ai_call）をここで行う。
使う生成AIは未決（O-04、O-21）のため、PoC の提供元は "none"（呼び出すと Unavailable）。
利用者に見せる機能は、AIが使えないとき・止められているとき、決められた規則に切り替える（AR-09、SP-AD-07）。
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import Connection, text

from .checks import find_pii, mask

NOTICE_STOPPED = "AIの機能は、管理者が止めています。決められた規則で提案します。"
NOTICE_RULE = "決められた規則で提案しました。"


class Unavailable(Exception):
    pass


class Provider(Protocol):
    name: str

    def complete(self, feature: str, prompt: str, payload: dict[str, Any], timeout_s: int) -> dict[str, Any]: ...


class NoneProvider:
    """会社が認めた生成AIが決まるまでの提供元。常に Unavailable を返し、規則に切り替えさせる。"""

    name = "none"

    def complete(self, feature: str, prompt: str, payload: dict[str, Any], timeout_s: int) -> dict[str, Any]:
        raise Unavailable("承認された生成AIが未設定です（O-04）")


def provider() -> Provider:
    name = os.environ.get("MSCB_AI_PROVIDER", "none")
    if name != "none":
        # 未承認の提供元を、設定だけで有効にしない
        raise RuntimeError(f"MSCB_AI_PROVIDER={name} は実装されていません")
    return NoneProvider()


@dataclass
class Result:
    method: str  # "ai" | "rule"
    output: dict[str, Any]
    notice: str
    reason: str


def masked(v: Any) -> Any:
    """入れ子の値の文字をすべて伏せる（記録用）。"""
    if isinstance(v, str):
        return mask(v)
    if isinstance(v, dict):
        return {str(k): masked(x) for k, x in v.items()}
    if isinstance(v, list):
        return [masked(x) for x in v]
    return v


def switch_on(conn: Connection, feature: str, ai_enabled: bool) -> bool:
    if not ai_enabled:
        return False
    rows = conn.execute(text("SELECT feature, enabled FROM ai_switch WHERE feature IN ('all', :f)"), {"f": feature}).all()
    states = {r[0]: r[1] for r in rows}
    return states.get("all", True) and states.get(feature, True)


def _log(
    conn: Connection,
    feature: str,
    requester: tuple[str, str],
    summary: str,
    prov: str,
    result: str,
    reason: str | None,
    output: dict[str, Any] | None,
) -> None:
    conn.execute(
        text(
            "INSERT INTO ai_call (feature, requester_kind, requester_ref, input_hash, input_summary, provider, "
            "result, reason, output) VALUES (:f, :rk, :rr, :h, :s, :p, :res, :why, CAST(:o AS jsonb))"
        ),
        {
            "f": feature,
            "rk": requester[0],
            "rr": requester[1],
            "h": hashlib.sha256(summary.encode()).hexdigest(),
            "s": summary[:200],
            "p": prov,
            "res": result,
            "why": reason,
            "o": json.dumps(output, ensure_ascii=False) if output is not None else None,
        },
    )


def run(
    conn: Connection,
    *,
    feature: str,
    requester: tuple[str, str],
    user_text: str,
    payload: dict[str, Any],
    prompt: str,
    validate: Callable[[dict[str, Any]], bool],
    fallback: Callable[[], dict[str, Any]],
    ai_enabled: bool,
    timeout_s: int,
) -> Result:
    """依頼 → 入力の検査 → 組み立て → 生成AI → 出力の検査 → 反映。失敗・停止のときは規則に切り替える。"""
    pii = find_pii(user_text)
    safe_text = mask(user_text) if pii else user_text
    summary = f"{feature}: len={len(user_text)} pii={','.join(pii) or '-'}"
    prov = provider()
    if not switch_on(conn, feature, ai_enabled):
        out = fallback()
        _log(conn, feature, requester, summary, prov.name, "fallback", "switch_off", None)
        return Result("rule", out, NOTICE_STOPPED, "switch_off")
    try:
        got: Any = prov.complete(feature, prompt, payload | {"text": safe_text}, timeout_s)
    except Unavailable as e:
        out = fallback()
        _log(conn, feature, requester, summary, prov.name, "fallback", f"unavailable: {e}", None)
        return Result("rule", out, NOTICE_RULE, "unavailable")
    except Exception as e:  # 生成AIの失敗で、学びを止めない（AP-08）
        out = fallback()
        _log(conn, feature, requester, summary, prov.name, "error", type(e).__name__, None)
        return Result("rule", out, NOTICE_RULE, "error")
    try:
        passed = validate(got)
    except Exception:  # 型の外れた出力で検査が例外を出しても、規則に切り替える（4章⑤・AP-08）
        passed = False
    if not passed:
        out = fallback()
        # 不合格の出力には氏名や連絡先が混じりうる。記録には伏せた形だけを残す（10章「記録には、氏名を入れない」）
        _log(conn, feature, requester, summary, prov.name, "fallback", "output_check_failed", masked(got))
        return Result("rule", out, NOTICE_RULE, "output_check_failed")
    _log(conn, feature, requester, summary, prov.name, "ok", None, got)
    return Result("ai", got, "", "ok")
