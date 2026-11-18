"""スフィアシート（自分の技の台帳）と、技を共有する本部（決定 2026-11-18）。

「本人だけが見る」「灯の履歴は新しい順」「前提が足りない技は locked」「あと何年この仕事を続けるか」を確かめる。
段階と前提の辺は、試験用 DB の中だけで公開する（人の承認・公開の代わりではない）。
"""

from __future__ import annotations

import json
from typing import Any

from .conftest import publish_stage_pilot

SOLO_NOTE = "1名だけが持っています。年数は出しません。"
SPHERE_KEYS = {"person", "summary", "sections", "next_steps", "notice"}
CRYSTAL_KEYS = {
    "id",
    "name",
    "field_id",
    "field_name",
    "stage",
    "light",
    "locked",
    "requires",
    "pending",
    "next",
    "history",
    "only_me",
    "years_to_extinction",
    "inherit_note",
}


def _section_crystals(sheet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for s in sheet["sections"] for c in s["crystals"]}


def test_cert_without_stages_passes(as_: Any, consented_all: None) -> None:
    """公開版に段階・前提が無いあいだは、これまでどおり申請できる（後方互換）。

    段階を持つ版を公開すると、同じ申請が前提の灯で止まる（test_battle_prereq.py）。
    """
    body = {
        "crystal_id": "katawaku-9",
        "light": 2,
        "period": "2026-04〜2026-09",
        "site": "試験現場",
        "did": "特殊支保工の検討",
        "verifier": "上司",
    }
    r = as_("learner").post("/api/v1/cert-requests", body)
    assert r.status_code == 200, r.text
    assert as_("learner").post(f"/api/v1/cert-requests/{r.json()['id']}/withdraw").status_code == 200


def test_board_crystal_sections(as_: Any, consented_all: None) -> None:
    board = as_("learner").get("/api/v1/board").json()
    crystals = {c["id"]: c for f in board["fields"] for c in f["crystals"]}
    # 技そのものの所属は、分野の所属に「足す」だけ（置き換えない）
    assert crystals["kotei-1"]["section_ids"] == ["kanri"]
    assert crystals["keikaku-2"]["section_ids"] == ["gijutsu"]
    assert crystals["concrete-0"]["section_ids"] == []
    fields = {f["id"]: f for f in board["fields"]}
    assert fields["kotei"]["section_ids"] == ["seko"] and fields["kotei"]["primary_section_id"] == "seko"
    assert fields["keikaku"]["section_ids"] == ["seko"]


def test_sphere_sheet(as_: Any, consented_all: None) -> None:
    sheet = as_("learner").get("/api/v1/me/sphere").json()
    assert set(sheet) == SPHERE_KEYS
    assert set(sheet["person"]) == {"display_name", "section_id", "horizon_years"}
    assert sheet["person"] == {"display_name": "朝日 陽向", "section_id": "seko", "horizon_years": 35}
    assert set(sheet["summary"]) == {"crystals", "lights", "solo", "sections"}
    # 段階が未公開のあいだは、その案内を出す（前提が無いので locked は立たない）
    assert "段階" in sheet["notice"]
    assert [s["id"] for s in sheet["sections"]] == ["kanri", "seko", "gijutsu"]
    crystals = _section_crystals(sheet)
    assert crystals["katawaku-9"]["requires"] == [] and crystals["katawaku-9"]["locked"] is False
    # 同じ技が、分野の所属（施工本部）と追加の所属（管理本部）の両方に出る
    kanri = next(s for s in sheet["sections"] if s["id"] == "kanri")
    assert {c["id"] for c in kanri["crystals"]} == {"kotei-1", "kotei-2", "kotei-3", "kotei-4"}
    seko = next(s for s in sheet["sections"] if s["id"] == "seko")
    assert "kotei-1" in {c["id"] for c in seko["crystals"]}

    # 段階と前提の辺を公開すると、前提の充足と locked が出る
    publish_stage_pilot(as_)
    sheet = as_("learner").get("/api/v1/me/sphere").json()
    assert sheet["notice"] == ""
    crystals = _section_crystals(sheet)
    assert all(set(c) == CRYSTAL_KEYS for c in crystals.values())
    k9 = crystals["katawaku-9"]
    assert k9["stage"] == 3 and k9["light"] == 1 and k9["locked"] is True
    assert k9["requires"] == [
        {"id": "katawaku-6", "name": "主桁・大引の照査", "stage": 3, "need": 3, "have": 2, "met": False},
        {"id": "katawaku-7", "name": "支柱の座屈と水平つなぎ", "stage": 3, "need": 3, "have": 2, "met": False},
    ]
    k8 = crystals["katawaku-8"]
    assert k8["locked"] is False
    assert k8["requires"] == [{"id": "katawaku-2", "name": "型枠の組立と精度管理", "stage": 2, "need": 2, "have": 3, "met": True}]
    # 前提を持たない技は、段階だけを持つ
    assert crystals["concrete-0"]["stage"] == 1 and crystals["concrete-0"]["requires"] == []
    assert crystals["concrete-0"]["locked"] is False

    # 灯・次に取る灯・灯の履歴（新しい順）
    c0 = crystals["concrete-0"]
    assert c0["light"] == 4 and c0["next"] is None
    assert [h["light"] for h in c0["history"]] == [4, 3, 2, 1]
    assert all(h["kind"] == "initial" and h["certified_by"] == "潮見 匠" for h in c0["history"])
    assert all(len(h["certified_at"]) >= 19 for h in c0["history"])
    c9 = crystals["concrete-9"]
    assert c9["light"] == 2 and c9["next"] == {"light": 3, "kind": "battle", "light_name": "技能"}
    # 灯がまだ無い技には、1つめの灯が次の候補として出る
    k1 = crystals["kotei-1"]
    assert k1["light"] == 0 and k1["next"] == {"light": 1, "kind": "battle", "light_name": "知識"}

    # ひとりだけの技は、年数を出さずに理由を添える（個人が分かる形で数を出さない）
    assert c0["only_me"] is True
    assert c0["years_to_extinction"] is None and c0["inherit_note"] == SOLO_NOTE
    assert k1["only_me"] is False and k1["years_to_extinction"] is None and k1["inherit_note"] == ""

    # まとめは、本部をまたいでも技を二重に数えない
    assert sheet["summary"] == {
        "crystals": sum(1 for c in crystals.values() if c["light"] >= 1),
        "lights": sum(c["light"] for c in crystals.values()),
        "solo": sum(1 for c in crystals.values() if c["only_me"]),
        "sections": len(sheet["sections"]),
    }

    # 次に取る候補は 6 件まで。前提がそろっていて、まだ灯が残っている技だけ
    steps = sheet["next_steps"]
    assert 0 < len(steps) <= 6
    assert all(set(st) == {"crystal_id", "name", "light", "kind", "light_name", "field_name", "section_id"} for st in steps)
    for st in steps:
        c = crystals[st["crystal_id"]]
        assert c["locked"] is False and c["next"] is not None and c["next"]["light"] == st["light"]
        assert st["light_name"] == c["next"]["light_name"] and st["field_name"] == c["field_name"]
        assert st["section_id"] in {"kanri", "eigyo", "seko", "gijutsu"}
    order = [(crystals[st["crystal_id"]]["stage"] or 0, st["field_name"], st["name"]) for st in steps]
    assert order == sorted(order)


