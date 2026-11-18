"""データの登録（NFR-11: 結晶、戦い、判定基準の追加は、プログラムを変えずにデータの登録だけで行う）。

盤・規則の登録は mscb_ops の接続で、人（管理者）が実行する（scripts/mscb_ops.py）。
戦いの下書きはエージェントも登録できる（insert_battle_def、状態は draft だけ）。
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Connection

from . import audit
from .db import execute, scalar
from .errors import invalid


def load_rules(conn: Connection, rule_set: dict[str, Any], wish_rules: list[dict[str, Any]], consent: dict[str, Any]) -> None:
    for k, v in rule_set.items():
        execute(
            conn,
            "INSERT INTO rule_set (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            k=k,
            v=json.dumps(v, ensure_ascii=False),
        )
    for g in wish_rules:
        execute(
            conn,
            "INSERT INTO wish_rule (id, sort, keywords, title, steps) VALUES (:i, :s, :k, :t, CAST(:st AS jsonb)) "
            "ON CONFLICT (id) DO UPDATE SET sort = :s, keywords = :k, title = :t, steps = CAST(:st AS jsonb)",
            i=g["id"],
            s=g["sort"],
            k=g["keywords"],
            t=g["title"],
            st=json.dumps(g["steps"], ensure_ascii=False),
        )
    execute(
        conn,
        "INSERT INTO consent_text (version, body) VALUES (:v, CAST(:b AS jsonb)) ON CONFLICT (version) DO NOTHING",
        v=consent["version"],
        b=json.dumps(consent["body"], ensure_ascii=False),
    )
    for f in ("all", "wish", "advice", "cert_sheet", "battle_draft", "criteria_draft"):
        execute(conn, "INSERT INTO ai_switch (feature, enabled) VALUES (:f, true) ON CONFLICT DO NOTHING", f=f)


def load_board(conn: Connection, data: dict[str, Any], approver_id: str) -> int:
    """はじめの盤を版1として公開し、更新案があれば版2の下書きとして登録する。既に版があれば何もしない。"""
    if scalar(conn, "SELECT count(*) FROM board_version"):
        return 0
    no = int(data["version"])
    execute(
        conn,
        "INSERT INTO board_version (no, status, note, created_kind, created_by, approved_by, approved_at, "
        "published_by, published_at) VALUES (:n, 'published', :note, 'person', :cb, :a, now(), :a, now())",
        n=no,
        note=data["note"],
        a=approver_id,
        cb=approver_id,
    )
    for a in data["areas"]:
        execute(
            conn,
            "INSERT INTO area (id, name, alias, color, center_deg, born_version) VALUES (:i, :n, :al, :c, :d, :v)",
            i=a["id"],
            n=a["name"],
            al=a["alias"],
            c=a["color"],
            d=a["center_deg"],
            v=no if a["visible"] else no + 1,
        )
        if a["visible"]:
            execute(conn, "INSERT INTO board_version_area (version_no, area_id) VALUES (:n, :a)", n=no, a=a["id"])
    for f in data["fields"]:
        execute(
            conn,
            "INSERT INTO field (id, area_id, name, sort) VALUES (:i, :a, :n, :s)",
            i=f["id"],
            a=f["area_id"],
            n=f["name"],
            s=f["sort"],
        )
    for c in data["crystals"]:
        execute(
            conn,
            "INSERT INTO crystal (id, field_id, sort, name, learn, origin, deep, born_version) "
            "VALUES (:i, :f, :s, :n, :l, :o, :d, :v)",
            i=c["id"],
            f=c["field_id"],
            s=c["sort"],
            n=c["name"],
            l=c["learn"],
            o=c["origin"],
            d=c["deep"],
            v=no,
        )
        execute(
            conn,
            "INSERT INTO board_version_item (version_no, crystal_id, state) VALUES (:n, :c, :st)",
            n=no,
            c=c["id"],
            st=c["state"],
        )
    audit.write(conn, "person", approver_id, "board.load", {"version": no, "crystals": len(data["crystals"])})
    prop = data.get("proposal")
    if prop and prop.get("items"):
        execute(
            conn,
            "INSERT INTO board_version (no, status, note, created_kind, created_by) "
            "VALUES (:n, 'draft', :note, 'system', 'loader')",
            n=no + 1,
            note=prop["note"],
        )
        for i, it in enumerate(prop["items"], start=1):
            execute(
                conn,
                "INSERT INTO board_change_item (version_no, seq, kind, target, payload, reason, created_kind, "
                "created_by) VALUES (:n, :s, :k, :t, CAST(:p AS jsonb), :r, 'system', 'loader')",
                n=no + 1,
                s=i,
                k=it["kind"],
                t=it["target"],
                p=json.dumps(it.get("payload") or {}, ensure_ascii=False),
                r=it["reason"],
            )
    return no


def load_sections(conn: Connection, data: dict[str, Any]) -> int:
    """本部（面）と、分野が属する本部を登録する。分野は複数の本部に属してよく、主たる本部は 1 つ。"""
    for s in data["sections"]:
        execute(
            conn,
            "INSERT INTO section (id, name, color, sort, battle_profile) VALUES (:i, :n, :c, :s, :b) "
            "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, color = EXCLUDED.color, sort = EXCLUDED.sort, "
            "battle_profile = EXCLUDED.battle_profile",
            i=s["id"],
            n=s["name"],
            c=s["color"],
            s=s["sort"],
            b=s.get("battle_profile", "genba"),
        )
    # 主たる本部の一意制約に当たらないよう、いったん外してから入れ直す
    execute(conn, "UPDATE field_section SET is_primary = false")
    for m in data["field_sections"]:
        execute(
            conn,
            "INSERT INTO field_section (field_id, section_id, is_primary) VALUES (:f, :s, :p) "
            "ON CONFLICT (field_id, section_id) DO UPDATE SET is_primary = EXCLUDED.is_primary",
            f=m["field_id"],
            s=m["section_id"],
            p=bool(m.get("is_primary")),
        )
    return len(data["sections"])


def load_stage_pilot(conn: Connection, data: dict[str, Any]) -> int:
    """段階と前提の辺のパイロットを、新しい下書きとして登録する（人が承認・公開する）。

    同じ説明の下書きが既にあれば、作り直さずにその番号を返す。
    """
    from . import board  # 遅延 import（board 側から loader を読まないので循環しない）

    note = str(data.get("note") or "段階と前提の辺のパイロット")[:400]
    exists = scalar(conn, "SELECT no FROM board_version WHERE status = 'draft' AND note = :n LIMIT 1", n=note)
    if exists is not None:
        return int(exists)
    no = board.create_draft(conn, "system", "loader", note)
    for it in data["items"]:
        board.add_item(
            conn,
            no,
            "system",
            "loader",
            {
                "kind": "edit",
                "target": it["crystal_id"],
                "reason": str(it.get("reason") or "段階と前提の辺を、パイロットとして置く。")[:400],
                "payload": {"stage": it["stage"], "requires": list(it.get("requires") or [])},
            },
        )
    return no


def load_shared_skills(conn: Connection, data: dict[str, Any]) -> int:
    """技を、分野の所属に足して別の本部にも共有する（決定 2026-11-18。既存の所属は置き換えない）。

    新規の結晶は作らない。盤にない結晶・本部が指定されていたら、1件も入れずに止める
    （番号の打ち間違いを、黙って読み飛ばさない）。同じ組は増やさない（何度実行しても同じ）。
    """
    pairs: list[tuple[str, str]] = []
    raw = data.get("crystal_sections")
    if not isinstance(raw, list) or not raw:
        raise invalid("共有する技の指定（crystal_sections）を確かめてください。")
    for it in raw:
        if not isinstance(it, dict):
            raise invalid("共有する技の指定（crystal_sections）の形を確かめてください。")
        cid, sid = str(it.get("crystal_id") or ""), str(it.get("section_id") or "")
        if not cid or not sid:
            raise invalid("共有する技の指定に、結晶の番号と本部の番号を書いてください。")
        pairs.append((cid, sid))
    # 同じ組が並んでいても1つにする（順番は指定のまま）
    pairs = list(dict.fromkeys(pairs))
    missing_crystals = sorted({c for c, _ in pairs if not scalar(conn, "SELECT 1 FROM crystal WHERE id = :c", c=c)})
    missing_sections = sorted({s for _, s in pairs if not scalar(conn, "SELECT 1 FROM section WHERE id = :s", s=s)})
    if missing_crystals or missing_sections:
        why = []
        if missing_crystals:
            why.append("技: " + ", ".join(missing_crystals))
        if missing_sections:
            why.append("本部: " + ", ".join(missing_sections))
        raise invalid("盤にない技・本部が指定されています（" + " / ".join(why) + "）。")
    for cid, sid in pairs:
        execute(
            conn,
            "INSERT INTO crystal_section (crystal_id, section_id) VALUES (:c, :s) ON CONFLICT DO NOTHING",
            c=cid,
            s=sid,
        )
    audit.write(conn, "system", "mscb_ops", "board.shared_skills", {"pairs": len(pairs)})
    return len(pairs)


def insert_battle_def(
    conn: Connection, b: dict[str, Any], status: str, created_kind: str, confirmed_by: str | None = None
) -> tuple[str, int]:
    """戦いの定義を登録する。使える技は盤にある結晶6個、構えは3つ、効く技は使える技の中（AI-06 の出力の検査）。"""
    bid = str(b.get("id") or "")
    techs = b.get("tech_ids") or []
    stances = b.get("stances") or []
    if (
        not bid
        or len(bid) > 40
        or not isinstance(techs, list)
        or any(not isinstance(t, str) for t in techs)
        or len(techs) != 6
        or len(set(techs)) != 6
    ):
        raise invalid("戦いの番号と、使える技（6個）を確かめてください。")
    if (
        isinstance(b.get("light"), bool)
        or b.get("light") not in (1, 3)
        or isinstance(b.get("hp"), bool)
        or not isinstance(b.get("hp"), int)
        or b["hp"] <= 0
    ):
        raise invalid("対象の灯（1か3）と体力を確かめてください。")
    known = scalar(conn, "SELECT count(*) FROM crystal WHERE id = ANY(:t)", t=[*techs, b.get("crystal_id")])
    if known != len(set([*techs, b.get("crystal_id")])):
        raise invalid("盤にない結晶が含まれています。")
    if not isinstance(stances, list) or any(
        not isinstance(s, dict)
        or not isinstance(s.get("weak_ids"), list)
        or any(not isinstance(w, str) for w in s["weak_ids"])
        or any(not isinstance(s.get(k), str) or not s[k].strip() for k in ("name", "omen", "why"))
        or isinstance(s.get("no"), bool)
        or s.get("no") not in (0, 1, 2)
        for s in stances
    ):
        raise invalid("構えの形（番号・名前・兆し・効く技・理由）を確かめてください。")
    if len(stances) != 3 or any(
        not set(s.get("weak_ids") or []) <= set(techs)
        or not 1 <= len(s.get("weak_ids") or []) <= 3
        or not isinstance(s.get("damage"), int)
        or s["damage"] <= 0
        for s in stances
    ):
        raise invalid("構えは3つ。効く技は、使える技の中から1〜3個にしてください。")
    # 版は常に新しく足す（確認済みの版を書き換えない。FR-BT-08）
    ver = int(scalar(conn, "SELECT coalesce(max(version), 0) + 1 FROM battle_def WHERE id = :i", i=bid))
    execute(
        conn,
        "INSERT INTO battle_def (id, version, crystal_id, light, foe_name, art, intro, hp, tech_ids, ally_label, "
        "status, created_kind, confirmed_by, confirmed_at) VALUES (:i, :v, :c, :l, :f, :a, :intro, :hp, :t, :al, :st, "
        ":ck, CAST(:cb AS uuid), CASE WHEN CAST(:cb AS uuid) IS NULL THEN NULL ELSE now() END)",
        i=bid,
        v=ver,
        c=b["crystal_id"],
        l=b["light"],
        f=str(b.get("foe_name") or "")[:60],
        a=str(b.get("art") or "shade")[:20],
        intro=str(b.get("intro") or "")[:200],
        hp=b["hp"],
        t=techs,
        al=str(b.get("ally_label") or "")[:40],
        st=status,
        ck=created_kind,
        cb=confirmed_by,
    )
    for s in stances:
        execute(
            conn,
            "INSERT INTO battle_stance (battle_id, battle_version, no, name, omen, weak_ids, damage, why) "
            "VALUES (:b, :v, :n, :nm, :o, :w, :d, :y)",
            b=bid,
            v=ver,
            n=s["no"],
            nm=str(s["name"])[:40],
            o=str(s["omen"])[:200],
            w=s["weak_ids"],
            d=s["damage"],
            y=str(s["why"])[:200],
        )
    return bid, ver
