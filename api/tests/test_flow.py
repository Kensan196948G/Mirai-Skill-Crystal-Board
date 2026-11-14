"""戦い → 申請 → 認定 → 点灯 を3つの役割で通しで動かす（PoC 合格条件③、TC-09〜TC-11、TC-04、TC-07）。"""

from __future__ import annotations

from typing import Any

import pytest

from mscb.battle import damage, focus_of

from .conftest import person_id, q

RULE = {
    "base": 12,
    "per_light": 6,
    "match_mult": 2,
    "focus": [{"within": 0.07, "mult": 1.5}, {"within": 0.2, "mult": 1.0}],
    "focus_else": 0.7,
}


@pytest.mark.parametrize(("lights", "row"), [(1, (54, 36, 18)), (2, (72, 48, 24)), (3, (90, 60, 30)), (4, (108, 72, 36))])
def test_tc09_damage_matches_table(lights: int, row: tuple[int, int, int]) -> None:
    # 詳細設計書 7.3 の早見表（合う技・集中1.5／合う技・集中1.0／合わない技・集中1.0）
    assert damage(lights, True, 1.5, RULE) == row[0]
    assert damage(lights, True, 1.0, RULE) == row[1]
    assert damage(lights, False, 1.0, RULE) == row[2]
    # 集中0.7（四捨五入）
    assert damage(lights, False, 0.7, RULE) == int((12 + 6 * lights) * 0.7 + 0.5)


@pytest.mark.parametrize(
    ("pos", "mult"),
    [(0.5, 1.5), (0.43, 1.5), (0.57, 1.5), (0.42, 1.0), (0.3, 1.0), (0.29, 0.7), (0.0, 0.7), (1.0, 0.7), (None, 1.0)],
)
def test_focus_bands(pos: float | None, mult: float) -> None:
    assert focus_of(pos, RULE) == mult


def light_of(as_: Any, crystal_id: str) -> int:
    b = as_("learner").get("/api/v1/board").json()
    return next(c["light"] for f in b["fields"] for c in f["crystals"] if c["id"] == crystal_id)


def fight(as_: Any, battle_id: str, plan: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    st = as_("learner").post(f"/api/v1/battles/{battle_id}/runs")
    assert st.status_code == 200, st.text
    run = st.json()["run_id"]
    outs = []
    for a in plan:
        r = as_("learner").post(f"/api/v1/battle-runs/{run}/actions", a)
        assert r.status_code == 200, r.text
        outs.append(r.json())
    return run, outs


def run_worker() -> dict[str, Any]:
    from mscb_worker.tasks import run_once

    return run_once()


def test_battle_rules_on_server(as_: Any, consented_all: None) -> None:
    bl = {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}
    assert bl["b1"]["status"] == "open" and bl["b1"]["light"] == 3
    run = as_("learner").post("/api/v1/battles/b1/runs").json()
    assert run["state"] == {"foe_hp": 240, "quality": 100, "spirit": 6, "book": 2, "ally": 1, "turn": 0}
    rid = run["run_id"]
    # 使える技にない結晶・灯が0の結晶は、技として使えない
    techs = {t["id"]: t["light"] for t in run["techs"]}
    assert techs["concrete-4"] == 2 and "kozo-0" not in techs
    r = as_("learner").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "tech", "tech_id": "kozo-0", "stop_pos": 0.5})
    assert r.status_code == 422
    # 集中の輪を使う設定なら、止めた位置が必要
    r = as_("learner").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "tech", "tech_id": "concrete-2"})
    assert r.status_code == 422
    # 止めた位置は 0〜1 の実数だけ（TOLERANCE_SPEC TOL-04）。範囲外・NaN・無限大・真偽値・文字は手番を進めずに 422
    c = as_("learner")
    for bad in ("-0.01", "1.01", "NaN", "Infinity", "1e999", "1" + "0" * 400, "true", '"0.5"'):
        body = '{"action": "tech", "tech_id": "concrete-2", "stop_pos": ' + bad + "}"
        resp = c.tc.post(
            f"/api/v1/battle-runs/{rid}/actions", content=body, headers=c._h({"Content-Type": "application/json"}, True)
        )
        assert resp.status_code == 422, (bad, resp.status_code)
    # 基準書: 効く技が分かる。手番は進まない
    r = as_("learner").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "book"}).json()
    assert sorted(r["reveal"]) == ["concrete-2", "concrete-4"] and r["state"]["turn"] == 0 and r["state"]["book"] == 1
    # 他人の戦いには手を出せない
    assert as_("m1").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "guard"}).status_code == 403
    r = as_("learner").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "flee"}).json()
    assert r["status"] == "fled"
    assert as_("learner").post(f"/api/v1/battle-runs/{rid}/actions", {"action": "guard"}).status_code == 409


