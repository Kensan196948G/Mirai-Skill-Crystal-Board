"""現場の戦い（詳細仕様書 6章、詳細設計書 8.1）。勝敗と手ごたえの計算はサーバーで行う（FR-BT-07）。

画面は、選んだ行動と、集中の輪を止めた位置（0〜1）だけを送る。数値は rule_set の "battle" に持つ（NFR-11）。
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Connection

from . import audit
from .board import latest_published, rule, snapshot, visible_state
from .db import execute, row, rows, scalar
from .errors import conflict, forbidden, invalid, not_found

ACTIONS = ("tech", "guard", "ally", "book", "flee")


def level(conn: Connection, learner_id: str, crystal_id: str) -> int:
    v = scalar(conn, "SELECT level FROM v_light_level WHERE learner_id = :l AND crystal_id = :c", l=learner_id, c=crystal_id)
    return int(v or 0)


def battle_profile(conn: Connection, crystal_id: str) -> str | None:
    """結晶の分野の主たる本部の戦いの規則（battle_profile）。無ければ None。"""
    v = scalar(
        conn,
        "SELECT s.battle_profile FROM crystal c "
        "JOIN field_section fs ON fs.field_id = c.field_id AND fs.is_primary "
        "JOIN section s ON s.id = fs.section_id WHERE c.id = :c",
        c=crystal_id,
    )
    return str(v) if v else None


def battle_rule(conn: Connection, crystal_id: str) -> tuple[dict[str, Any], str | None]:
    """本部ごとの戦いの規則を選ぶ。専用の規則が無ければ、現場（battle）に戻す。"""
    profile = battle_profile(conn, crystal_id)
    if profile:
        v = scalar(conn, "SELECT value FROM rule_set WHERE key = :k", k=f"battle.{profile}")
        if v is not None:
            return v, profile
    return rule(conn, "battle"), profile


def focus_of(stop_pos: float | None, r: dict[str, Any]) -> float:
    if stop_pos is None:
        return 1.0
    d = abs(float(stop_pos) - 0.5)
    for band in r["focus"]:
        if d <= band["within"]:
            return float(band["mult"])
    return float(r["focus_else"])


def damage(lights: int, match: bool, focus: float, r: dict[str, Any]) -> int:
    # 四捨五入（(12 ＋ 6×灯の数) × 相性 × 集中）。Python の round は偶数丸めのため、0.5 を足して切り捨てる
    raw = (r["base"] + r["per_light"] * lights) * (r["match_mult"] if match else 1) * focus
    return int(raw + 0.5)


def taken_of(stance_damage: int, k: float) -> int:
    return int(stance_damage * k + 0.5)


def confirmed_defs(conn: Connection) -> list[dict[str, Any]]:
    """確認済みの版だけを使う（FR-BT-08）。戦いごとに最新の確認済みの版。"""
    return rows(
        conn,
        "SELECT DISTINCT ON (id) id, version, crystal_id, light, foe_name, art, intro, hp, tech_ids, ally_label "
        "FROM battle_def WHERE status = 'confirmed' ORDER BY id, version DESC",
    )


def stances(conn: Connection, battle_id: str, version: int) -> list[dict[str, Any]]:
    return rows(
        conn,
        "SELECT no, name, omen, weak_ids, damage, why FROM battle_stance "
        "WHERE battle_id = :b AND battle_version = :v ORDER BY no",
        b=battle_id,
        v=version,
    )


UNUSED_WIN = (
    "SELECT r.id FROM battle_run r WHERE r.learner_id = :l AND r.battle_id = :b AND r.battle_version = :v AND r.status = 'won' "
    "AND NOT EXISTS (SELECT 1 FROM cert_request q WHERE q.learner_id = r.learner_id "
    "AND q.status IN ('certified','returned','withdrawn') AND q.evidence->'run_ids' ? r.id::text) "
    "ORDER BY r.finished_at DESC LIMIT 1"
)


def unused_win(conn: Connection, learner_id: str, d: dict[str, Any]) -> str | None:
    v = scalar(conn, UNUSED_WIN, l=learner_id, b=d["id"], v=d["version"])
    return str(v) if v else None


def prerequisite_gap(conn: Connection, learner_id: str, crystal_id: str) -> dict[str, Any] | None:
    """前提の技の灯が足りないとき、その技と必要な灯を返す（§4.2 の決定）。

    前提 P の段階 N に対して、P の灯が N 以上ともっていることを要る。
    """
    snap, _ = snapshot(conn, latest_published(conn))
    for p in snap.requires.get(crystal_id, []):
        need = snap.stages.get(p)
        if need is None:
            continue
        if level(conn, learner_id, p) < need:
            name = scalar(conn, "SELECT name FROM crystal WHERE id = :c", c=p)
            return {"crystal_id": p, "name": str(name or p), "need": need}
    return None


def status_for(conn: Connection, learner_id: str, d: dict[str, Any]) -> str:
    lv = level(conn, learner_id, d["crystal_id"])
    if lv >= d["light"]:
        return "done"
    if scalar(
        conn,
        "SELECT 1 FROM cert_request WHERE learner_id = :l AND crystal_id = :c AND light = :g "
        "AND status IN ('submitted','waiting')",
        l=learner_id,
        c=d["crystal_id"],
        g=d["light"],
    ):
        return "pending"
    if lv < d["light"] - 1:
        return "locked"  # 3つめ向けの戦いは、2つめの灯があるときだけ挑める（SP-LT-01）
    if prerequisite_gap(conn, learner_id, d["crystal_id"]):  # 前提の灯（§4.2 の決定）
        return "locked"
    if unused_win(conn, learner_id, d):
        return "won"
    return "open"


def list_for(conn: Connection, learner_id: str) -> list[dict[str, Any]]:
    out = []
    for d in confirmed_defs(conn):
        st = visible_state(conn, d["crystal_id"])
        if st != "normal":
            continue  # 風化中・見えない結晶は、戦いの対象から外す（SP-BD-02）
        crystal = row(conn, "SELECT name FROM crystal WHERE id = :c", c=d["crystal_id"])
        status = status_for(conn, learner_id, d)
        # 勝って未申請の戦いは、申請に添える記録（最新の勝ち）を返す。画面の「認定を申請する」で使う
        won_run = unused_win(conn, learner_id, d) if status == "won" else None
        # 灯の段数は足りているのに挑めないときは、前提の灯が理由（画面に理由を出す）
        gap = (
            prerequisite_gap(conn, learner_id, d["crystal_id"])
            if status == "locked" and level(conn, learner_id, d["crystal_id"]) >= d["light"] - 1
            else None
        )
        out.append(
            {
                "id": d["id"],
                "version": d["version"],
                "foe_name": d["foe_name"],
                "art": d["art"],
                "intro": d["intro"],
                "crystal_id": d["crystal_id"],
                "crystal_name": crystal["name"] if crystal else "",
                "light": d["light"],
                "status": status,
                "locked_by": gap,
                "won_run_id": str(won_run) if won_run else None,
            }
        )
    return out


def _public_state(s: dict[str, Any]) -> dict[str, Any]:
    return {k: s[k] for k in ("foe_hp", "quality", "spirit", "book", "ally", "turn")}


def start(conn: Connection, learner_id: str, battle_id: str) -> dict[str, Any]:
    d = next((x for x in confirmed_defs(conn) if x["id"] == battle_id), None)
    if d is None or visible_state(conn, d["crystal_id"]) != "normal":
        raise not_found()
    st = status_for(conn, learner_id, d)
    if st == "locked":
        raise forbidden("battle_locked")
    r, profile = battle_rule(conn, d["crystal_id"])
    use_focus = scalar(conn, "SELECT use_focus FROM user_settings WHERE person_id = :p", p=learner_id)
    s0 = r["start"]
    state = {
        "foe_hp": d["hp"],
        "quality": s0["quality"],
        "spirit": s0["spirit"],
        "book": s0["book"],
        "ally": s0["ally"],
        "turn": 0,
        "matched": 0,
        "book_used": 0,
        "ally_used": 0,
        "whys": [],
    }
    run_id = scalar(
        conn,
        "INSERT INTO battle_run (learner_id, battle_id, battle_version, no_focus, state) "
        "VALUES (:l, :b, :v, :nf, CAST(:s AS jsonb)) RETURNING id",
        l=learner_id,
        b=d["id"],
        v=d["version"],
        nf=(use_focus is False),
        s=json.dumps(state, ensure_ascii=False),
    )
    audit.write(conn, "person", learner_id, "battle.start", {"run": str(run_id), "battle": d["id"], "version": d["version"]})
    sts = stances(conn, d["id"], d["version"])
    techs = [
        {
            "id": t,
            "name": (row(conn, "SELECT name FROM crystal WHERE id = :c", c=t) or {}).get("name", t),
            "light": level(conn, learner_id, t),
        }
        for t in d["tech_ids"]
    ]
    first = sts[0]
    return {
        "run_id": str(run_id),
        "battle": {k: d[k] for k in ("id", "version", "foe_name", "art", "intro", "hp", "light", "crystal_id", "ally_label")},
        "profile": profile,
        "techs": techs,
        "no_focus": use_focus is False,
        "state": _public_state(state),
        "status": "playing",
        "stance": {"no": first["no"], "name": first["name"], "omen": first["omen"]},
        "already": st == "done",
    }


def act(conn: Connection, learner_id: str, run_id: str, action: dict[str, Any]) -> dict[str, Any]:
    kind = action.get("action")
    if kind not in ACTIONS:
        raise invalid("行動を確かめてください。")
    run = row(conn, "SELECT * FROM battle_run WHERE id = CAST(:i AS uuid) FOR UPDATE", i=run_id)
    if run is None or str(run["learner_id"]) != learner_id:
        raise not_found()
    if run["status"] != "playing":
        raise conflict(message="この戦いは、もう終わっています。")
    d = row(conn, "SELECT * FROM battle_def WHERE id = :b AND version = :v", b=run["battle_id"], v=run["battle_version"])
    assert d is not None
    r, _ = battle_rule(conn, d["crystal_id"])
    sts = stances(conn, d["id"], d["version"])
    s: dict[str, Any] = dict(run["state"])
    stance = sts[s["turn"] % len(sts)]
    seq = int(scalar(conn, "SELECT coalesce(max(seq), 0) + 1 FROM battle_turn WHERE run_id = :r", r=run["id"]))

    def turn_row(
        act_name: str, tech_id: str | None, stop: float | None, focus: float | None, match: bool, dealt: int, taken: int
    ) -> None:
        execute(
            conn,
            "INSERT INTO battle_turn (run_id, seq, turn_no, stance_no, action, tech_id, stop_pos, focus, "
            "matched, dealt, taken) VALUES (:r, :s, :t, :st, :a, :tid, :sp, :f, :m, :d, :tk)",
            r=run["id"],
            s=seq,
            t=s["turn"],
            st=stance["no"],
            a=act_name,
            tid=tech_id,
            sp=stop,
            f=focus,
            m=match,
            d=dealt,
            tk=taken,
        )

    def save(status: str) -> None:
        execute(
            conn,
            "UPDATE battle_run SET state = CAST(:s AS jsonb), status = :st, "
            "finished_at = CASE WHEN :st = 'playing' THEN NULL ELSE now() END WHERE id = :i",
            s=json.dumps(s, ensure_ascii=False),
            st=status,
            i=run["id"],
        )

    if kind == "flee":
        save("fled")
        audit.write(conn, "person", learner_id, "battle.flee", {"run": run_id})
        return {"status": "fled", "state": _public_state(s)}

    if kind == "book":  # 基準書: その構えに効く技を光らせる。手番は進まない
        if s["book"] <= 0:
            raise invalid("基準書は、もうひらけません。")
        s["book"] -= 1
        s["book_used"] += 1
        turn_row("book", None, None, None, False, 0, 0)
        save("playing")
        return {
            "status": "playing",
            "reveal": list(stance["weak_ids"]),
            "state": _public_state(s),
            "stance": {"no": stance["no"], "name": stance["name"]},
        }

    match, focus, dealt, k = False, None, 0, 1.0
    tech_id = None
    stop = None
    if kind == "tech":
        tech_id = str(action.get("tech_id") or "")
        lights = level(conn, learner_id, tech_id) if tech_id in d["tech_ids"] else 0
        if tech_id not in d["tech_ids"] or lights <= 0:
            raise invalid("灯った結晶だけが、技として使えます。")
        if s["spirit"] < r["tech_cost"]:
            raise invalid("気力が足りません。守りを固めて、気力をためてください。")
        raw_stop = action.get("stop_pos")
        if not run["no_focus"]:
            # 真偽値は数として扱わない（true が 1.0 として通り、手番が進んでいた。2026-11-15 境界の試験で発見）
            if (
                raw_stop is None
                or isinstance(raw_stop, bool)
                or not isinstance(raw_stop, int | float)
                or not 0 <= raw_stop <= 1  # float() に通す前に比べる（巨大な整数で OverflowError にしない）
            ):
                raise invalid("集中の輪を止めた位置（0〜1）を送ってください。")
            stop = round(float(raw_stop), 3)
        focus = 1.0 if run["no_focus"] else focus_of(stop, r)
        match = tech_id in stance["weak_ids"]
        dealt = damage(lights, match, focus, r)
        s["spirit"] -= r["tech_cost"]
        s["foe_hp"] -= dealt
        k = r["k"]["match"] if match else r["k"]["miss"]
        if match:
            s["matched"] += 1
            if stance["why"] not in s["whys"]:
                s["whys"].append(stance["why"])
    elif kind == "guard":
        s["spirit"] = min(r["start"]["spirit_max"], s["spirit"] + r["guard_spirit"])
        k = r["k"]["guard"]
    elif kind == "ally":
        if s["ally"] <= 0:
            raise invalid("助太刀は、もう呼べません。")
        s["ally"] -= 1
        s["ally_used"] += 1
        dealt = r["ally_damage"]
        s["foe_hp"] -= dealt
        k = r["k"]["ally"]

    taken = taken_of(stance["damage"], k) if s["foe_hp"] > 0 else 0
    s["quality"] -= taken
    turn_row(kind, tech_id, stop, focus, match, dealt, taken)
    played_turn = s["turn"]
    if s["foe_hp"] <= 0:
        status = "won"
    elif s["quality"] <= 0:
        status = "lost"
    else:
        status = "playing"
        s["turn"] += 1
        s["spirit"] = min(r["start"]["spirit_max"], s["spirit"] + r["turn_regen"])
    save(status)
    out: dict[str, Any] = {
        "turn": played_turn,
        "stance": {"no": stance["no"], "name": stance["name"]},
        "dealt": dealt,
        "match": match,
        "focus": focus,
        "why": stance["why"] if match else None,
        "taken": taken,
        "state": _public_state(s),
        "status": status,
    }
    if status == "playing":
        nxt = sts[s["turn"] % len(sts)]
        out["next_stance"] = {"no": nxt["no"], "name": nxt["name"], "omen": nxt["omen"]}
    if status in ("won", "lost"):
        audit.write(conn, "person", learner_id, f"battle.{status}", {"run": run_id, "battle": d["id"]})
        out["summary"] = summary(s, played_turn)
        if status == "won":
            lv = level(conn, learner_id, d["crystal_id"])
            out["can_request"] = lv == d["light"] - 1
            out["already"] = lv >= d["light"]
    return out


def summary(s: dict[str, Any], played_turn: int) -> dict[str, Any]:
    return {
        "turns": played_turn + 1,
        "matched": s["matched"],
        "book_used": s["book_used"],
        "ally_used": s["ally_used"],
        "quality": max(0, s["quality"]),
        "whys": s["whys"],
    }


def run_record(conn: Connection, run_id: str) -> dict[str, Any] | None:
    run = row(conn, "SELECT * FROM battle_run WHERE id = CAST(:i AS uuid)", i=run_id)
    if run is None:
        return None
    turns = rows(
        conn,
        "SELECT seq, turn_no, stance_no, action, tech_id, stop_pos, focus, matched, dealt, taken "
        "FROM battle_turn WHERE run_id = :r ORDER BY seq",
        r=run["id"],
    )
    for t in turns:
        t["stop_pos"] = float(t["stop_pos"]) if t["stop_pos"] is not None else None
        t["focus"] = float(t["focus"]) if t["focus"] is not None else None
    return {
        "id": str(run["id"]),
        "learner_id": str(run["learner_id"]),
        "battle_id": run["battle_id"],
        "battle_version": run["battle_version"],
        "status": run["status"],
        "state": run["state"],
        "started_at": run["started_at"].isoformat(),
        "finished_at": run["finished_at"].isoformat() if run["finished_at"] else None,
        "turns": turns,
    }
