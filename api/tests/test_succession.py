"""技術継承（技ごとに、あと何年で途絶えるか）の規則と、その集計（決定 2026-11-18）。

人数は v_map_population（同意した本人役割の人）だけを数え、個人の名前・灯は返さない。
年数は、本人が申告した「あと何年この仕事を続けるか」から出し、未入力なら出さない（推測で埋めない）。
"""

from __future__ import annotations

import json
import os
from typing import Any

from sqlalchemy import text

from mscb.people import HORIZON_MISSING_NOTE, RISK_ORDER, SOLO_NOTE, succession_risk

from .conftest import publish_stage_pilot, q, raw_engine

ADMIN = "m1@mscb.example.invalid"
M2 = "m2@mscb.example.invalid"
M3 = "m3@mscb.example.invalid"
M4 = "m4@mscb.example.invalid"
M5 = "m5@mscb.example.invalid"
M6 = "m6@mscb.example.invalid"
M7 = "m7@mscb.example.invalid"
LABELS = {
    "none": "すでに途絶",
    "solo": "特定の1名に依存",
    "no_teacher": "教えられる人がいない",
    "soon": "5年以内に途絶",
    "ok": "保有",
}
ITEM_KEYS = {
    "crystal_id",
    "name",
    "field_name",
    "section_ids",
    "holders",
    "doers",
    "teachers",
    "successors",
    "with_horizon",
    "years_to_extinction",
    "years_note",
    "risk",
}


def _pid(email: str) -> str:
    return str(q("ops", "SELECT id FROM person WHERE email = :e", e=email)[0]["id"])


def _grant_learner(as_: Any, email: str) -> None:
    """本人役割を付ける（集計の母集団 v_map_population は、同意した本人役割の人だけ）。"""
    r = as_("m1").put("/api/v1/admin/roles", {"person_id": _pid(email), "add": ["learner"], "remove": []})
    assert r.status_code == 200, r.text


def _consent(as_: Any, email: str) -> None:
    c = as_(email)
    version = c.get("/api/v1/me").json()["consent_version"]
    assert c.post("/api/v1/me/consent", {"version": version}).status_code == 200


def _seed_lights(email: str, crystal_id: str, lights: list[int]) -> None:
    """はじめの登録（seed-demo と同じ仕組み）で灯を入れる。

    灯をともせるのは人だけなので、灯を確定する API は使わない。試験の前提データとして、
    管理者（人）がまとめて認めた「はじめの登録」と同じ手順で入れる。
    """
    pid, admin = _pid(email), _pid(ADMIN)
    with raw_engine("ops").begin() as conn:
        have = conn.execute(
            text("SELECT coalesce(max(light), 0) FROM light_record WHERE learner_id = :l AND crystal_id = :c"),
            {"l": pid, "c": crystal_id},
        ).scalar()
        for light in range(int(have or 0) + 1, max(lights) + 1):
            rid = conn.execute(
                text(
                    "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
                    "VALUES (:l, :c, :g, 'initial', '{}', :a) RETURNING id"
                ),
                {"l": pid, "c": crystal_id, "g": light, "a": admin},
            ).scalar()
            conn.execute(text("UPDATE cert_request SET status = 'waiting' WHERE id = :r"), {"r": rid})
            conn.execute(
                text(
                    "INSERT INTO light_record (learner_id, crystal_id, light, kind, request_id, certified_by) "
                    "VALUES (:l, :c, :g, 'initial', :r, :a)"
                ),
                {"l": pid, "c": crystal_id, "g": light, "r": rid, "a": admin},
            )
            conn.execute(
                text("UPDATE cert_request SET status = 'certified', decided_by = :a, decided_at = now() WHERE id = :r"),
                {"a": admin, "r": rid},
            )


