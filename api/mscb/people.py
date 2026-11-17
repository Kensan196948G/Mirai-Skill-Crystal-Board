"""自分（同意・登録項目・設定・公開の設定）、師匠を探す、技術の見取り図、管理（役割・認定者・操作ログ・AIの停止・誤りの報告）。"""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Any

from sqlalchemy import Connection

from . import audit
from .board import latest_published, rule, snapshot
from .config import get_settings
from .db import execute, row, rows, scalar
from .errors import conflict, invalid, not_found
from .inputs import as_int

ROLES = ("learner", "supervisor", "expert", "exec", "admin")
NO_MENTOR = "一致する相談先が見つかりませんでした。工法や試験の名前など、技の言葉を入れて探してください。"
RISK = {"lack": "不足", "solo": "特定の1名に依存", "flow": "継承が進行中", "ok": "保有"}


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


# ===== 自分 =====


def me(conn: Connection, person_id: str, roles: frozenset[str], consent_ok: bool) -> dict[str, Any]:
    p = row(conn, "SELECT display_name, dept, section_id FROM person WHERE id = :i", i=person_id)
    st = row(conn, "SELECT sound, reduce_motion, use_focus FROM user_settings WHERE person_id = :i", i=person_id)
    latest = scalar(conn, "SELECT max(version) FROM consent_text")
    out: dict[str, Any] = {
        "id": person_id,
        "display_name": p["display_name"] if p else "",
        "dept": p["dept"] if p else None,
        "section_id": p["section_id"] if p else None,
        "roles": sorted(roles),
        "consent_required": not consent_ok,
        "consent_version": latest,
        "settings": st or {"sound": rule(conn, "defaults")["sound"], "reduce_motion": False, "use_focus": True},
    }
    if "learner" in roles and consent_ok:
        out["profile"] = row(conn, "SELECT major, sites, years FROM self_profile WHERE person_id = :i", i=person_id)
    return out


def consent_text(conn: Connection) -> dict[str, Any]:
    r = row(conn, "SELECT version, body FROM consent_text ORDER BY version DESC LIMIT 1")
    if r is None:
        raise not_found()
    return r


def agree(conn: Connection, person_id: str, version: int) -> None:
    latest = scalar(conn, "SELECT max(version) FROM consent_text")
    if version != latest:
        raise conflict(message="同意の文面が新しくなりました。読み直してから同意してください。")
    execute(
        conn,
        "INSERT INTO consent (person_id, text_version) VALUES (:p, :v) "
        "ON CONFLICT (person_id, text_version) DO UPDATE SET agreed_at = now(), withdrawn_at = NULL",
        p=person_id,
        v=version,
    )
    audit.write(conn, "person", person_id, "consent.agree", {"version": version})


def put_profile(conn: Connection, person_id: str, body: dict[str, Any]) -> None:
    major = str(body.get("major") or "").strip() or None
    sites = as_int(body["sites"], -1_000_000, 1_000_000) if body.get("sites") not in (None, "") else None
    years = as_int(body["years"], -1_000_000, 1_000_000) if body.get("years") not in (None, "") else None
    if (
        (major and len(major) > 100)
        or (sites is not None and not 0 <= sites <= 1000)
        or (years is not None and not 0 <= years <= 80)
    ):
        raise invalid()
    execute(
        conn,
        "INSERT INTO self_profile (person_id, major, sites, years) VALUES (:p, :m, :s, :y) "
        "ON CONFLICT (person_id) DO UPDATE SET major = :m, sites = :s, years = :y, updated_at = now()",
        p=person_id,
        m=major,
        s=sites,
        y=years,
    )
    audit.write(conn, "person", person_id, "profile.write", {})


