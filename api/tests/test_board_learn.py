"""盤の版（PoC 合格条件④、TC-13）、導きの線（TC-15）、技術の見取り図（TC-14）、師匠を探す（TC-16）。"""

from __future__ import annotations

import os
from typing import Any

from .conftest import q


def crystals(board: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for f in board["fields"] for c in f["crystals"]}


def test_board_v1_matches_sample(as_: Any, consented_all: None) -> None:
    b = as_("learner").get("/api/v1/board").json()
    cs = crystals(b)
    assert b["version"]["no"] == 1
    assert [a["id"] for a in b["areas"]] == ["seko", "sekkei", "senmon"]  # 洋上・環境はまだ現れていない
    assert sum(1 for c in cs.values() if c["state"] != "dormant") == 66  # TC-12 と同じ66個
    assert cs["katawaku-d0"]["state"] == "dormant" and cs["katawaku-d0"]["name"] == "まだ生まれていない結晶"
    assert cs["kozo-d0"]["state"] == "normal"  # 語り手が確かめた種は、深層の結晶になっている
    assert cs["concrete-0"]["light"] == 4
    # 経営・WGには個人の灯を返さない
    assert all(c["light"] is None for c in crystals(as_("exec").get("/api/v1/board").json()).values())


def test_tc13_publish_next_version_and_roll_back(as_: Any, consented_all: None) -> None:
    lights_before = q("ops", "SELECT count(*) AS n FROM light_record")[0]["n"]
    ch = as_("m1").get("/api/v1/board/changes").json()
    v2 = next(c for c in ch if c["no"] == 2)
    assert v2["status"] == "draft" and len(v2["items"]) == 8
    # 承認前の案を、経営・WGは盤で見られる（SP-ER: 案の版を盤で見てから承認する）
    preview = as_("exec").get("/api/v1/board?version=2").json()
    assert "shin" in [a["id"] for a in preview["areas"]] and preview["version"]["status"] == "draft"
    assert as_("learner").get("/api/v1/board?version=2").status_code == 403
    # 下書きは承認できない。専門者が承認を求め、経営・WGが承認し、管理者が公開する
    assert as_("exec").post("/api/v1/board/versions/2/approve").status_code == 409
    assert as_("exec").post("/api/v1/board/changes/2/submit").status_code == 403
    assert as_("m1").post("/api/v1/board/changes/2/submit").status_code == 200
    assert as_("m1").post("/api/v1/board/versions/2/approve").status_code == 403  # 専門者・管理者は承認できない
    assert as_("exec").post("/api/v1/board/versions/2/approve").status_code == 200
    assert as_("exec").post("/api/v1/board/versions/2/publish").status_code == 403
    assert as_("m1").post("/api/v1/board/versions/2/publish").status_code == 200
    b2 = as_("learner").get("/api/v1/board").json()
    cs = crystals(b2)
    assert b2["version"]["no"] == 2 and "shin" in [a["id"] for a in b2["areas"]]
    assert cs["kotei-0"]["state"] == "fading" and cs["yojo-0"]["state"] == "normal" and "ict-d0" in cs
    # 前の版に戻す: 版1の中身を写した版3を公開する。灯の履歴は消さない
    r = as_("m1").post("/api/v1/board/versions/1/rollback")
    assert r.status_code == 200 and r.json()["version"] == 3
    b3 = as_("learner").get("/api/v1/board").json()
    assert b3["version"]["no"] == 3 and "shin" not in [a["id"] for a in b3["areas"]]
    assert crystals(b3)["kotei-0"]["state"] == "normal" and "yojo-0" not in crystals(b3)
    assert {k: v["state"] for k, v in crystals(b3).items()} == {
        k: v["state"] for k, v in crystals(as_("exec").get("/api/v1/board?version=1").json()).items()
    }
    assert q("ops", "SELECT count(*) AS n FROM light_record")[0]["n"] == lights_before
    vs = as_("exec").get("/api/v1/board/versions").json()
    assert [(v["no"], v["status"], v["rollback_of"]) for v in vs] == [
        (3, "published", 1),
        (2, "published", None),
        (1, "published", None),
    ]
    assert as_("learner").get("/api/v1/board?version=1").status_code == 403  # 過去の版は経営・WGと管理者だけ


def test_change_item_rules(as_: Any, consented_all: None) -> None:
    no = as_("m1").post("/api/v1/board/changes", {"note": "試験の案"}).json()["version"]
    assert (
        as_("m1").post(f"/api/v1/board/changes/{no}/items", {"kind": "gone", "target": "kozo-0", "reason": "x"}).status_code
        == 422
    )  # 風化中でない
    assert (
        as_("m1").post(f"/api/v1/board/changes/{no}/items", {"kind": "fade", "target": "kozo-0", "reason": "古い"}).status_code
        == 200
    )
    assert (
        as_("m1")
        .post(
            f"/api/v1/board/changes/{no}/items",
            {"kind": "add", "target": "kozo-0", "reason": "x", "payload": {"field_id": "kozo", "name": "x", "sort": 99}},
        )
        .status_code
        == 422
    )  # 番号が重なる
    assert as_("m1").post(f"/api/v1/board/changes/{no}/submit").status_code == 200
    assert (
        as_("m1").post(f"/api/v1/board/changes/{no}/items", {"kind": "fade", "target": "kozo-1", "reason": "x"}).status_code
        == 409
    )  # 下書きでない
    assert as_("exec").post(f"/api/v1/board/versions/{no}/return").status_code == 200
    ag = as_("agent").post(
        "/api/v1/agent/board/changes",
        {"note": "エージェントの案", "items": [{"kind": "fade", "target": "kozo-2", "reason": "使われていない"}]},
    )
    assert ag.status_code == 200 and ag.json()["status"] == "draft"