def test_succession_rules() -> None:
    """区分と年数の規則（保有者・教えられる人・申告の有無で決まる）。"""
    assert succession_risk(0, 0, []) == {"years": 0, "risk": "none", "note": ""}
    solo = succession_risk(1, 0, [3])
    assert solo == {"years": None, "risk": "solo", "note": SOLO_NOTE}
    # 教えられる人がいない。年数は、一人でできる人の最小（全員が入力済みのときだけ）
    assert succession_risk(2, 0, [4, 7]) == {"years": 4, "risk": "no_teacher", "note": ""}
    missing = succession_risk(2, 0, [4, None])
    assert missing == {"years": None, "risk": "no_teacher", "note": HORIZON_MISSING_NOTE}
    # 5 年以内（5 を含む）と、それより先
    assert succession_risk(2, 1, [5, 9]) == {"years": 5, "risk": "soon", "note": ""}
    assert succession_risk(2, 1, [6, 9]) == {"years": 6, "risk": "ok", "note": ""}
    # 教えられる人がいても、一人でできる人の申告が欠けていれば年数は出さない
    assert succession_risk(3, 1, [6, None]) == {"years": None, "risk": "ok", "note": HORIZON_MISSING_NOTE}
    # 保有者はいるが、一人でできる人がいない
    assert succession_risk(2, 0, []) == {"years": None, "risk": "no_teacher", "note": ""}


def test_succession_needs_population(as_: Any, consented_all: None) -> None:
    """母集団が下限に満たず、仮データも使わないときは出さない（既存の見取り図と同じ流儀）。"""
    os.environ["MSCB_MAP_MIN_PEOPLE"] = "50"
    os.environ["MSCB_MAP_DUMMY_ENABLED"] = "false"
    from mscb import config

    config.get_settings.cache_clear()
    try:
        data = as_("exec").get("/api/v1/map/succession").json()
        assert set(data) == {"available", "includes_dummy", "notice", "labels", "summary", "items"}
        assert data["available"] is False and data["includes_dummy"] is False and data["items"] == []
        assert "達していません" in data["notice"]
        assert data["labels"] == LABELS
        assert data["summary"] == {"none": 0, "solo": 0, "no_teacher": 0, "soon": 0, "ok": 0, "within_5y": 0}
        # 見取り図（既存）も、同じ流儀で断る
        assert as_("exec").get("/api/v1/map").json()["available"] is False
    finally:
        os.environ.pop("MSCB_MAP_MIN_PEOPLE", None)
        os.environ.pop("MSCB_MAP_DUMMY_ENABLED", None)
        config.get_settings.cache_clear()


def test_succession_with_dummy_hides_years(as_: Any, consented_all: None) -> None:
    """仮データを含むときは、人数は実データだけ、年数は出さない（仮の人生の年数を作らない）。"""
    os.environ["MSCB_MAP_MIN_PEOPLE"] = "50"
    os.environ["MSCB_MAP_DUMMY_ENABLED"] = "true"
    from mscb import config

    config.get_settings.cache_clear()
    try:
        data = as_("exec").get("/api/v1/map/succession").json()
        assert data["available"] is True and data["includes_dummy"] is True
        assert data["notice"] == "仮データを含むため、年数は出しません。"
        items = data["items"]
        assert items and all(i["years_to_extinction"] is None for i in items)
        assert all(i["years_note"] in ("", SOLO_NOTE) for i in items)
        assert data["labels"] == LABELS
        assert sum(data["summary"][k] for k in LABELS) == len(items)
        assert data["summary"]["within_5y"] == 0
        assert all(set(i) == ITEM_KEYS for i in items)
        # 区分の重い順 → 年数 → 分野・名前
        order = [(RISK_ORDER[i["risk"]], i["field_name"], i["name"]) for i in items]
        assert order == sorted(order)
        # 個人の名前・メールは出さない（人数だけ）
        text_ = json.dumps(data, ensure_ascii=False)
        for who in ("朝日 陽向", "潮見 匠", "磯部 航", "exec@mscb.example.invalid"):
            assert who not in text_
    finally:
        os.environ.pop("MSCB_MAP_MIN_PEOPLE", None)
        os.environ.pop("MSCB_MAP_DUMMY_ENABLED", None)
        config.get_settings.cache_clear()