def put_settings(conn: Connection, person_id: str, body: dict[str, Any]) -> dict[str, Any]:
    vals = {k: body.get(k) for k in ("sound", "reduce_motion", "use_focus")}
    if any(not isinstance(v, bool) for v in vals.values()):
        raise invalid("音、動きを抑える、集中の輪は、入か切で指定してください。")
    execute(
        conn,
        "INSERT INTO user_settings (person_id, sound, reduce_motion, use_focus) VALUES (:p, :s, :r, :f) "
        "ON CONFLICT (person_id) DO UPDATE SET sound = :s, reduce_motion = :r, use_focus = :f, updated_at = now()",
        p=person_id,
        s=vals["sound"],
        r=vals["reduce_motion"],
        f=vals["use_focus"],
    )
    return vals


def put_mentor_profile(conn: Connection, person_id: str, body: dict[str, Any]) -> dict[str, Any]:
    tags = body.get("tags") or []
    if not isinstance(tags, list) or len(tags) > 30 or any(not isinstance(t, str) or not 1 <= len(t.strip()) <= 30 for t in tags):
        raise invalid("公開する言葉は、30文字までを30個まで入れてください。")
    public = bool(body.get("public"))
    years = body.get("years")
    if years is not None and (isinstance(years, bool) or not isinstance(years, int) or not 0 <= years <= 80):
        raise invalid()
    clean = sorted({unicodedata.normalize("NFKC", t.strip()) for t in tags})
    execute(
        conn,
        "INSERT INTO mentor_profile (person_id, public, years, tags) VALUES (:p, :pub, :y, :t) "
        "ON CONFLICT (person_id) DO UPDATE SET public = :pub, years = :y, tags = :t, updated_at = now()",
        p=person_id,
        pub=public,
        y=years,
        t=clean,
    )
    audit.write(conn, "person", person_id, "mentor_profile.write", {"public": public, "tags": len(clean)})
    return {"public": public, "years": years, "tags": clean}


# ===== 師匠を探す（7章）。AIに氏名を渡さず、データベースの検索で行う（AR-07） =====


def search_mentors(conn: Connection, q: str) -> dict[str, Any]:
    q = (q or "").strip()
    if not q or len(q) > 200:
        raise invalid("探したい技の言葉を、200文字までで入れてください。")
    t = unicodedata.normalize("NFKC", q).upper()
    cands = rows(
        conn,
        "SELECT p.id, p.display_name, p.dept, m.years, m.tags FROM mentor_profile m "
        "JOIN person p ON p.id = m.person_id WHERE m.public AND p.status = 'active'",
    )
    scored = []
    for c in cands:
        hit = [g for g in c["tags"] if unicodedata.normalize("NFKC", g).upper() in t]
        if hit:
            scored.append((sum(len(h) for h in hit), c, hit))
    scored.sort(key=lambda x: (-x[0], x[1]["display_name"]))
    res = [
        {"id": str(c["id"]), "name": c["display_name"], "dept": c["dept"], "years": c["years"], "hit": hit, "badge": "公開を承諾"}
        for _, c, hit in scored[:3]
    ]
    return {"results": res, "message": "" if res else NO_MENTOR}


# ===== 技術の見取り図（10章）。個人を出さない =====


def risk_of(ex: int, lr: int) -> str:
    return "lack" if ex == 0 else "solo" if ex == 1 else "flow" if lr >= 2 else "ok"


STAGE_LABELS = {1: "Lv1 基本", 2: "Lv2 専門", 3: "Lv3 高度", 4: "Lv4 深層"}
# 集計セルの人数がこれ未満なら、個人が分からないよう人数を渡さない（0 名はそのまま）。
# PoC では固定値。現場の運用で変える必要が出たら、設定値に上げる。
MIN_CELL_PEOPLE = 3


def _cell_people(count: int, min_cell: int) -> tuple[int | None, bool]:
    """集計セルの人数。少人数（0 より多く min_cell 未満）は、個人が分からないよう人数を渡さない。

    0 名は「その本部・段階に該当する人がいない」だけなので、そのまま 0 を返す。
    """
    if 0 < count < max(min_cell, 1):
        return None, True
    return count, False


