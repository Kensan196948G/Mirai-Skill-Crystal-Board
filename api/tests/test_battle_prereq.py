"""前提の灯による挑戦ロック（設計メモ §4.2 の決定）。"""

from __future__ import annotations

from typing import Any

from .conftest import ops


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