def test_flow_battle_request_certify_light(as_: Any, consented_all: None) -> None:
    before = light_of(as_, "concrete-4")
    assert before == 2
    run, outs = fight(
        as_,
        "b1",
        [
            {"action": "tech", "tech_id": "concrete-2", "stop_pos": 0.5},  # 構え0「時を奪う」に合う、灯4、集中1.5
            {"action": "tech", "tech_id": "concrete-3", "stop_pos": 0.52},  # 構え1「層を裂く」に合う、灯3
            {"action": "tech", "tech_id": "concrete-5", "stop_pos": 0.49},  # 構え2「熱を奪う」に合う、灯3
        ],
    )
    assert [o["dealt"] for o in outs] == [108, 90, 90]
    assert [o["taken"] for o in outs] == [5, 6, 0]
    assert outs[0]["why"].startswith("打重ねの間隔")
    last = outs[-1]
    assert last["status"] == "won" and last["can_request"] is True
    assert last["summary"]["turns"] == 3 and last["summary"]["matched"] == 3
    # TC-10: 勝っても灯は増えない
    assert light_of(as_, "concrete-4") == 2
    assert {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}["b1"]["status"] == "won"

    key = {"Idempotency-Key": "req-b1-000001"}
    body = {"crystal_id": "concrete-4", "light": 3, "run_ids": [run]}
    r1 = as_("learner").post("/api/v1/cert-requests", body, headers=key)
    assert r1.status_code == 200, r1.text
    req = r1.json()
    assert req["status"] == "submitted" and req["kind"] == "battle"
    assert as_("learner").post("/api/v1/cert-requests", body, headers=key).json()["id"] == req["id"]  # 二重送信
    assert {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}["b1"]["status"] == "pending"

    # 認定票ができるまでは確かめられない
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 409
    w = run_worker()
    assert w["sheets"] == 1 and w["audit_chain_ok"] is True
    todo = as_("m1").get("/api/v1/cert-requests?scope=todo").json()
    mine = next(t for t in todo if t["id"] == req["id"])
    assert mine["status"] == "waiting" and mine["sheet"]["recommendation"] == "妥当" and mine["sheet"]["method"] == "rule"
    # 担当の専門者は戦いの記録を見られる。経営・WGは見られない
    assert as_("m1").get(f"/api/v1/battle-runs/{run}").status_code == 200
    assert as_("exec").get(f"/api/v1/battle-runs/{run}").status_code == 403
    assert as_("exec").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 403
    assert as_("learner").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 403

    c = as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify", headers={"Idempotency-Key": "cert-b1-00001"})
    assert c.status_code == 200, c.text
    assert c.json()["status"] == "certified"
    assert light_of(as_, "concrete-4") == 3  # TC-11: 灯が1つ増える
    assert (
        as_("m1")
        .post(f"/api/v1/cert-requests/{req['id']}/certify", headers={"Idempotency-Key": "cert-b1-00001"})
        .json()["status"]
        == "certified"
    )
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 409
    lr = q("ops", "SELECT certified_by, kind FROM light_record WHERE request_id = :r", r=req["id"])
    assert lr == [
        {"certified_by": q("ops", "SELECT id FROM person WHERE email = 'm1@mscb.example.invalid'")[0]["id"], "kind": "battle"}
    ]
    assert q("ops", "SELECT count(*) AS n FROM audit_log WHERE action = 'cert.certify' AND result = 'ok'")[0]["n"] == 1
    assert {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}["b1"]["status"] == "done"