def _section_stage_matrix(conn: Connection, min_cell: int) -> dict[str, Any] | None:
    """本部（技の主たる本部）× 段階の人数。個人は出さず、灯が 1 つ以上ある人を数える。"""
    no = latest_published(conn)
    crystals = {
        (str(r["section_id"]), int(r["stage"])): int(r["crystals"])
        for r in rows(
            conn,
            "SELECT fs.section_id AS section_id, bvi.stage AS stage, count(*)::int AS crystals "
            "FROM board_version_item bvi "
            "JOIN crystal c ON c.id = bvi.crystal_id "
            "JOIN field_section fs ON fs.field_id = c.field_id AND fs.is_primary "
            "WHERE bvi.version_no = :v AND bvi.stage IS NOT NULL GROUP BY 1, 2",
            v=no,
        )
    }
    if not crystals:
        return None
    people = {
        (str(r["section_id"]), int(r["stage"])): int(r["people"])
        for r in rows(
            conn,
            "SELECT fs.section_id AS section_id, bvi.stage AS stage, count(DISTINCT l.learner_id)::int AS people "
            "FROM board_version_item bvi "
            "JOIN crystal c ON c.id = bvi.crystal_id "
            "JOIN field_section fs ON fs.field_id = c.field_id AND fs.is_primary "
            "JOIN v_light_level l ON l.crystal_id = bvi.crystal_id AND l.level >= 1 "
            "WHERE bvi.version_no = :v AND bvi.stage IS NOT NULL "
            "AND l.learner_id IN (SELECT person_id FROM v_map_population) GROUP BY 1, 2",
            v=no,
        )
    }
    sections = rows(conn, "SELECT id, name, color, sort FROM section ORDER BY sort, id")
    cells = []
    for s in sections:
        for stage in (1, 2, 3, 4):
            if (str(s["id"]), stage) not in crystals:
                continue
            shown, suppressed = _cell_people(people.get((str(s["id"]), stage), 0), min_cell)
            cells.append(
                {
                    "section_id": s["id"],
                    "stage": stage,
                    "people": shown,
                    "suppressed": suppressed,
                    "crystals": crystals[(str(s["id"]), stage)],
                }
            )
    return {
        "stages": [{"stage": k, "label": v} for k, v in STAGE_LABELS.items()],
        "sections": sections,
        "cells": cells,
    }


def _person_section_stage_matrix(conn: Connection, min_cell: int) -> dict[str, Any] | None:
    """所属本部（person.section_id）× 段階の人数。段階の技に灯を 1 つ以上持つ人を数える。"""
    no = latest_published(conn)
    stages = [
        int(r["stage"])
        for r in rows(
            conn, "SELECT DISTINCT stage FROM board_version_item WHERE version_no = :v AND stage IS NOT NULL ORDER BY stage", v=no
        )
    ]
    if not stages:
        return None
    if not scalar(
        conn,
        "SELECT count(*) FROM v_map_population pop JOIN person p ON p.id = pop.person_id WHERE p.section_id IS NOT NULL",
    ):
        return None
    counts = {
        (str(r["section_id"]), int(r["stage"])): int(r["people"])
        for r in rows(
            conn,
            "SELECT p.section_id AS section_id, bvi.stage AS stage, count(DISTINCT l.learner_id)::int AS people "
            "FROM board_version_item bvi "
            "JOIN v_light_level l ON l.crystal_id = bvi.crystal_id AND l.level >= 1 "
            "JOIN v_map_population pop ON pop.person_id = l.learner_id "
            "JOIN person p ON p.id = l.learner_id "
            "WHERE bvi.version_no = :v AND bvi.stage IS NOT NULL AND p.section_id IS NOT NULL "
            "GROUP BY p.section_id, bvi.stage",
            v=no,
        )
    }
    sections = rows(conn, "SELECT id, name, color, sort FROM section ORDER BY sort, id")
    cells = []
    for s in sections:
        for stage in stages:
            shown, suppressed = _cell_people(counts.get((str(s["id"]), stage), 0), min_cell)
            cells.append(
                {
                    "section_id": s["id"],
                    "stage": stage,
                    "people": shown,
                    "suppressed": suppressed,
                }
            )
    return {
        "stages": [{"stage": stage, "label": STAGE_LABELS.get(stage, f"Lv{stage}")} for stage in stages],
        "sections": sections,
        "cells": cells,
    }


