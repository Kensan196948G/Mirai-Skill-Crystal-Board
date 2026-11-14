"""入口の入力の検査（2026-11-15 Deep Debug、独立調査の指摘 F-1〜F-4）。

形の正しくない本文（NaN・1e999・型の違い）で 500 にならず 422 を返すこと、
拒否した操作は、本文が壊れていても操作ログに「拒否」として必ず残ることを確かめる。
"""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import person_id, q


def raw(as_: Any, who: str, method: str, path: str, body: str) -> Any:
    c = as_(who)
    return c.tc.request(method, path, content=body, headers=c._h({"Content-Type": "application/json"}, True))


def denied(action: str) -> int:
    return int(q("ops", "SELECT count(*) AS n FROM audit_log WHERE action = :a AND result = 'denied'", a=action)[0]["n"])


# ---- F-1: 拒否の記録 ----


@pytest.mark.parametrize(
    ("path", "body", "action"),
    [
        ("/api/v1/admin/roles", '{"person_id": NaN}', "admin.roles"),
        ("/api/v1/admin/certifiers", '{"field_id": Infinity}', "admin.roles"),
        ("/api/v1/admin/ai-switches", '{"feature": -Infinity}', "ai.switch"),
        ("/api/v1/admin/roles", '{"person_id": "a\\u0000b"}', "admin.roles"),  # jsonb は NUL を受け付けない
        ("/api/v1/admin/ai-switches", '{"feature": "\\ud800"}', "ai.switch"),  # 単独のサロゲートは UTF-8 にできない
    ],
)
def test_denied_is_logged_even_with_nan(as_: Any, consented_all: None, path: str, body: str, action: str) -> None:
    before = denied(action)
    assert raw(as_, "learner", "PUT", path, body).status_code == 403
    assert denied(action) == before + 1


def test_denied_target_is_bounded(as_: Any, consented_all: None) -> None:
    # 本文の値をそのまま記録すると、1件ごとに巨大な行を書ける（ログを膨らませる）
    assert as_("learner").put("/api/v1/admin/roles", {"person_id": "x" * 100_000}).status_code == 403
    size = q(
        "ops", "SELECT length(target::text) AS n FROM audit_log WHERE action = 'admin.roles' ORDER BY chain_seq DESC LIMIT 1"
    )
    assert size[0]["n"] <= 1000


# ---- F-2: 大きすぎる数 ----


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/v1/cert-requests", '{"crystal_id": "kozo-9", "light": 1e999}'),
        ("POST", "/api/v1/me/consent", '{"version": 1e999}'),
        ("PUT", "/api/v1/me/profile", '{"sites": 1e999}'),
        ("PUT", "/api/v1/me/profile", '{"years": -1e999}'),
    ],
)
def test_overflowing_numbers_are_422(as_: Any, consented_all: None, method: str, path: str, body: str) -> None:
    assert raw(as_, "learner", method, path, body).status_code == 422


# ---- F-4: 本文の形 ----


def test_board_change_item_shapes_are_422(as_: Any, consented_all: None) -> None:
    m1 = as_("m1")
    assert m1.post("/api/v1/board/changes", {"note": "n", "items": ["x"]}).status_code == 422
    assert m1.post("/api/v1/board/changes", {"note": "n", "items": "x"}).status_code == 422
    no = m1.post("/api/v1/board/changes", {"note": "形の試験"}).json()["version"]
    for item in (
        {"kind": "add", "target": "kozo-new", "payload": "s", "reason": "r"},
        {"kind": "edit", "target": "kozo-0", "payload": "name", "reason": "r"},
        {"kind": "edit", "target": "kozo-0", "payload": {"name": 3}, "reason": "r"},
    ):
        assert m1.post(f"/api/v1/board/changes/{no}/items", item).status_code == 422, item


def test_admin_shapes_are_422(as_: Any, consented_all: None) -> None:
    m1 = as_("m1")
    learner = person_id("learner")
    assert m1.put("/api/v1/admin/roles", {"person_id": learner, "add": 5}).status_code == 422
    assert m1.put("/api/v1/admin/roles", {"person_id": learner, "remove": "learner"}).status_code == 422
    body = {"kind": "certifier", "action": "grant", "field_id": {"a": 1}, "person_id": learner}
    assert m1.put("/api/v1/admin/certifiers", body).status_code == 422
    body = {"kind": "supervisor", "action": "grant", "learner_id": 5, "supervisor_id": {}}
    assert m1.put("/api/v1/admin/certifiers", body).status_code == 422


