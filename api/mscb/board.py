"""盤と版（詳細仕様書 2章・11章、FR-BD、FR-ER）。

結晶の座標は保存しない。apiは版に含まれる領域・分野・結晶を並び順つきで返し、webが規則で座標を計算する（詳細設計書 8.3）。
版の中身は board_version_area / board_version_item に版ごとに持つ。前の版に戻すときは、古い版の中身を写した新しい版を公開する
（SP-BD-03。古い版は消さない。灯の履歴にも触れない）。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection

from . import audit
from .db import execute, row, rows, scalar
from .errors import AppError, conflict, invalid, not_found
from .inputs import as_dict, as_int

# 結晶の番号の形（DB の CHECK と同じ）
CRYSTAL_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def lock_versions(conn: Connection) -> None:
    """版の採番・公開・戻しを直列にする（名前空間 7101 = MSCB、2 = 盤の版）。"""
    conn.exec_driver_sql("SELECT pg_advisory_xact_lock(7101, 2)")


def rule(conn: Connection, key: str) -> Any:
    v = scalar(conn, "SELECT value FROM rule_set WHERE key = :k", k=key)
    if v is None:
        raise AppError(500, "rule_missing", f"設定 {key} がありません")
    return v


def latest_published(conn: Connection) -> int:
    no = scalar(conn, "SELECT max(no) FROM board_version WHERE status = 'published'")
    if no is None:
        raise AppError(503, "no_board", "公開された盤がありません。")
    return int(no)


@dataclass
class Snapshot:
    areas: set[str] = field(default_factory=set)
    items: dict[str, str] = field(default_factory=dict)  # crystal_id -> state
    stages: dict[str, int | None] = field(default_factory=dict)  # crystal_id -> 1..4（版1は None）
    requires: dict[str, list[str]] = field(default_factory=dict)  # crystal_id -> 前提の結晶
    new_crystals: dict[str, dict[str, Any]] = field(default_factory=dict)
    edits: dict[str, dict[str, Any]] = field(default_factory=dict)


def _stored(conn: Connection, no: int) -> Snapshot:
    snap = Snapshot()
    snap.areas = {r["area_id"] for r in rows(conn, "SELECT area_id FROM board_version_area WHERE version_no = :n", n=no)}
    for r in rows(conn, "SELECT crystal_id, state, stage, requires FROM board_version_item WHERE version_no = :n", n=no):
        cid = str(r["crystal_id"])
        snap.items[cid] = r["state"]
        snap.stages[cid] = int(r["stage"]) if r["stage"] is not None else None
        snap.requires[cid] = [str(x) for x in (r["requires"] or [])]
    return snap


def change_items(conn: Connection, no: int) -> list[dict[str, Any]]:
    return rows(
        conn,
        "SELECT seq, kind, target, payload, reason, created_kind FROM board_change_item WHERE version_no = :n ORDER BY seq",
        n=no,
    )


def apply_items(base: Snapshot, items: list[dict[str, Any]]) -> Snapshot:
    snap = Snapshot(
        areas=set(base.areas),
        items=dict(base.items),
        stages=dict(base.stages),
        requires={k: list(v) for k, v in base.requires.items()},
    )
    for it in items:
        k, t, p = it["kind"], it["target"], it["payload"] or {}
        if k == "area":
            snap.areas.add(t)
        elif k == "add":
            snap.new_crystals[t] = p
            snap.items[t] = "normal"
            stage = p.get("stage")
            snap.stages[t] = int(stage) if isinstance(stage, int) and not isinstance(stage, bool) else None
            snap.requires[t] = [str(x) for x in (p.get("requires") or [])]
        elif k == "fade":
            if snap.items.get(t) == "normal":
                snap.items[t] = "fading"
        elif k == "gone":
            if snap.items.get(t) == "fading":
                snap.items.pop(t)
        elif k == "edit":
            snap.edits[t] = p
            if "stage" in p:
                stage = p["stage"]
                snap.stages[t] = (
                    int(stage) if isinstance(stage, int) and not isinstance(stage, bool) and 1 <= stage <= 4 else None
                )
            if isinstance(p.get("requires"), list):
                snap.requires[t] = [str(x) for x in p["requires"]]
            if p.get("bear") and snap.items.get(t) == "dormant":
                snap.items[t] = "normal"
    return snap


def snapshot(conn: Connection, no: int) -> tuple[Snapshot, dict[str, Any]]:
    v = row(conn, "SELECT * FROM board_version WHERE no = :n", n=no)
    if v is None:
        raise not_found()
    if v["status"] == "published":
        return _stored(conn, no), v
    base = _stored(conn, latest_published(conn))
    return apply_items(base, change_items(conn, no)), v


def payload(conn: Connection, no: int, learner_id: str | None) -> dict[str, Any]:
    snap, v = snapshot(conn, no)
    areas = rows(conn, "SELECT id, name, alias, color, center_deg FROM area ORDER BY center_deg")
    fields = rows(conn, "SELECT id, area_id, name, sort FROM field ORDER BY sort")
    sections = rows(conn, "SELECT id, name, color, sort FROM section ORDER BY sort, id")
    sec_order = {s["id"]: i for i, s in enumerate(sections)}
    field_sections: dict[str, list[str]] = {}
    primary_section: dict[str, str] = {}
    for r in rows(conn, "SELECT field_id, section_id, is_primary FROM field_section"):
        field_sections.setdefault(r["field_id"], []).append(r["section_id"])
        if r["is_primary"]:
            primary_section[r["field_id"]] = r["section_id"]
    for ids in field_sections.values():
        ids.sort(key=lambda sid: sec_order.get(sid, 0))
    # 技そのものを足した本部（決定 2026-11-18）。分野の所属に追加するだけで、置き換えない
    crystal_sections: dict[str, list[str]] = {}
    for r in rows(conn, "SELECT crystal_id, section_id FROM crystal_section"):
        crystal_sections.setdefault(str(r["crystal_id"]), []).append(str(r["section_id"]))
    for ids in crystal_sections.values():
        ids.sort(key=lambda sid: sec_order.get(sid, 0))
    crystals = {c["id"]: c for c in rows(conn, "SELECT id, field_id, sort, name, learn, origin, deep FROM crystal")}
    for cid, p in snap.new_crystals.items():
        crystals[cid] = {
            "id": cid,
            "field_id": p["field_id"],
            "sort": p["sort"],
            "name": p["name"],
            "learn": p.get("learn", ""),
            "origin": p.get("origin", "era"),
            "deep": bool(p.get("deep")),
        }
    for cid, p in snap.edits.items():
        if cid in crystals:
            crystals[cid] = {**crystals[cid], **{k: p[k] for k in ("name", "learn") if k in p}}
    levels: dict[str, int] = {}
    pending: set[str] = set()
    if learner_id:
        levels = {
            r["crystal_id"]: r["level"]
            for r in rows(conn, "SELECT crystal_id, level FROM v_light_level WHERE learner_id = :l", l=learner_id)
        }
        pending = {
            r["crystal_id"]
            for r in rows(
                conn,
                "SELECT crystal_id FROM cert_request WHERE learner_id = :l AND status IN ('submitted','waiting')",
                l=learner_id,
            )
        }
    visible_fields = [f for f in fields if f["area_id"] in snap.areas]
    out_fields = []
    for f in visible_fields:
        cs = sorted(
            (crystals[cid] | {"state": st} for cid, st in snap.items.items() if crystals[cid]["field_id"] == f["id"]),
            key=lambda c: (c["deep"], c["sort"]),
        )
        out_fields.append(
            {
                "id": f["id"],
                "area_id": f["area_id"],
                "name": f["name"],
                "sort": f["sort"],
                "section_ids": field_sections.get(f["id"], []),
                "primary_section_id": primary_section.get(f["id"]),
                "crystals": [
                    {
                        "id": c["id"],
                        "name": c["name"] if c["state"] != "dormant" else "まだ生まれていない結晶",
                        "learn": c["learn"] if c["state"] != "dormant" else "",
                        "deep": c["deep"],
                        "origin": c["origin"],
                        "state": c["state"],
                        "sort": c["sort"],
                        "stage": snap.stages.get(c["id"]),
                        "requires": snap.requires.get(c["id"], []),
                        "section_ids": crystal_sections.get(c["id"], []),
                        "light": levels.get(c["id"], 0) if learner_id else None,
                        "pending": c["id"] in pending,
                    }
                    for c in cs
                ],
            }
        )
    return {
        "version": {
            "no": v["no"],
            "status": v["status"],
            "note": v["note"],
            "published_at": v["published_at"].isoformat() if v["published_at"] else None,
        },
        "areas": [a for a in areas if a["id"] in snap.areas],
        "sections": sections,
        "fields": out_fields,
    }


def visible_state(conn: Connection, crystal_id: str) -> str | None:
    """最新の公開版での結晶の状態（normal / fading / dormant）。なければ None。"""
    return scalar(
        conn,
        "SELECT state FROM board_version_item WHERE version_no = "
        "(SELECT max(no) FROM board_version WHERE status = 'published') AND crystal_id = :c",
        c=crystal_id,
    )


def versions(conn: Connection) -> list[dict[str, Any]]:
    return [
        {**r, "approved_at": _iso(r["approved_at"]), "published_at": _iso(r["published_at"])}
        for r in rows(
            conn,
            "SELECT no, status, note, rollback_of, approved_at, published_at, "
            "(SELECT count(*) FROM board_change_item i WHERE i.version_no = v.no)::int AS items "
            "FROM board_version v ORDER BY no DESC",
        )
    ]


def _iso(v: Any) -> str | None:
    return v.isoformat() if v is not None else None


# ===== 盤の更新案（11章） =====


def create_draft(conn: Connection, actor_kind: str, actor_id: str, note: str) -> int:
    note = (note or "").strip()
    if not note or len(note) > 400:
        raise invalid("更新案の説明を、400文字までで書いてください。")
    lock_versions(conn)
    no = int(scalar(conn, "SELECT coalesce(max(no), 0) + 1 FROM board_version"))
    execute(
        conn,
        "INSERT INTO board_version (no, status, note, created_kind, created_by) VALUES (:n, 'draft', :note, :k, :a)",
        n=no,
        note=note,
        k=actor_kind,
        a=actor_id,
    )
    audit.write(conn, actor_kind, actor_id, "board_change.draft", {"version": no})
    return no


# ===== 段階と前提の辺（面と深度のパイロット。版の中身に持つ） =====


def _field_of(conn: Connection, snap: Snapshot, crystal_id: str) -> str | None:
    p = snap.new_crystals.get(crystal_id)
    if p is not None:
        return str(p["field_id"])
    v = scalar(conn, "SELECT field_id FROM crystal WHERE id = :c", c=crystal_id)
    return str(v) if v is not None else None


def _stage_of(snap: Snapshot, crystal_id: str) -> int | None:
    p = snap.new_crystals.get(crystal_id)
    if p is not None:
        stage = p.get("stage")
        return int(stage) if isinstance(stage, int) and not isinstance(stage, bool) else None
    return snap.stages.get(crystal_id)


def _reaches(graph: dict[str, list[str]], start: str, goal: str) -> bool:
    todo, seen = [start], set()
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        if n == goal:
            return True
        todo.extend(graph.get(n, []))
    return False


def _has_cycle(snap: Snapshot, target: str, requires: list[str]) -> bool:
    graph = {cid: [str(x) for x in rs] for cid, rs in snap.requires.items()}
    for cid, p in snap.new_crystals.items():
        graph[cid] = [str(x) for x in (p.get("requires") or [])]
    graph[target] = list(requires)
    return any(_reaches(graph, r, target) for r in requires)


def _check_stage_requires(
    conn: Connection, snap: Snapshot, target: str, field_id: str, stage: Any, requires: Any
) -> dict[str, Any]:
    """段階と前提の辺を確かめる。版2の一括取り込みのため、段階が未設定の前提は順序を検査しない。"""
    out: dict[str, Any] = {}
    st = _stage_of(snap, target)
    if stage is not None:
        if isinstance(stage, bool) or not isinstance(stage, int) or not 1 <= stage <= 4:
            raise invalid("段階は 1〜4 の整数で入れてください。")
        st = stage
        out["stage"] = stage
    if requires is not None:
        if not isinstance(requires, list) or any(not isinstance(x, str) for x in requires):
            raise invalid("前提は、結晶の番号の並びで入れてください。")
        req = [str(x) for x in requires]
        if len(req) > 3:
            raise invalid("前提は 3 つまでにしてください。")
        if len(set(req)) != len(req):
            raise invalid("同じ前提が重なっています。")
        if target in req:
            raise invalid("自分の技を前提にはできません。")
        for r in req:
            rf = _field_of(conn, snap, r)
            if rf is None:
                raise invalid(f"前提の技（{r}）が盤にありません。")
            if rf != field_id:
                raise invalid("前提は同じ分野の技にしてください。")
            rs = _stage_of(snap, r)
            if st is not None and rs is not None and rs > st:
                raise invalid("前提の技の段階が、この技より深くなっています。")
        if _has_cycle(snap, target, req):
            raise invalid("前提が輪になっています。")
        out["requires"] = req
    return out


def add_item(conn: Connection, no: int, actor_kind: str, actor_id: str, item: dict[str, Any]) -> int:
    # FOR SHARE は UPDATE の権限が要るため使わない（下書きでなければ引き金 change_item_draft_only が拒否する）
    v = row(conn, "SELECT status FROM board_version WHERE no = :n", n=no)
    if v is None:
        raise not_found()
    if v["status"] != "draft":
        raise conflict(message="下書きの案にだけ、項目を足せます。")
    item = as_dict(item, "項目の形を確かめてください。")
    kind, target = item.get("kind"), str(item.get("target") or "")
    reason = str(item.get("reason") or "").strip()
    p = as_dict(item.get("payload") or {}, "項目の中身（payload）の形を確かめてください。")
    if kind not in ("add", "fade", "gone", "edit", "area") or not target or not reason or len(reason) > 400:
        raise invalid("項目の種類、対象、理由（400文字まで）を確かめてください。")
    base = apply_items(_stored(conn, latest_published(conn)), change_items(conn, no))
    if kind == "add":
        raw_stage, raw_requires = p.get("stage"), p.get("requires")
        f = row(conn, "SELECT id FROM field WHERE id = :f", f=p.get("field_id")) if isinstance(p.get("field_id"), str) else None
        name = str(p.get("name") or "").strip()
        if f is None or not name:
            raise invalid("加える結晶の分野、名前、並び順を確かめてください。")
        # 公開のときに初めて DB の制約で失敗すると、承認済みの版が動かせなくなる。足す時点で同じ条件を確かめる
        if len(target) > 40 or not CRYSTAL_ID.fullmatch(target):
            raise invalid("結晶の番号は、40文字までの英小文字・数字・ハイフンにしてください。")
        sort = as_int(p.get("sort"), 0, 100_000, "並び順は 0〜100000 の整数にしてください。")
        deep = bool(p.get("deep"))
        if scalar(conn, "SELECT 1 FROM crystal WHERE id = :c", c=target) or target in base.new_crystals:
            raise invalid("その番号の結晶は、すでにあります。")
        taken = scalar(
            conn, "SELECT 1 FROM crystal WHERE field_id = :f AND deep = :d AND sort = :s", f=p["field_id"], d=deep, s=sort
        ) or any(
            (q.get("field_id"), bool(q.get("deep")), q.get("sort")) == (p["field_id"], deep, sort)
            for q in base.new_crystals.values()
        )
        if taken:
            raise invalid("同じ分野で、その並び順はすでに使われています。")
        if scalar(conn, "SELECT 1 FROM crystal WHERE field_id = :f AND name = :n", f=p["field_id"], n=name):
            raise invalid("同じ分野に、同じ名前の結晶があります。")
        p = {
            "field_id": p["field_id"],
            "name": name,
            "learn": str(p.get("learn") or ""),
            "sort": sort,
            "deep": deep,
            "origin": p.get("origin") if p.get("origin") in ("era", "tacit") else "era",
        }
        p |= _check_stage_requires(conn, base, target, p["field_id"], raw_stage, raw_requires)
    elif kind == "fade":
        if base.items.get(target) != "normal":
            raise invalid("風化を始められるのは、いま通常の結晶だけです。")
    elif kind == "gone":
        if base.items.get(target) != "fading":
            raise invalid("「消す」は、すでに風化中の結晶にだけ使えます。")
    elif kind == "area":
        if not scalar(conn, "SELECT 1 FROM area WHERE id = :a", a=target) or target in base.areas:
            raise invalid("現れていない領域だけを、現せます。")
    elif kind == "edit":
        raw_stage, raw_requires = p.get("stage"), p.get("requires")
        if target not in base.items:
            raise invalid("盤にある結晶だけを直せます。")
        if any(k in p and not isinstance(p[k], str) for k in ("name", "learn")):
            raise invalid("直す名前と説明は、文字で入れてください。")
        p = {k: str(p[k]) for k in ("name", "learn") if k in p} | ({"bear": True} if p.get("bear") else {})
        field_id = _field_of(conn, base, target)
        if field_id is None:
            raise invalid("直す結晶の分野が分かりません。")
        p |= _check_stage_requires(conn, base, target, field_id, raw_stage, raw_requires)
    seq = int(scalar(conn, "SELECT coalesce(max(seq), 0) + 1 FROM board_change_item WHERE version_no = :n", n=no))
    execute(
        conn,
        "INSERT INTO board_change_item (version_no, seq, kind, target, payload, reason, created_kind, created_by) "
        "VALUES (:n, :s, :k, :t, CAST(:p AS jsonb), :r, :ck, :cb)",
        n=no,
        s=seq,
        k=kind,
        t=target,
        p=json.dumps(p, ensure_ascii=False),
        r=reason,
        ck=actor_kind,
        cb=actor_id,
    )
    audit.write(conn, actor_kind, actor_id, "board_change.item", {"version": no, "seq": seq, "kind": kind, "target": target})
    return seq


def _transition(conn: Connection, no: int, frm: str, to: str, actor_id: str, action: str, sets: str = "") -> None:
    v = row(conn, "SELECT status FROM board_version WHERE no = :n FOR UPDATE", n=no)
    if v is None:
        raise not_found()
    if v["status"] != frm:
        raise conflict(message=f"この案は「{v['status']}」のため、この操作はできません。")
    execute(conn, f"UPDATE board_version SET status = :to{sets} WHERE no = :n", to=to, n=no, a=actor_id)
    audit.write(conn, "person", actor_id, action, {"version": no, "from": frm, "to": to})


def request_approval(conn: Connection, no: int, actor_id: str) -> None:
    if not scalar(conn, "SELECT 1 FROM board_change_item WHERE version_no = :n", n=no):
        raise invalid("項目のない案は、承認を求められません。")
    _transition(conn, no, "draft", "pending", actor_id, "board_change.submit")


def approve(conn: Connection, no: int, actor_id: str) -> None:
    _transition(conn, no, "pending", "approved", actor_id, "board_change.approve", ", approved_by = :a, approved_at = now()")


def send_back(conn: Connection, no: int, actor_id: str) -> None:
    _transition(conn, no, "pending", "draft", actor_id, "board_change.return")


def _write_snapshot(conn: Connection, no: int, snap: Snapshot) -> None:
    for a in sorted(snap.areas):
        execute(conn, "INSERT INTO board_version_area (version_no, area_id) VALUES (:n, :a)", n=no, a=a)
    for cid, st in sorted(snap.items.items()):
        execute(
            conn,
            "INSERT INTO board_version_item (version_no, crystal_id, state, stage, requires) "
            "VALUES (:n, :c, :s, :g, CAST(:r AS jsonb))",
            n=no,
            c=cid,
            s=st,
            g=snap.stages.get(cid),
            r=json.dumps(snap.requires.get(cid, []), ensure_ascii=False),
        )


def publish(conn: Connection, no: int, actor_id: str) -> None:
    lock_versions(conn)
    v = row(conn, "SELECT status FROM board_version WHERE no = :n FOR UPDATE", n=no)
    if v is None:
        raise not_found()
    if v["status"] != "approved":
        raise conflict(message="承認済みの案だけを公開できます。")
    if no <= latest_published(conn):
        raise conflict(message="より新しい版が公開されています。案をつくり直してください。")
    snap = apply_items(_stored(conn, latest_published(conn)), change_items(conn, no))
    # 別の案が先に公開され、足す結晶の番号や並び順が重なったとき。DB の制約に当てず、つくり直しを求める（F-3）
    for cid, p in snap.new_crystals.items():
        if scalar(conn, "SELECT 1 FROM crystal WHERE id = :c", c=cid) or scalar(
            conn,
            "SELECT 1 FROM crystal WHERE field_id = :f AND deep = :d AND sort = :s",
            f=p["field_id"],
            d=bool(p.get("deep")),
            s=p["sort"],
        ):
            raise conflict(message=f"この案で足す結晶（{cid}）が、先に公開された盤と重なっています。案をつくり直してください。")
    for cid, p in snap.new_crystals.items():
        execute(
            conn,
            "INSERT INTO crystal (id, field_id, sort, name, learn, origin, deep, born_version) "
            "VALUES (:i, :f, :s, :nm, :l, :o, :d, :v)",
            i=cid,
            f=p["field_id"],
            s=p["sort"],
            nm=p["name"],
            l=p.get("learn", ""),
            o=p.get("origin", "era"),
            d=bool(p.get("deep")),
            v=no,
        )
    for cid, p in snap.edits.items():
        if "name" in p or "learn" in p:
            execute(
                conn,
                "UPDATE crystal SET name = coalesce(:nm, name), learn = coalesce(:l, learn) WHERE id = :i",
                nm=p.get("name"),
                l=p.get("learn"),
                i=cid,
            )
    _write_snapshot(conn, no, snap)
    execute(
        conn,
        "UPDATE board_version SET status = 'published', published_by = :a, published_at = now() WHERE no = :n",
        a=actor_id,
        n=no,
    )
    audit.write(conn, "person", actor_id, "board.publish", {"version": no})


def rollback(conn: Connection, target: int, actor_id: str, note: str = "") -> int:
    """前の版に戻す。古い版の中身を写した新しい版を公開する。灯の履歴は消さない（FR-ER-03）。"""
    lock_versions(conn)
    t = row(conn, "SELECT status FROM board_version WHERE no = :n", n=target)
    if t is None:
        raise not_found()
    if t["status"] != "published":
        raise invalid("公開された版にだけ戻せます。")
    if target == latest_published(conn):
        raise invalid("いま公開している版です。")
    no = int(scalar(conn, "SELECT coalesce(max(no), 0) + 1 FROM board_version"))
    execute(
        conn,
        "INSERT INTO board_version (no, status, note, created_kind, created_by, rollback_of, approved_by, "
        "approved_at, published_by, published_at) VALUES (:n, 'published', :note, 'person', :cb, :t, :a, now(), "
        ":a, now())",
        n=no,
        note=(note or f"版 {target} に戻す")[:400],
        a=actor_id,
        cb=actor_id,
        t=target,
    )
    _write_snapshot(conn, no, _stored(conn, target))
    audit.write(conn, "person", actor_id, "board.rollback", {"version": no, "rollback_of": target})
    return no