def test_succession_years_from_declared_horizon(as_: Any, consented_all: None) -> None:
    """保有者・一人でできる人・教えられる人と、申告した年数から、途絶えるまでの年数を出す。"""
    os.environ["MSCB_MAP_MIN_PEOPLE"] = "1"
    os.environ["MSCB_MAP_DUMMY_ENABLED"] = "false"
    from mscb import config

    config.get_settings.cache_clear()
    try:
        publish_stage_pilot(as_)
        for who in (M2, M3, M4, M5, M6, M7):
            _grant_learner(as_, who)
            _consent(as_, who)
        # 灯は「はじめの登録」の仕組みで入れる（API では灯を確定しない）
        _seed_lights(M2, "kui-2", [1, 2])  # 一人でできる人（7年）
        _seed_lights(M3, "kui-2", [1, 2])  # 一人でできる人（3年）
        _seed_lights(M5, "kui-4", [1, 2, 3, 4])  # 教えられる人（19年）
        _seed_lights(M6, "kui-4", [1, 2])  # 一人でできる人（9年）
        _seed_lights(M7, "kui-3", [1, 2])  # 一人でできる人（あとで申告を消す）
        _seed_lights(M2, "katawaku-6", [1])  # katawaku-9 の前提を持つ人（後継）

        def items() -> dict[str, dict[str, Any]]:
            data = as_("exec").get("/api/v1/map/succession").json()
            assert data["available"] is True and data["includes_dummy"] is False and data["notice"] == ""
            assert all(set(i) == ITEM_KEYS for i in data["items"])
            return {i["crystal_id"]: i for i in data["items"]}

        # 教えられる人がいない: 年数は、一人でできる人の最小（全員が入力済みのときだけ）
        k2 = items()["kui-2"]
        assert (k2["holders"], k2["doers"], k2["teachers"], k2["with_horizon"]) == (3, 2, 0, 2)
        assert k2["years_to_extinction"] == 3 and k2["risk"] == "no_teacher" and k2["years_note"] == ""
        # 教えられる人がいれば、5 年以内かどうかで分ける（3 年 → 5年以内に途絶）
        _seed_lights(M4, "kui-2", [1, 2, 3, 4])  # 教えられる人（11年）
        k2 = items()["kui-2"]
        assert (k2["holders"], k2["doers"], k2["teachers"], k2["with_horizon"]) == (4, 3, 1, 3)
        assert k2["years_to_extinction"] == 3 and k2["risk"] == "soon"
        # 5 年より先なら「保有」
        k4 = items()["kui-4"]
        assert (k4["holders"], k4["doers"], k4["teachers"]) == (3, 2, 1)
        assert k4["years_to_extinction"] == 9 and k4["risk"] == "ok" and k4["years_note"] == ""
        # 申告が無い人が 1 人でもいれば、年数は出さずに「未入力です」
        assert as_(M7).put("/api/v1/me/profile", {"horizon_years": None}).status_code == 200
        k3 = items()["kui-3"]
        assert (k3["holders"], k3["doers"], k3["teachers"], k3["with_horizon"]) == (2, 1, 0, 0)
        assert k3["years_to_extinction"] is None and k3["risk"] == "no_teacher"
        assert k3["years_note"] == HORIZON_MISSING_NOTE
        # 保有者 1 名の技は、年数を出さない（個人が分かるため）
        solo = items()["kui-0"]
        assert solo["holders"] == 1 and solo["years_to_extinction"] is None and solo["years_note"] == SOLO_NOTE
        # 後継: 前提の灯があり、本人はその技の灯が 0 の人（重複なし）
        assert items()["katawaku-9"]["successors"] == 1
        assert items()["katawaku-9"]["holders"] == 1  # 学習者だけ
        # 本部は、分野の所属に追加の所属を足したもの（並びは section.sort）
        assert items()["kui-2"]["section_ids"] == ["gijutsu"]
        assert items()["kotei-1"]["section_ids"] == ["kanri", "seko"]
        # 個人の名前・メールは出さない（人数だけ）
        text_ = json.dumps(as_("exec").get("/api/v1/map/succession").json(), ensure_ascii=False)
        for who in ("磯部 航", "灘 浩一郎", "浜崎 澪", "堤 千尋", "岬 良太", "湊 あかり", "m2@mscb.example.invalid"):
            assert who not in text_
    finally:
        os.environ.pop("MSCB_MAP_MIN_PEOPLE", None)
        os.environ.pop("MSCB_MAP_DUMMY_ENABLED", None)
        config.get_settings.cache_clear()
