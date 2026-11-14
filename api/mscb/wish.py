"""こうなりたい・導きの線（詳細仕様書 5章、AI-01）。

AIが決めるのは分野の並び・目標の灯・理由・題。分野の中で取る結晶と順番は規則で決める（SP-WS-03）。
AIが使えない・止められているときは、言葉と道の対応表（wish_rule）で提案する（SP-WS-10）。
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from sqlalchemy import Connection

import ai_port
from ai_port.checks import find_pii

from . import audit
from .board import latest_published, rule, snapshot
from .config import get_settings
from .db import execute, row, rows
from .errors import invalid

PROMPT = Path(__file__).resolve().parents[2] / "ai_port" / "prompts" / "wish" / "v1.md"
NOT_READ = (
    "なりたい姿から、進む領域を読み取れませんでした。「設計」「港湾」「所長」「研究」「BIM」など、"
    "進みたい方向の言葉を入れてください。"
)
REACHED = "この分野は、必要な灯がすでに灯っています。"


NUM = re.compile(r"\d+(?:\.\d+)?")


def valid_output(out: Any, field_ids: set[str], user_text: str) -> bool:
    """生成AIの出力の検査（AI機能詳細設計書 4章 ⑤・6.1）。規則だけで判定し、同じ入力には同じ結果を返す。

    型に合う／盤にある分野の番号／目標の灯は 1〜4 の整数（true は数にしない）／理由は 80 文字まで／
    題と理由に氏名・連絡先がない／題と理由の数値は、元の文にあるものだけ（数値の断定をしない）。
    """
    if not isinstance(out, dict):
        return False
    steps = out.get("steps")
    title = out.get("title")
    if not isinstance(title, str) or not isinstance(steps, list) or len(steps) > 6:
        return False
    given = set(NUM.findall(unicodedata.normalize("NFKC", user_text)))
    texts = [title]
    for x in steps:
        if not isinstance(x, dict) or not isinstance(x.get("field_id"), str) or x["field_id"] not in field_ids:
            return False
        lv, reason = x.get("target_light"), x.get("reason", "")
        if type(lv) is not int or not 1 <= lv <= 4 or not isinstance(reason, str) or len(reason) > 80:
            return False
        texts.append(reason)
    for t in texts:
        if find_pii(t) or not set(NUM.findall(unicodedata.normalize("NFKC", t))) <= given:
            return False
    return True


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKC", t).upper()


def rule_steps(conn: Connection, text: str) -> dict[str, Any] | None:
    t = _norm(text)
    best: tuple[int, int, dict[str, Any]] | None = None
    for g in rows(conn, "SELECT id, sort, keywords, title, steps FROM wish_rule ORDER BY sort"):
        hits = sum(1 for k in g["keywords"] if _norm(k) in t)
        if hits and (best is None or hits > best[0]):
            best = (hits, -g["sort"], g)
    if best is None:
        return None
    g = best[2]
    return {
        "title": g["title"],
        "steps": [{"field_id": s[0], "target_light": s[1], "reason": s[2] if len(s) > 2 else ""} for s in g["steps"]],
    }


def expand(conn: Connection, learner_id: str, plan: dict[str, Any]) -> dict[str, Any]:
    """分野ごとに、見えていて風化中でなく、灯が目標に届いていない結晶を、順番の若いほうから4個まで。全体で14個まで。"""
    cfg = rule(conn, "wish")
    max_steps = min(int(cfg["max_steps"]), get_settings().wish_max_steps)
    snap, _ = snapshot(conn, latest_published(conn))
    fields = {f["id"]: f for f in rows(conn, "SELECT id, area_id, name FROM field")}
    levels = {
        r["crystal_id"]: r["level"]
        for r in rows(conn, "SELECT crystal_id, level FROM v_light_level WHERE learner_id = :l", l=learner_id)
    }
    parts, seq = [], []
    for st in plan["steps"][:6]:
        f = fields.get(st["field_id"])
        if f is None:
            continue
        if f["area_id"] not in snap.areas:
            parts.append({"field_id": f["id"], "field_name": f["name"], "locked": True, "note": "未踏の領域", "todo": []})
            continue
        cands = rows(conn, "SELECT id, name, sort FROM crystal WHERE field_id = :f AND NOT deep ORDER BY sort", f=f["id"])
        todo = [c for c in cands if snap.items.get(c["id"]) == "normal" and levels.get(c["id"], 0) < st["target_light"]]
        todo = todo[: int(cfg["per_field"])]
        parts.append(
            {
                "field_id": f["id"],
                "field_name": f["name"],
                "target_light": st["target_light"],
                "reason": st.get("reason", "")[:80],
                "locked": False,
                "note": "" if todo else REACHED,
                "todo": [{"id": c["id"], "name": c["name"], "light": levels.get(c["id"], 0)} for c in todo],
            }
        )
        seq += [c["id"] for c in todo]
    return {"title": plan["title"], "parts": parts, "seq": seq[:max_steps]}


def propose(conn: Connection, learner_id: str, text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text or len(text) > 200:
        raise invalid("なりたい姿を、200文字までで入れてください。")
    s = get_settings()
    field_ids = {r["id"] for r in rows(conn, "SELECT id FROM field")}

    def valid(out: dict[str, Any]) -> bool:
        return valid_output(out, field_ids, text)

    def fallback() -> dict[str, Any]:
        return rule_steps(conn, text) or {"title": "", "steps": []}

    res = ai_port.run(
        conn,
        feature="wish",
        requester=("person", learner_id),
        user_text=text,
        payload={"fields": sorted(field_ids)},
        prompt=PROMPT.read_text(encoding="utf-8"),
        validate=valid,
        fallback=fallback,
        ai_enabled=s.ai_enabled,
        timeout_s=s.ai_timeout_s,
    )
    plan = res.output
    if not plan.get("steps"):
        result: dict[str, Any] = {"read": False, "message": NOT_READ, "parts": [], "seq": []}
    else:
        result = {"read": True, **expand(conn, learner_id, plan)}
    result |= {"method": res.method, "notice": res.notice}
    execute(
        conn,
        "INSERT INTO wish_route (person_id, input, result, method) VALUES (:p, :i, CAST(:r AS jsonb), :m) "
        "ON CONFLICT (person_id) DO UPDATE SET input = EXCLUDED.input, result = EXCLUDED.result, "
        "method = EXCLUDED.method, cleared_at = NULL, created_at = now()",
        p=learner_id,
        i=text,
        r=json.dumps(result, ensure_ascii=False),
        m=res.method,
    )
    audit.write(conn, "person", learner_id, "wish.propose", {"method": res.method, "read": result["read"]})
    return result


def latest(conn: Connection, learner_id: str) -> dict[str, Any] | None:
    r = row(conn, "SELECT input, result FROM wish_route WHERE person_id = :p AND cleared_at IS NULL", p=learner_id)
    return {"input": r["input"], **r["result"]} if r else None


def clear(conn: Connection, learner_id: str) -> None:
    # 削除の権限はアプリに与えないため、消した印を付ける（SP-WS-08）
    execute(conn, "UPDATE wish_route SET cleared_at = now() WHERE person_id = :p", p=learner_id)
    audit.write(conn, "person", learner_id, "wish.clear", {})