def map_view(conn: Connection) -> dict[str, Any]:
    s = get_settings()
    snap, _ = snapshot(conn, latest_published(conn))
    visible = {cid for cid, st in snap.items.items() if st in ("normal", "fading")}
    counts = {r["crystal_id"]: r for r in rows(conn, "SELECT crystal_id, ex, lr, population FROM v_map_counts")}
    population = next(iter(counts.values()))["population"] if counts else 0
    includes_dummy = False
    if population < max(s.map_min_people, 1):
        if not s.map_dummy_enabled:
            return {"available": False, "message": "集計できる人数に達していません。", "population_ok": False}
        # 実証実験では、仮データを混ぜた集計を出し、その旨を示す（A-07、SP-MP-06）
        dummy = {r["crystal_id"]: r for r in rows(conn, "SELECT crystal_id, ex, lr FROM map_dummy")}
        includes_dummy = True
        merged = {
            cid: {
                "ex": dummy.get(cid, {"ex": 0})["ex"] + counts.get(cid, {"ex": 0})["ex"],
                "lr": dummy.get(cid, {"lr": 0})["lr"] + counts.get(cid, {"lr": 0})["lr"],
            }
            for cid in visible
        }
    else:
        merged = {cid: {"ex": counts.get(cid, {"ex": 0})["ex"], "lr": counts.get(cid, {"lr": 0})["lr"]} for cid in visible}
    # 本部×段階。仮データのときは人数を出さない（個人を特定できない形で数えるため）
    min_cell = MIN_CELL_PEOPLE
    matrix = None
    matrix_note = ""
    if includes_dummy:
        matrix_note = "仮データを含むときは、本部×段階の人数は出しません。"
    else:
        matrix = _section_stage_matrix(conn, min_cell)
        if matrix is None:
            matrix_note = "段階を持つ版が公開されると、本部×段階の人数が出ます。"
        elif any(c["suppressed"] for c in matrix["cells"]):
            matrix_note = f"少人数（{min_cell}名未満）のセルは — で示します。"
    person_matrix = None
    person_matrix_note = ""
    if includes_dummy:
        person_matrix_note = "仮データを含むときは、所属本部×段階の人数は出しません。"
    elif matrix is None:
        person_matrix_note = "段階を持つ版が公開されると、所属本部×段階の人数が出ます。"
    else:
        person_matrix = _person_section_stage_matrix(conn, min_cell)
        if person_matrix is None:
            person_matrix_note = "所属本部が未設定のため、所属本部×段階の人数は出せません。"
        elif any(c["suppressed"] for c in person_matrix["cells"]):
            person_matrix_note = f"少人数（{min_cell}名未満）のセルは — で示します。"
    names = {
        r["id"]: r
        for r in rows(conn, "SELECT c.id, c.name, f.name AS field_name FROM crystal c JOIN field f ON f.id = c.field_id")
    }
    items = sorted(
        (
            {
                "crystal_id": cid,
                "name": names[cid]["name"],
                "field_name": names[cid]["field_name"],
                "ex": v["ex"],
                "lr": v["lr"],
                "risk": risk_of(v["ex"], v["lr"]),
            }
            for cid, v in merged.items()
        ),
        key=lambda x: (x["field_name"], x["name"]),
    )
    summary = {k: sum(1 for i in items if i["risk"] == k) for k in RISK}
    return {
        "available": True,
        "includes_dummy": includes_dummy,
        "notice": "仮データを含みます" if includes_dummy else "",
        "labels": RISK,
        "summary": summary,
        "items": items,
        "matrix": matrix,
        "matrix_note": matrix_note,
        "person_matrix": person_matrix,
        "person_matrix_note": person_matrix_note,
    }