def test_return_and_reapply(as_: Any, consented_all: None) -> None:
    run, outs = fight(
        as_,
        "b4",
        [
            {"action": "ally"},
            {"action": "tech", "tech_id": "kui-2", "stop_pos": 0.5},
            {"action": "tech", "tech_id": "kui-0", "stop_pos": 0.5},
        ],
    )
    assert [o["dealt"] for o in outs] == [60, 54, 72] and outs[-1]["status"] == "won"
    req = as_("learner").post("/api/v1/cert-requests", {"crystal_id": "kui-1", "light": 1, "run_ids": [run]}).json()
    run_worker()
    sheet = as_("learner").get(f"/api/v1/cert-requests/{req['id']}").json()["sheet"]
    assert sheet["recommendation"] == "要確認"  # 助太刀を使った
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/return", {"reason": ""}).status_code == 422
    r = as_("m1").post(f"/api/v1/cert-requests/{req['id']}/return", {"reason": "助太刀なしで、もう一度挑んでください。"})
    assert r.json()["status"] == "returned"
    assert light_of(as_, "kui-1") == 0
    # 差し戻された記録は、もう一度は使えない。一覧にも「申請に使える勝ち」として出さない（レビュー M-4）
    reuse = as_("learner").post("/api/v1/cert-requests", {"crystal_id": "kui-1", "light": 1, "run_ids": [run]})
    assert reuse.status_code == 422 and "前の申請で使いました" in reuse.json()["message"]
    b4 = {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}["b4"]
    assert b4["status"] == "open" and b4["won_run_id"] is None
    run2, outs2 = fight(
        as_,
        "b4",
        [
            {"action": "ally"},
            {"action": "tech", "tech_id": "kui-2", "stop_pos": 0.5},
            {"action": "tech", "tech_id": "kui-0", "stop_pos": 0.5},
        ],
    )
    assert outs2[-1]["status"] == "won"
    b4 = {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}["b4"]
    assert b4["status"] == "won" and b4["won_run_id"] == run2
    again = as_("learner").post("/api/v1/cert-requests", {"crystal_id": "kui-1", "light": 1, "run_ids": [run2]})
    assert again.status_code == 200 and again.json()["id"] != req["id"]
    assert as_("learner").post(f"/api/v1/cert-requests/{again.json()['id']}/withdraw").json()["status"] == "withdrawn"


def test_practice_request_goes_to_supervisor(as_: Any, consented_all: None) -> None:
    assert light_of(as_, "kui-2") == 1
    assert as_("learner").post("/api/v1/cert-requests", {"crystal_id": "kui-2", "light": 3, "run_ids": []}).status_code == 409
    body = {
        "crystal_id": "kui-2",
        "light": 2,
        "period": "2026年10月",
        "site": "試験現場A",
        "did": "杭の打止め管理を担当した",
        "verifier": "潮見 匠",
    }
    req = as_("learner").post("/api/v1/cert-requests", body).json()
    assert req["kind"] == "practice"
    run_worker()
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify").json()["status"] == "certified"
    assert light_of(as_, "kui-2") == 2


def test_tc07_cannot_certify_own_request(as_: Any, consented_all: None) -> None:
    m1 = person_id("m1")
    rid = q(
        "ops",
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by, status) "
        "VALUES (:m, 'kozo-0', 1, 'initial', '{}', :m, 'submitted') RETURNING id",
        m=m1,
    )[0]["id"]
    q("ops", "UPDATE cert_request SET status = 'waiting' WHERE id = :r", r=rid)
    r = as_("m1").post(f"/api/v1/cert-requests/{rid}/certify")
    assert r.status_code == 403 and r.json()["code"] == "self_certify"
    q("ops", "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=rid)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/v1/agent/cert-requests/00000000-0000-0000-0000-000000000000/certify"),
        ("put", "/api/v1/agent/admin/roles"),
        ("post", "/api/v1/agent/me/consent"),
        ("put", "/api/v1/agent/me/mentor-profile"),
        ("post", "/api/v1/agent/board/versions/2/publish"),
        ("delete", "/api/v1/agent/data/delete"),
        ("post", "/api/v1/cert-requests/00000000-0000-0000-0000-000000000000/certify"),
        ("put", "/api/v1/admin/roles"),
    ],
)
def test_tc04_agent_forbidden_operations(as_: Any, method: str, path: str) -> None:
    before = q("ops", "SELECT count(*) AS n FROM audit_log WHERE actor_kind = 'agent' AND result = 'denied'")[0]["n"]
    c = as_("agent")
    r = c.delete(path) if method == "delete" else getattr(c, method)(path, {})
    assert r.status_code == 403
    after = q("ops", "SELECT count(*) AS n FROM audit_log WHERE actor_kind = 'agent' AND result = 'denied'")[0]["n"]
    assert after == before + 1  # 操作ログに「拒否」が残る