def test_sphere_pending_request(as_: Any, consented_all: None) -> None:
    body = {
        "crystal_id": "kozo-2",
        "light": 2,
        "period": "2026-04〜2026-09",
        "site": "試験現場",
        "did": "断面性能の検討",
        "verifier": "上司",
    }
    r = as_("learner").post("/api/v1/cert-requests", body)
    assert r.status_code == 200, r.text
    crystals = _section_crystals(as_("learner").get("/api/v1/me/sphere").json())
    assert crystals["kozo-2"]["pending"] is True and crystals["kozo-1"]["pending"] is False
    assert as_("learner").post(f"/api/v1/cert-requests/{r.json()['id']}/withdraw").status_code == 200
    crystals = _section_crystals(as_("learner").get("/api/v1/me/sphere").json())
    assert crystals["kozo-2"]["pending"] is False


def test_horizon_declaration(as_: Any, consented_all: None) -> None:
    """あと何年この仕事を続けるかは、本人が 0〜60 の整数（か null）で申告する。"""
    assert as_("learner").get("/api/v1/me").json()["profile"]["horizon_years"] == 35
    for bad in (61, -1, 1.5, True, "x", [1]):
        assert as_("learner").put("/api/v1/me/profile", {"horizon_years": bad}).status_code == 422, bad
    r = as_("learner").put("/api/v1/me/profile", {"major": "土木", "sites": 3, "years": 8, "horizon_years": 12})
    assert r.status_code == 200, r.text
    assert as_("learner").get("/api/v1/me").json()["profile"] == {
        "major": "土木",
        "sites": 3,
        "years": 8,
        "horizon_years": 12,
    }
    assert as_("learner").get("/api/v1/me/sphere").json()["person"]["horizon_years"] == 12
    # 申告を送らなかったときは、いまの申告を消さない（古い画面からの保存で消えない）
    assert as_("learner").put("/api/v1/me/profile", {"major": "土木", "sites": 3, "years": 8}).status_code == 200
    assert as_("learner").get("/api/v1/me").json()["profile"]["horizon_years"] == 12
    # 空（null）で「まだ決めていない」に戻せる
    assert as_("learner").put("/api/v1/me/profile", {"horizon_years": None}).status_code == 200
    assert as_("learner").get("/api/v1/me").json()["profile"]["horizon_years"] is None


def test_other_roles_read_only_their_own_sheet(as_: Any, consented_all: None) -> None:
    sheet = as_("exec").get("/api/v1/me/sphere").json()
    assert sheet["person"] == {"display_name": "高瀬 遥", "section_id": "kanri", "horizon_years": 6}
    assert sheet["summary"]["crystals"] == 0 and sheet["summary"]["lights"] == 0
    assert all(c["light"] == 0 and c["history"] == [] for s in sheet["sections"] for c in s["crystals"])
    # 他の人の灯・名前は出さない（認めた人の名前は、自分の履歴にだけ出る）
    text = json.dumps(sheet, ensure_ascii=False)
    assert "朝日 陽向" not in text and "learner@mscb.example.invalid" not in text