def test_tc15_wish_rule_fallback_and_ai_switch(as_: Any, consented_all: None) -> None:
    r = as_("learner").post("/api/v1/wish", {"text": "現場所長になりたい"}).json()
    assert r["read"] is True and r["method"] == "rule" and r["notice"] == "決められた規則で提案しました。"
    assert r["title"] == "現場を束ねる所長への道" and 0 < len(r["seq"]) <= 14
    assert all(len(p["todo"]) <= 4 for p in r["parts"])
    assert as_("m1").put("/api/v1/admin/ai-switches", {"feature": "wish", "enabled": False}).status_code == 200
    r = as_("learner").post("/api/v1/wish", {"text": "将来、技術部で設計を担当したい"}).json()
    assert r["notice"] == "AIの機能は、管理者が止めています。決められた規則で提案します。" and r["read"] is True
    assert as_("m1").put("/api/v1/admin/ai-switches", {"feature": "wish", "enabled": True}).status_code == 200
    unread = as_("learner").post("/api/v1/wish", {"text": "あいうえお"}).json()
    assert unread["read"] is False and unread["seq"] == [] and "読み取れませんでした" in unread["message"]
    assert as_("learner").get("/api/v1/wish/latest").json()["route"]["read"] is False
    assert as_("learner").delete("/api/v1/wish/latest").status_code == 200
    assert as_("learner").get("/api/v1/wish/latest").json()["route"] is None
    assert as_("learner").post("/api/v1/wish", {"text": "x" * 201}).status_code == 422


def test_wish_masks_personal_info_before_ai(as_: Any, consented_all: None) -> None:
    as_("learner").post("/api/v1/wish", {"text": "港湾の仕事がしたい。連絡は taro@example.com まで"})
    row = q("ops", "SELECT input_summary FROM ai_call ORDER BY id DESC LIMIT 1")[0]
    assert "pii=email" in row["input_summary"] and "taro@" not in row["input_summary"]


def test_tc14_map_hides_individuals(as_: Any, consented_all: None) -> None:
    m = as_("exec").get("/api/v1/map").json()
    assert m["available"] is True and m["includes_dummy"] is True and m["notice"] == "仮データを含みます"
    assert set(m["summary"]) == {"lack", "solo", "flow", "ok"}
    assert all(set(i) == {"crystal_id", "name", "field_name", "ex", "lr", "risk"} for i in m["items"])
    assert m["matrix"] is None  # 仮データのときは、本部×段階の人数を出さない
    assert m["matrix_note"] == "仮データを含むときは、本部×段階の人数は出しません。"
    assert m["person_matrix"] is None  # 仮データのときは、所属本部×段階の人数も出さない
    from mscb import config

    os.environ["MSCB_MAP_DUMMY_ENABLED"] = "false"
    config.get_settings.cache_clear()
    try:
        m = as_("exec").get("/api/v1/map").json()
        assert m["available"] is False  # 数える対象が5名未満なら、実データの集計を出さない
    finally:
        os.environ.pop("MSCB_MAP_DUMMY_ENABLED")
        config.get_settings.cache_clear()


def test_tc16_mentor_search_and_withdraw(as_: Any, consented_all: None) -> None:
    r = as_("learner").get("/api/v1/mentors/search", params={"q": "鋼管杭の衝撃載荷試験に詳しい人は？"}).json()
    assert r["results"][0]["name"] == "浜崎 澪" and r["results"][0]["badge"] == "公開を承諾"
    assert len(as_("learner").get("/api/v1/mentors/search", params={"q": "支保工の計算書を見てほしい"}).json()["results"]) <= 3
    names = [x["name"] for x in as_("learner").get("/api/v1/mentors/search", params={"q": "支保工"}).json()["results"]]
    assert "潮見 匠" in names
    assert as_("m1").put("/api/v1/me/mentor-profile", {"public": False, "tags": ["支保工"]}).status_code == 200
    r = as_("learner").get("/api/v1/mentors/search", params={"q": "支保工"}).json()
    assert r["results"] == [] and r["message"].startswith("一致する相談先が見つかりませんでした")
    assert as_("exec").get("/api/v1/mentors/search", params={"q": "支保工"}).status_code == 403


def test_reports(as_: Any, consented_all: None) -> None:
    ok = as_("learner").post("/api/v1/reports", {"target_kind": "battle", "target_ref": "b1", "body": "説明が分かりにくい"})
    assert ok.status_code == 200
    assert as_("learner").post("/api/v1/reports", {"target_kind": "x", "target_ref": "b1", "body": "a"}).status_code == 422