# ===== 管理（12章） =====


def people(conn: Connection) -> list[dict[str, Any]]:
    ps = rows(conn, "SELECT id, display_name, dept, status, email FROM person ORDER BY display_name")
    for p in ps:
        p["id"] = str(p["id"])
        p["roles"] = [
            r["role"]
            for r in rows(
                conn, "SELECT role FROM role_assignment WHERE person_id = :i AND revoked_at IS NULL ORDER BY role", i=p["id"]
            )
        ]
    return ps


def set_roles(conn: Connection, admin_id: str, person_id: str, add: list[str], remove: list[str]) -> list[str]:
    if any(r not in ROLES for r in [*add, *remove]):
        raise invalid("役割を確かめてください。")
    if not scalar(conn, "SELECT 1 FROM person WHERE id = CAST(:i AS uuid)", i=person_id):
        raise not_found()
    for r in remove:
        execute(
            conn,
            "UPDATE role_assignment SET revoked_at = now() WHERE person_id = CAST(:i AS uuid) AND role = :r "
            "AND revoked_at IS NULL",
            i=person_id,
            r=r,
        )
    for r in add:
        if not scalar(
            conn,
            "SELECT 1 FROM role_assignment WHERE person_id = CAST(:i AS uuid) AND role = :r AND revoked_at IS NULL",
            i=person_id,
            r=r,
        ):
            execute(
                conn,
                "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (CAST(:i AS uuid), :r, :a)",
                i=person_id,
                r=r,
                a=admin_id,
            )
    audit.write(conn, "person", admin_id, "admin.roles", {"person": person_id, "add": add, "remove": remove})
    return [
        x["role"]
        for x in rows(
            conn,
            "SELECT role FROM role_assignment WHERE person_id = CAST(:i AS uuid) AND revoked_at IS NULL ORDER BY role",
            i=person_id,
        )
    ]


def set_certifier(conn: Connection, admin_id: str, body: dict[str, Any]) -> None:
    kind, action = body.get("kind"), body.get("action")
    if action not in ("grant", "revoke"):
        raise invalid()
    if kind == "certifier":
        f, p = body.get("field_id"), body.get("person_id")
        if not isinstance(f, str) or not isinstance(p, str):
            raise invalid("分野と人を確かめてください。")
        if not scalar(conn, "SELECT 1 FROM field WHERE id = :f", f=f):
            raise invalid("分野を確かめてください。")
        if action == "grant":
            execute(
                conn,
                "INSERT INTO certifier (field_id, person_id, granted_by) VALUES (:f, CAST(:p AS uuid), :a)",
                f=f,
                p=p,
                a=admin_id,
            )
        else:
            execute(
                conn,
                "UPDATE certifier SET revoked_at = now() WHERE field_id = :f AND person_id = CAST(:p AS uuid) "
                "AND revoked_at IS NULL",
                f=f,
                p=p,
            )
    elif kind == "supervisor":
        lid, sid = body.get("learner_id"), body.get("supervisor_id")
        if not isinstance(lid, str) or not isinstance(sid, str):
            raise invalid("本人と上司を確かめてください。")
        if lid == sid:
            raise invalid("本人を自分の上司にはできません。")
        if action == "grant":
            execute(
                conn,
                "INSERT INTO supervisor (learner_id, supervisor_id, granted_by) VALUES (CAST(:l AS uuid), CAST(:s AS uuid), :a)",
                l=lid,
                s=sid,
                a=admin_id,
            )
        else:
            execute(
                conn,
                "UPDATE supervisor SET revoked_at = now() WHERE learner_id = CAST(:l AS uuid) "
                "AND supervisor_id = CAST(:s AS uuid) AND revoked_at IS NULL",
                l=lid,
                s=sid,
            )
    else:
        raise invalid()
    audit.write(conn, "person", admin_id, f"admin.{kind}", {k: v for k, v in body.items() if k != "kind"})


