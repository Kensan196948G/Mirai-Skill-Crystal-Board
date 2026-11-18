"""前提の灯による挑戦ロックと、認定の申請のロック（設計メモ §4.2、決定 2026-11-18）。"""

from __future__ import annotations

from typing import Any

from .conftest import ops, publish_stage_pilot


def test_prerequisite_light_locks_battle(as_: Any, consented_all: None) -> None:
    # 段階を持つ版を公開する（試験用 DB の中だけ。人の承認・公開の代わりではない）
    ops("load-stage-pilot")
    ch = as_("m1").get("/api/v1/board/changes").json()
    no = next(c["no"] for c in ch if c["note"].startswith("段階と前提の辺のパイロット"))
    assert as_("m1").post(f"/api/v1/board/changes/{no}/submit").status_code == 200
    assert as_("exec").post(f"/api/v1/board/versions/{no}/approve").status_code == 200
    assert as_("m1").post(f"/api/v1/board/versions/{no}/publish").status_code == 200

    bs = {b["id"]: b for b in as_("learner").get("/api/v1/battles").json()}

    # b1 = concrete-4（専門）。前提 concrete-2（専門）・concrete-3（専門）の灯2以上を満たす
    assert bs["b1"]["status"] == "open"
    assert bs["b1"]["locked_by"] is None

    # b3 = katawaku-6（高度）。前提 katawaku-5（高度）の灯3が必要だが、学習者は灯2 → 止まる
    assert bs["b3"]["status"] == "locked"
    assert bs["b3"]["locked_by"] == {
        "crystal_id": "katawaku-5",
        "name": "支保工設計計算書の読解",
        "need": 3,
    }

    # 開始も同じ判定で 403
    r = as_("learner").post("/api/v1/battles/b3/runs")
    assert r.status_code == 403 and r.json()["code"] == "battle_locked"
    assert as_("learner").post("/api/v1/battles/b1/runs").status_code == 200


def test_prerequisite_light_locks_cert_request(as_: Any, consented_all: None) -> None:
    """前提の灯が足りないと、認定の申請も 409 で止まる（決定 2026-11-18。挑戦ロックと同じ規則）。"""
    publish_stage_pilot(as_)

    # katawaku-9 は、前提 katawaku-6（段階3）の灯3が要る。学習者は灯2なので止まる
    blocked = {
        "crystal_id": "katawaku-9",
        "light": 2,
        "period": "2026-04〜2026-09",
        "site": "試験現場",
        "did": "特殊支保工の検討",
        "verifier": "上司",
    }
    r = as_("learner").post("/api/v1/cert-requests", blocked)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "prerequisite_missing"
    assert r.json()["message"] == "前提「主桁・大引の照査」の技能の灯がともると申請できます。"
    # 止めた申請は作らない（はじめの登録の申請は、認定済みで残っている）
    open_now = [
        q
        for q in as_("learner").get("/api/v1/cert-requests").json()
        if q["crystal_id"] == "katawaku-9" and q["status"] in ("submitted", "waiting")
    ]
    assert open_now == []

    # 前提の灯がそろっている技は、従来どおり申請できる（katawaku-8 は前提 katawaku-2 の灯2を満たす）
    allowed = {
        "crystal_id": "katawaku-8",
        "light": 2,
        "period": "2026-04〜2026-09",
        "site": "試験現場",
        "did": "脱型時期の判断",
        "verifier": "上司",
    }
    r = as_("learner").post("/api/v1/cert-requests", allowed)
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "practice" and r.json()["crystal_id"] == "katawaku-8"
    assert as_("learner").post(f"/api/v1/cert-requests/{r.json()['id']}/withdraw").status_code == 200
