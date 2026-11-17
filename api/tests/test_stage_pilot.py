"""段階と前提の辺（面と深度のパイロット）。版1は段階を持たず、パイロットの下書きと公開版だけが持つ。"""

from __future__ import annotations

from typing import Any

from .conftest import ops


def crystals(board: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for f in board["fields"] for c in f["crystals"]}


def test_stage_pilot(as_: Any, consented_all: None) -> None:
    # 版1は段階を持たない（サンプル一致の見た目を変えない）
    v1 = crystals(as_("exec").get("/api/v1/board?version=1").json())
    assert v1["katawaku-3"]["stage"] is None and v1["katawaku-3"]["requires"] == []

    ops("load-stage-pilot")
    ch = as_("m1").get("/api/v1/board/changes").json()
    pilot = next(c for c in ch if c["note"].startswith("段階と前提の辺のパイロット"))
    no = pilot["no"]
    assert pilot["status"] == "draft" and len(pilot["items"]) == 21

    preview = crystals(as_("exec").get(f"/api/v1/board?version={no}").json())
    assert preview["katawaku-3"]["stage"] == 1 and preview["katawaku-3"]["requires"] == ["katawaku-0"]
    assert preview["katawaku-d0"]["stage"] == 4 and preview["katawaku-d0"]["requires"] == ["katawaku-9"]
    assert preview["concrete-9"]["stage"] == 3
    assert preview["kozo-0"]["stage"] is None  # 段階を持たない分野は、これまでどおり
    assert as_("learner").get(f"/api/v1/board?version={no}").status_code == 403

    # 公開すると、公開版のスナップショットにも段階が残る
    assert as_("m1").post(f"/api/v1/board/changes/{no}/submit").status_code == 200
    assert as_("exec").post(f"/api/v1/board/versions/{no}/approve").status_code == 200
    assert as_("m1").post(f"/api/v1/board/versions/{no}/publish").status_code == 200
    live = crystals(as_("learner").get("/api/v1/board").json())
    assert live["katawaku-3"]["stage"] == 1 and live["katawaku-3"]["requires"] == ["katawaku-0"]
    assert crystals(as_("exec").get("/api/v1/board?version=1").json())["katawaku-3"]["stage"] is None

    # 段階と前提の検査（公開版を土台にした新しい案で）
    no2 = as_("m1").post("/api/v1/board/changes", {"note": "段階の検査"}).json()["version"]

    def item(payload: dict[str, Any], target: str = "katawaku-3", kind: str = "edit") -> int:
        body: dict[str, Any] = {"kind": kind, "target": target, "reason": "検査", "payload": payload}
        return as_("m1").post(f"/api/v1/board/changes/{no2}/items", body).status_code

    assert item({"stage": 5}) == 422
    assert item({"stage": 0}) == 422
    assert item({"stage": 1, "requires": ["katawaku-3"]}) == 422  # 自分を前提にする
    assert item({"stage": 1, "requires": ["kozo-0"]}) == 422  # 別の分野を前提にする
    assert item({"stage": 1, "requires": ["katawaku-4"]}) == 422  # 前提（専門）がこの技（基本）より深い
    assert item({"stage": 1, "requires": ["katawaku-0", "katawaku-1", "katawaku-2", "katawaku-8"]}) == 422  # 4 つ
    assert item({"stage": 1, "requires": ["katawaku-3"]}, target="katawaku-0") == 422  # 輪になる
    assert item({"stage": 2, "requires": ["katawaku-0"]}) == 200
    # 足す結晶にも段階と前提を持てる
    assert (
        item(
            {"field_id": "katawaku", "name": "試験の技", "sort": 90, "stage": 2, "requires": ["katawaku-0"]},
            target="katawaku-90",
            kind="add",
        )
        == 200
    )