def test_agent_drafts_battle_and_expert_confirms(as_: Any, consented_all: None) -> None:
    body = {
        "id": "b9",
        "crystal_id": "kozo-1",
        "light": 1,
        "foe_name": "反力の小鬼",
        "art": "statue",
        "intro": "支点にひそむ。",
        "hp": 60,
        "tech_ids": ["kozo-0", "kozo-1", "kozo-2", "kozo-3", "kozo-4", "kozo-5"],
        "ally_label": "灘 浩一郎",
        "stances": [
            {"no": i, "name": f"構え{i}", "omen": "予告", "weak_ids": ["kozo-0"], "damage": 10, "why": "理由"} for i in range(3)
        ],
    }
    bad = body | {"tech_ids": ["kozo-0", "kozo-1"]}
    assert as_("agent").post("/api/v1/agent/battle-defs", bad).status_code == 422
    r = as_("agent").post("/api/v1/agent/battle-defs", body)
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert "b9" not in {b["id"] for b in as_("learner").get("/api/v1/battles").json()}  # 下書きは使わない（FR-BT-08）
    assert as_("learner").post("/api/v1/battle-defs/b9/1/confirm").status_code == 403
    assert as_("m1").post("/api/v1/battle-defs/b9/1/confirm").status_code == 200
    assert "b9" in {b["id"] for b in as_("learner").get("/api/v1/battles").json()}


def test_audit_view_and_dual_duty(as_: Any, consented_all: None) -> None:
    a = as_("m1").get("/api/v1/admin/audit?action=cert.").json()
    assert a["chain_broken_at"] is None and any(i["action"] == "cert.certify" for i in a["items"])
    # 兼務: 技術者（m1）が認定と設定変更の両方を行うと、一覧に出る（SEC-10）
    learner = person_id("learner")
    assert as_("m1").put("/api/v1/admin/roles", {"person_id": learner, "add": ["learner"]}).status_code == 200
    dd = as_("m1").get("/api/v1/admin/dual-duty").json()
    assert [d["actor_id"] for d in dd] == [person_id("m1")]


def test_m4_only_assigned_people_can_certify(as_: Any, consented_all: None) -> None:
    """役割はあっても担当でない人は認められない（分野の認定者でない専門者・本人の上司でない上司・資格を外した認定者）。"""
    m2 = person_id("m2")
    assert as_("m1").put("/api/v1/admin/roles", {"person_id": m2, "add": ["expert", "supervisor"]}).status_code == 200
    v = as_("m2").get("/api/v1/me").json()["consent_version"]
    assert as_("m2").post("/api/v1/me/consent", {"version": v}).status_code == 200
    run, outs = fight(
        as_,
        "b3",
        [
            {"action": "tech", "tech_id": "katawaku-6", "stop_pos": 0.5},  # 72
            {"action": "tech", "tech_id": "kozo-4", "stop_pos": 0.5},  # 54
            {"action": "tech", "tech_id": "katawaku-7", "stop_pos": 0.5},  # 72 で体力 190 を超える
        ],
    )
    assert outs[-1]["status"] == "won", outs[-1]
    req = as_("learner").post("/api/v1/cert-requests", {"crystal_id": "katawaku-6", "light": 3, "run_ids": [run]}).json()
    prac = (
        as_("learner")
        .post(
            "/api/v1/cert-requests",
            {
                "crystal_id": "kozo-2",
                "light": 2,
                "period": "2026年9月",
                "site": "試験現場B",
                "did": "断面性能を計算した",
                "verifier": "潮見 匠",
            },
        )
        .json()
    )
    run_worker()
    assert as_("m2").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 403  # 分野の認定者でない専門者
    assert as_("m2").post(f"/api/v1/cert-requests/{prac['id']}/certify").status_code == 403  # 本人の上司でない上司
    assert req["id"] not in {t["id"] for t in as_("m2").get("/api/v1/cert-requests?scope=todo").json()}
    assert as_("m2").get(f"/api/v1/cert-requests/{req['id']}").status_code == 403
    # 認定者の資格を外すと、m1 も認められない
    body = {"kind": "certifier", "field_id": "katawaku", "person_id": person_id("m1")}
    assert as_("m1").put("/api/v1/admin/certifiers", body | {"action": "revoke"}).status_code == 200
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify").status_code == 403
    assert as_("m1").put("/api/v1/admin/certifiers", body | {"action": "grant"}).status_code == 200
    assert as_("m1").post(f"/api/v1/cert-requests/{req['id']}/certify").json()["status"] == "certified"


