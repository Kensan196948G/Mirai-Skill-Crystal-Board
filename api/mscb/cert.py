"""認定の儀（詳細仕様書 8章、詳細設計書 8.2）。申請 → 認定票 → 確認 → 認定または差し戻し の一本道。

灯をともせるのは人だけ。認めると、灯の履歴（light_record）への追記と申請の「認定」を1つのまとまりで行う。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import Connection

from . import audit
from .battle import level, prerequisite_gap
from .board import rule, visible_state
from .db import execute, row, rows, scalar
from .errors import AppError, conflict, forbidden, invalid, not_found
from .inputs import as_int

KIND_FOR_LIGHT = {1: "battle", 2: "practice", 3: "battle", 4: "teaching"}
LIGHT_NAMES = ["知識", "実践経験", "技能", "指導能力"]


def _clean(v: Any, limit: int) -> str:
    s = str(v or "").strip()
    if not s or len(s) > limit:
        raise invalid(f"実績の項目を、{limit}文字までで書いてください。")
    return s


def assignees(conn: Connection, req: dict[str, Any]) -> set[str]:
    """確かめる人。実務の実績は本人の上司、それ以外は分野の認定者（SP-RT-03）。本人は除く。"""
    # 在籍中で、いまも上司・専門者の役割を持つ人だけを数える（退職者や役割を外した人は担当にしない）
    active = (
        "EXISTS (SELECT 1 FROM person p WHERE p.id = {col} AND p.status = 'active') AND EXISTS (SELECT 1 FROM "
        "role_assignment r WHERE r.person_id = {col} AND r.role = '{role}' AND r.revoked_at IS NULL)"
    )
    if req["kind"] == "practice":
        ids = rows(
            conn,
            "SELECT s.supervisor_id AS id FROM supervisor s WHERE s.learner_id = :l AND s.revoked_at IS NULL AND "
            + active.format(col="s.supervisor_id", role="supervisor"),
            l=req["learner_id"],
        )
    else:
        ids = rows(
            conn,
            "SELECT c.person_id AS id FROM certifier c JOIN crystal x ON x.field_id = c.field_id "
            "WHERE x.id = :c AND c.revoked_at IS NULL AND " + active.format(col="c.person_id", role="expert"),
            c=req["crystal_id"],
        )
    return {str(r["id"]) for r in ids} - {str(req["learner_id"])}


def create(conn: Connection, learner_id: str, body: dict[str, Any]) -> dict[str, Any]:
    crystal_id = str(body.get("crystal_id") or "")
    light = as_int(body.get("light") or 0, 0, 4, "申請できる結晶と灯を確かめてください。")
    if light not in KIND_FOR_LIGHT or visible_state(conn, crystal_id) != "normal":
        raise invalid("申請できる結晶と灯を確かめてください。")
    kind = KIND_FOR_LIGHT[light]
    lv = level(conn, learner_id, crystal_id)
    if lv >= light:
        raise conflict("already_lit")
    if lv != light - 1:
        raise conflict("not_next_light")
    # 前提の灯（§4.2 の決定）: 段階と前提を持つ技は、前提 P の「P の段階と同じ番号の灯」がそろうまで申請できない
    # （決定 2026-11-18。戦いの挑戦ロックと同じ規則を、申請にも広げた）。段階・前提の無い結晶は従来どおり通す
    gap = prerequisite_gap(conn, learner_id, crystal_id)
    if gap is not None:
        need = int(gap["need"])
        light_name = LIGHT_NAMES[need - 1] if 1 <= need <= 4 else "灯"
        raise AppError(409, "prerequisite_missing", f"前提「{gap['name']}」の{light_name}の灯がともると申請できます。")
    evidence: dict[str, Any]
    if kind == "battle":
        run_ids = body.get("run_ids") or []
        if not isinstance(run_ids, list) or not run_ids or len(run_ids) > 20:
            raise invalid("勝った戦いの記録を選んでください。")
        runs = rows(
            conn,
            "SELECT r.id, r.status, r.learner_id, d.crystal_id, d.light FROM battle_run r "
            "JOIN battle_def d ON d.id = r.battle_id AND d.version = r.battle_version "
            "WHERE r.id = ANY(CAST(:ids AS uuid[]))",
            ids=[str(x) for x in run_ids],
        )
        if len(runs) != len(set(map(str, run_ids))) or any(
            str(r["learner_id"]) != learner_id or r["status"] != "won" or r["crystal_id"] != crystal_id or r["light"] != light
            for r in runs
        ):
            raise invalid("この結晶と灯に勝った、自分の戦いの記録だけを添えられます。")
        # 認定・差し戻し・取り下げの済んだ申請に使った記録は、もう一度は使えない（差し戻しのあとは挑み直す）
        if scalar(
            conn,
            "SELECT 1 FROM cert_request WHERE learner_id = :l AND status IN ('certified','returned','withdrawn') "
            "AND evidence->'run_ids' ?| CAST(:ids AS text[])",
            l=learner_id,
            ids=[str(r["id"]) for r in runs],
        ):
            raise invalid("この戦いの記録は、前の申請で使いました。もう一度挑んでから申請してください。")
        evidence = {"run_ids": sorted(str(r["id"]) for r in runs)}
    elif kind == "practice":
        evidence = {
            "period": _clean(body.get("period"), 50),
            "site": _clean(body.get("site"), 100),
            "did": _clean(body.get("did"), 400),
            "verifier": _clean(body.get("verifier"), 50),
        }
    else:
        people = as_int(body.get("people") or 0, 0, 1_000_000)
        if not 1 <= people <= 1000:
            raise invalid("教えた相手の人数を確かめてください。")
        evidence = {"period": _clean(body.get("period"), 50), "people": people, "did": _clean(body.get("did"), 400)}

    open_req = row(
        conn,
        "SELECT id, evidence FROM cert_request WHERE learner_id = :l AND crystal_id = :c AND light = :g "
        "AND status IN ('submitted','waiting') FOR UPDATE",
        l=learner_id,
        c=crystal_id,
        g=light,
    )
    if open_req is not None:
        # 同じ対象に確認待ちの申請があるあいだは、新しい申請をつくらない。勝った記録は、申請に追加する（SP-BT-03）
        if kind != "battle":
            raise conflict(message="同じ灯の申請が、確認を待っています。")
        merged = sorted(set(open_req["evidence"].get("run_ids", [])) | set(evidence["run_ids"]))
        execute(
            conn,
            "UPDATE cert_request SET evidence = CAST(:e AS jsonb) WHERE id = :i",
            e=json.dumps({"run_ids": merged}),
            i=open_req["id"],
        )
        audit.write(conn, "person", learner_id, "cert.request.append", {"request": str(open_req["id"])})
        return get(conn, str(open_req["id"]))
    rid = scalar(
        conn,
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
        "VALUES (:l, :c, :g, :k, CAST(:e AS jsonb), :l) RETURNING id",
        l=learner_id,
        c=crystal_id,
        g=light,
        k=kind,
        e=json.dumps(evidence, ensure_ascii=False),
    )
    req = row(conn, "SELECT * FROM cert_request WHERE id = :i", i=rid)
    assert req is not None
    if not assignees(conn, req):
        # 表にない分野、または確かめる人が本人だけのときは、管理者に知らせる（SP-RT-03）。PoC は操作ログの印
        audit.write(conn, "system", "mscb", "cert.no_assignee", {"request": str(rid), "crystal": crystal_id})
    audit.write(conn, "person", learner_id, "cert.request", {"request": str(rid), "crystal": crystal_id, "light": light})
    return get(conn, str(rid))


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


def get(conn: Connection, rid: str) -> dict[str, Any]:
    r = row(
        conn,
        "SELECT q.*, c.name AS crystal_name, p.display_name AS learner_name FROM cert_request q "
        "JOIN crystal c ON c.id = q.crystal_id JOIN person p ON p.id = q.learner_id "
        "WHERE q.id = CAST(:i AS uuid)",
        i=rid,
    )
    if r is None:
        raise not_found()
    return {
        "id": str(r["id"]),
        "learner_id": str(r["learner_id"]),
        "learner_name": r["learner_name"],
        "crystal_id": r["crystal_id"],
        "crystal_name": r["crystal_name"],
        "light": r["light"],
        "light_name": LIGHT_NAMES[r["light"] - 1],
        "kind": r["kind"],
        "evidence": r["evidence"],
        "status": r["status"],
        "sheet": r["sheet"],
        "return_reason": r["return_reason"],
        "decided_at": _iso(r["decided_at"]),
        "created_at": _iso(r["created_at"]),
        "stale": r["stale_marked_at"] is not None,
    }


def list_for(conn: Connection, person_id: str, roles: frozenset[str], scope: str) -> list[dict[str, Any]]:
    if scope == "mine":
        ids = rows(conn, "SELECT id FROM cert_request WHERE learner_id = :p ORDER BY created_at DESC LIMIT 200", p=person_id)
        return [get(conn, str(r["id"])) for r in ids]
    # 自分が確かめる申請だけ（FR-RT-01）
    cands = rows(conn, "SELECT * FROM cert_request WHERE status IN ('submitted','waiting') ORDER BY created_at")
    out = []
    for c in cands:
        if person_id in assignees(conn, c) and _role_fits(c, roles):
            out.append(get(conn, str(c["id"])))
    return out


def _role_fits(req: dict[str, Any], roles: frozenset[str]) -> bool:
    # 2つめ（実践経験）は上司、1・3・4つめは専門者（SP-LT-01）
    return ("supervisor" in roles) if req["kind"] == "practice" else ("expert" in roles)


def can_read(conn: Connection, req: dict[str, Any], person_id: str, roles: frozenset[str]) -> bool:
    if str(req["learner_id"]) == person_id:
        return True
    return person_id in assignees(conn, req) and _role_fits(req, roles)


def _lock_for_decision(conn: Connection, rid: str, person_id: str, roles: frozenset[str]) -> dict[str, Any]:
    req = row(conn, "SELECT * FROM cert_request WHERE id = CAST(:i AS uuid) FOR UPDATE", i=rid)
    if req is None:
        raise not_found()
    if str(req["learner_id"]) == person_id:
        raise forbidden("self_certify")
    if person_id not in assignees(conn, req) or not _role_fits(req, roles):
        raise forbidden()
    if req["status"] != "waiting":
        raise conflict(message="確認待ちの申請だけを、確かめられます。")
    return req


def certify(conn: Connection, rid: str, person_id: str, roles: frozenset[str]) -> dict[str, Any]:
    req = _lock_for_decision(conn, rid, person_id, roles)
    lv = level(conn, str(req["learner_id"]), req["crystal_id"])
    if lv != req["light"] - 1:
        raise conflict("not_next_light")
    execute(
        conn,
        "INSERT INTO light_record (learner_id, crystal_id, light, kind, request_id, certified_by) "
        "VALUES (:l, :c, :g, :k, :r, :p)",
        l=req["learner_id"],
        c=req["crystal_id"],
        g=req["light"],
        k=req["kind"],
        r=req["id"],
        p=person_id,
    )
    execute(
        conn,
        "UPDATE cert_request SET status = 'certified', decided_by = :p, decided_at = now() WHERE id = :r",
        p=person_id,
        r=req["id"],
    )
    audit.write(
        conn,
        "person",
        person_id,
        "cert.certify",
        {"request": rid, "learner": str(req["learner_id"]), "crystal": req["crystal_id"], "light": req["light"]},
    )
    return get(conn, rid)


def send_back(conn: Connection, rid: str, person_id: str, roles: frozenset[str], reason: str) -> dict[str, Any]:
    reason = (reason or "").strip()
    if not reason or len(reason) > 400:
        raise invalid("差し戻しの理由を、400文字までで書いてください。")
    req = _lock_for_decision(conn, rid, person_id, roles)
    execute(
        conn,
        "UPDATE cert_request SET status = 'returned', decided_by = :p, decided_at = now(), return_reason = :why WHERE id = :r",
        p=person_id,
        why=reason,
        r=req["id"],
    )
    audit.write(conn, "person", person_id, "cert.return", {"request": rid})
    return get(conn, rid)


def withdraw(conn: Connection, rid: str, person_id: str) -> dict[str, Any]:
    req = row(conn, "SELECT * FROM cert_request WHERE id = CAST(:i AS uuid) FOR UPDATE", i=rid)
    if req is None or str(req["learner_id"]) != person_id:
        raise not_found()
    if req["status"] not in ("submitted", "waiting"):
        raise conflict(message="確認を待っている申請だけを、取り下げられます。")
    execute(conn, "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=req["id"])
    audit.write(conn, "person", person_id, "cert.withdraw", {"request": rid})
    return get(conn, rid)


# ===== 認定票（AI-04。PoC は規則でつくる） =====


def build_sheet(conn: Connection, req: dict[str, Any]) -> dict[str, Any]:
    """記録と判定基準の照合を1枚にまとめる。手数、構えに合った技の回数、基準書・助太刀の回数、残った品質は規則で数える。"""
    crit = rule(conn, "cert_sheet")
    checks: list[dict[str, Any]] = []
    if req["kind"] == "battle":
        runs = rows(
            conn,
            "SELECT state FROM battle_run WHERE id = ANY(CAST(:ids AS uuid[])) AND status = 'won'",
            ids=req["evidence"].get("run_ids", []),
        )
        best = max(runs, key=lambda r: (r["state"]["quality"], r["state"]["matched"]), default=None)
        if best is None:
            checks.append({"criterion": "勝った戦いの記録がある", "met": False, "basis": "記録が見つかりません"})
            summary = "勝った戦いの記録が見つかりません。"
        else:
            s = best["state"]
            turns = int(s["turn"]) + 1
            ratio = s["matched"] / turns
            cb = crit["battle"]
            quality = max(0, s["quality"])
            checks += [
                {
                    "criterion": f"残った品質が {cb['min_quality']} 以上",
                    "met": s["quality"] >= cb["min_quality"],
                    "basis": f"品質 {quality}",
                },
                {
                    "criterion": f"構えに合った技の割合が {int(cb['min_match_ratio'] * 100)}% 以上",
                    "met": ratio >= cb["min_match_ratio"],
                    "basis": f"{s['matched']} / {turns} 手",
                },
                {
                    "criterion": f"助太刀を使っていない（{crit['battle']['ally_note']}）",
                    "met": s["ally_used"] == 0,
                    "basis": f"助太刀 {s['ally_used']} 回、基準書 {s['book_used']} 回",
                },
            ]
            summary = (
                f"勝った記録 {len(runs)} 件のうち最もよいもの: {turns} 手、構えに合った技 {s['matched']} 回、品質 {quality}。"
            )
    else:
        ev = req["evidence"]
        keys = ("period", "site", "did", "verifier") if req["kind"] == "practice" else ("period", "people", "did")
        checks.append(
            {
                "criterion": "実績の項目がそろっている",
                "met": all(ev.get(k) for k in keys),
                "basis": "、".join(k for k in keys if ev.get(k)),
            }
        )
        summary = "実績の申請です。内容は、確かめる人が本人や現場に確認してください。"
    ok = all(c["met"] for c in checks)
    return {
        "summary": summary,
        "checks": checks,
        "recommendation": "妥当" if ok else "要確認",
        "reason": "判定基準をすべて満たしています。" if ok else "満たしていない判定基準があります。",
        "method": "rule",
        "note": "AIの推奨は判断の材料です。推奨と違う判断をしてよい。",
    }


def write_sheet(conn: Connection, agent_id: str, rid: str, sheet: dict[str, Any] | None = None) -> dict[str, Any]:
    """エージェントが認定票を書き、確認待ちに進める（submitted → waiting だけ。灯は確定しない）。"""
    req = row(conn, "SELECT * FROM cert_request WHERE id = CAST(:i AS uuid)", i=rid)
    if req is None:
        raise not_found()
    if req["status"] != "submitted":
        raise conflict(message="認定票を書けるのは、申請済みの申請だけです。")
    sheet = sheet or build_sheet(conn, req)
    if not isinstance(sheet, dict):
        raise invalid("認定票の型を確かめてください。")
    if sheet.get("recommendation") not in ("妥当", "要確認") or not isinstance(sheet.get("checks"), list):
        raise invalid("認定票の型を確かめてください。")
    n = execute(
        conn,
        "UPDATE cert_request SET sheet = CAST(:s AS jsonb), status = 'waiting' "
        "WHERE id = CAST(:i AS uuid) AND status = 'submitted'",
        s=json.dumps(sheet, ensure_ascii=False),
        i=rid,
    )
    if n != 1:
        raise AppError(409, "conflict")
    audit.write(conn, "agent", agent_id, "cert.sheet.write", {"request": rid, "recommendation": sheet["recommendation"]})
    return {"id": rid, "status": "waiting", "sheet": sheet}