def audit_list(
    conn: Connection, actor: str | None, action: str | None, since: str | None, limit: int = 200
) -> list[dict[str, Any]]:
    rs = rows(
        conn,
        "SELECT id, at, actor_kind, actor_id, action, target, result FROM audit_log "
        "WHERE (CAST(:a AS text) IS NULL OR actor_id = :a) "
        "AND (CAST(:act AS text) IS NULL OR action LIKE :act || '%') "
        "AND (CAST(:s AS timestamptz) IS NULL OR at >= CAST(:s AS timestamptz)) "
        "ORDER BY id DESC LIMIT :lim",
        a=actor,
        act=action,
        s=since,
        lim=min(max(limit, 1), 500),
    )
    for r in rs:
        r["at"] = _iso(r["at"])
    return rs


def dual_duty(conn: Connection, days: int = 7) -> list[dict[str, Any]]:
    """兼務の確認（SEC-10）。同じ人が、認定と設定変更の両方を行った一覧。"""
    return [
        {**r, "first": _iso(r["first"]), "last": _iso(r["last"])}
        for r in rows(
            conn,
            "SELECT actor_id, count(*) FILTER (WHERE action IN ('cert.certify','cert.return'))::int AS certs, "
            "count(*) FILTER (WHERE action LIKE 'admin.%' OR action IN ('ai.switch','board.publish','board.rollback'))::int "
            "AS settings, min(at) AS first, max(at) AS last FROM audit_log WHERE actor_kind = 'person' "
            "AND result = 'ok' AND at >= now() - make_interval(days => :d) GROUP BY actor_id "
            "HAVING count(*) FILTER (WHERE action IN ('cert.certify','cert.return')) > 0 "
            "AND count(*) FILTER (WHERE action LIKE 'admin.%' OR action IN ('ai.switch','board.publish','board.rollback')) > 0",
            d=days,
        )
    ]


def ai_switches(conn: Connection) -> list[dict[str, Any]]:
    return [
        {**r, "updated_at": _iso(r["updated_at"])}
        for r in rows(conn, "SELECT feature, enabled, updated_at FROM ai_switch ORDER BY feature")
    ]


def set_ai_switch(conn: Connection, admin_id: str, feature: str, enabled: bool) -> None:
    if feature not in ("all", "wish", "advice", "cert_sheet", "battle_draft", "criteria_draft") or not isinstance(enabled, bool):
        raise invalid()
    execute(
        conn,
        "INSERT INTO ai_switch (feature, enabled, updated_by) VALUES (:f, :e, :a) "
        "ON CONFLICT (feature) DO UPDATE SET enabled = :e, updated_by = :a, updated_at = now()",
        f=feature,
        e=enabled,
        a=admin_id,
    )
    audit.write(conn, "person", admin_id, "ai.switch", {"feature": feature, "enabled": enabled})


def report(conn: Connection, person_id: str, body: dict[str, Any]) -> str:
    kind = body.get("target_kind")
    ref = str(body.get("target_ref") or "").strip()
    text_ = str(body.get("body") or "").strip()
    if kind not in ("advice", "battle", "crystal", "wish") or not ref or len(ref) > 200 or not 1 <= len(text_) <= 1000:
        raise invalid("報告の対象と内容（1000文字まで）を確かめてください。")
    rid = scalar(
        conn,
        "INSERT INTO error_report (reporter_id, target_kind, target_ref, body) VALUES (:p, :k, :r, :b) RETURNING id",
        p=person_id,
        k=kind,
        r=ref,
        b=text_,
    )
    audit.write(conn, "person", person_id, "report.create", {"report": str(rid), "kind": kind})
    return str(rid)