def test_agent_with_widened_operations_still_cannot_certify(as_: Any, consented_all: None) -> None:
    """アカウント表に人の操作を足しても、HUMAN_ONLY で止まる（API）。DB でも light_record に書けない（TC-05）。"""
    q(
        "ops",
        "UPDATE agent_account SET operations = operations || ARRAY['cert.decide','admin.roles','board.publish'] "
        "WHERE name = 'mscb-worker'",
    )
    try:
        rid = q("ops", "SELECT id FROM cert_request WHERE status = 'waiting' LIMIT 1")
        target = str(rid[0]["id"]) if rid else "00000000-0000-0000-0000-000000000000"
        assert as_("agent").post(f"/api/v1/agent/cert-requests/{target}/certify", {}).status_code == 403
        assert as_("agent").put("/api/v1/agent/admin/roles", {}).status_code == 403
        assert as_("agent").post("/api/v1/agent/board/versions/2/publish", {}).status_code == 403
    finally:
        q(
            "ops",
            "UPDATE agent_account SET operations = array_remove(array_remove(array_remove(operations, 'cert.decide'), "
            "'admin.roles'), 'board.publish') WHERE name = 'mscb-worker'",
        )


def test_sheet_timeout_moves_to_waiting_without_sheet(as_: Any, consented_all: None) -> None:
    from mscb_worker.tasks import agent_id, timeout_unsheeted

    learner = person_id("learner")
    rid = q(
        "ops",
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by, created_at) "
        "VALUES (:l, 'kozo-9', 1, 'battle', CAST(:e AS jsonb), :l, now() - interval '11 minutes') RETURNING id",
        l=learner,
        e='{"run_ids": []}',
    )[0]["id"]
    assert timeout_unsheeted(agent_id()) >= 1
    assert q("ops", "SELECT status, sheet FROM cert_request WHERE id = :r", r=rid)[0] == {"status": "waiting", "sheet": None}
    q("ops", "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=rid)


def test_mark_stale_boundary(as_: Any, consented_all: None) -> None:
    # 確認待ちのまま 14日（MSCB_CERT_STALE_DAYS）を過ぎた申請だけに印を付ける。境界の前後と、操作ログを確かめる
    from mscb_worker.tasks import agent_id, mark_stale

    learner = person_id("learner")
    ids = {}
    for crystal, age in (("kozo-8", "14 days 1 minute"), ("kozo-7", "13 days 23 hours 59 minutes")):
        ids[crystal] = q(
            "ops",
            "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, status, created_by, created_at) "
            "VALUES (:l, :c, 1, 'battle', CAST(:e AS jsonb), 'waiting', :l, now() - CAST(:a AS interval)) RETURNING id",
            l=learner,
            c=crystal,
            e='{"run_ids": []}',
            a=age,
        )[0]["id"]
    before = q("ops", "SELECT count(*) AS n FROM audit_log WHERE action = 'cert.stale_mark'")[0]["n"]
    try:
        assert mark_stale(agent_id()) == 1
        marked = {
            r["id"]: r["m"]
            for r in q(
                "ops", "SELECT id, stale_marked_at IS NOT NULL AS m FROM cert_request WHERE id = ANY(:i)", i=list(ids.values())
            )
        }
        assert marked == {ids["kozo-8"]: True, ids["kozo-7"]: False}
        assert q("ops", "SELECT count(*) AS n FROM audit_log WHERE action = 'cert.stale_mark'")[0]["n"] == before + 1
        assert mark_stale(agent_id()) == 0  # 2回目は付け直さない
    finally:
        q("ops", "UPDATE cert_request SET status = 'withdrawn' WHERE id = ANY(:i)", i=list(ids.values()))


def test_agent_map_respects_min_people(as_: Any, consented_all: None) -> None:
    assert as_("agent").get("/api/v1/agent/map").json() == {"available": False, "items": []}  # 数える対象が5名未満