def test_mentor_years_must_be_integer(as_: Any, consented_all: None) -> None:
    assert as_("m1").put("/api/v1/me/mentor-profile", {"years": True, "tags": []}).status_code == 422
    assert as_("m1").put("/api/v1/me/mentor-profile", {"years": 1.5, "tags": []}).status_code == 422


def test_agent_sheet_and_battle_shapes_are_422(as_: Any, consented_all: None) -> None:
    learner = person_id("learner")
    rid = q(
        "ops",
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
        "VALUES (:l, 'kozo-6', 1, 'battle', CAST(:e AS jsonb), :l) RETURNING id",
        l=learner,
        e='{"run_ids": []}',
    )[0]["id"]
    try:
        assert as_("agent").post(f"/api/v1/agent/cert-requests/{rid}/sheet", {"sheet": [1]}).status_code == 422
        assert as_("agent").post(f"/api/v1/agent/cert-requests/{rid}/sheet", {"sheet": "x"}).status_code == 422
    finally:
        q("ops", "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=rid)
    techs = ["kozo-0", "kozo-1", "kozo-2", "kozo-3", "kozo-4", "kozo-5"]
    base = {
        "id": "bx",
        "crystal_id": "kozo-1",
        "light": 1,
        "hp": 100,
        "foe_name": "f",
        "art": "shade",
        "intro": "i",
        "tech_ids": techs,
    }
    for bad in (
        base | {"stances": ["x", "y", "z"]},
        base | {"stances": [{"no": 0}, {"no": 1}, {"no": 2}]},
        base | {"tech_ids": [{}, {}, {}, {}, {}, {}], "stances": []},
        base | {"stances": "abc"},
    ):
        assert as_("agent").post("/api/v1/agent/battle-defs", bad).status_code == 422, bad
    # 灯と体力の真偽値は、構えが正しくても通さない（構えが欠けて先に 422 になる形では試せないため分ける）
    stances = [
        {"no": i, "name": f"構え{i}", "omen": "兆し", "weak_ids": ["kozo-0"], "damage": 10, "why": "理由"} for i in range(3)
    ]
    ok = base | {"stances": stances}
    for bad in (ok | {"light": True}, ok | {"hp": True}):
        assert as_("agent").post("/api/v1/agent/battle-defs", bad).status_code == 422, bad


# ---- F-3: 盤の更新案で結晶を足す項目 ----


def test_add_item_is_checked_when_added(as_: Any, consented_all: None) -> None:
    m1 = as_("m1")
    no = m1.post("/api/v1/board/changes", {"note": "足す項目の試験"}).json()["version"]
    used = q("ops", "SELECT sort FROM crystal WHERE field_id = 'kozo' AND NOT deep ORDER BY sort LIMIT 1")[0]["sort"]

    def add(target: str, sort: Any) -> int:
        item = {
            "kind": "add",
            "target": target,
            "reason": "r",
            "payload": {"field_id": "kozo", "name": f"新しい技{target}", "sort": sort},
        }
        return int(m1.post(f"/api/v1/board/changes/{no}/items", item).status_code)

    assert add("Bad_ID", 900) == 422  # 番号の形（小文字・数字・ハイフン）
    assert add("kozo-x1", True) == 422  # 真偽値は並び順ではない
    assert add("kozo-x2", 2**40) == 422  # int の範囲を超える
    assert add("kozo-x3", used) == 422  # 同じ分野・深さの並び順と重なる
    assert add("kozo-x4", 900) == 200
    assert add("kozo-x5", 900) == 422  # 同じ案の中の項目とも重ならない


def test_crossing_drafts_stop_with_a_clear_message(as_: Any, consented_all: None) -> None:
    # 別の案が同じ結晶を先に公開したら、あとの案は DB の制約ではなく「つくり直し」を求める言葉で止まる（F-3）
    m1, ex = as_("m1"), as_("exec")
    item = {"kind": "add", "target": "kozo-zz", "reason": "r", "payload": {"field_id": "kozo", "name": "交差の試験", "sort": 950}}
    nos = []
    for note in ("案A", "案B"):
        no = m1.post("/api/v1/board/changes", {"note": note, "items": [item]}).json()["version"]
        assert m1.post(f"/api/v1/board/changes/{no}/submit").status_code == 200
        assert ex.post(f"/api/v1/board/versions/{no}/approve").status_code == 200
        nos.append(no)
    assert m1.post(f"/api/v1/board/versions/{nos[0]}/publish").status_code == 200
    r = m1.post(f"/api/v1/board/versions/{nos[1]}/publish")
    assert r.status_code == 409 and "つくり直して" in r.json()["message"], r.text
