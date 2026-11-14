"""種データ（data/）のデータ品質の検査。DB を使わない。

盤・戦い・規則・試験用の人物が、互いの番号で正しくつながり、値が決まりの範囲にあることを確かめる。
根拠: 詳細仕様書（盤・戦い・導きの線）、詳細設計書 7.3（戦いの式）、api/mscb/loader.py の取り込みの決まり、
demo.json の注記（人物とメールアドレスはすべて架空）。
"""

from __future__ import annotations

import json
import re
import warnings
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

DATA = Path(__file__).resolve().parents[2] / "data"


def load(rel: str) -> Any:
    return json.loads((DATA / rel).read_text(encoding="utf-8"))


BOARD = load("board/board.json")
BATTLES = load("battles/battles.json")
RULES = load("rules/rule_set.json")
WISH = load("rules/wish_rules.json")
DEMO = load("demo/demo.json")
AREAS = {a["id"]: a for a in BOARD["areas"]}
FIELDS = {f["id"]: f for f in BOARD["fields"]}
CRYSTALS = {c["id"]: c for c in BOARD["crystals"]}


def dupes(xs: list[str]) -> list[str]:
    return [k for k, n in Counter(xs).items() if n > 1]


def test_ids_are_unique() -> None:
    for name, items in (("areas", BOARD["areas"]), ("fields", BOARD["fields"]), ("crystals", BOARD["crystals"])):
        assert dupes([x["id"] for x in items]) == [], name
    assert dupes([b["id"] for b in BATTLES]) == []
    assert dupes([g["id"] for g in WISH]) == []
    assert dupes([p["key"] for p in DEMO["people"]]) == []


def test_board_references_and_values() -> None:
    for f in BOARD["fields"]:
        assert f["area_id"] in AREAS, f["id"]
    for c in BOARD["crystals"]:
        assert c["field_id"] in FIELDS, c["id"]
        assert c["name"].strip() and isinstance(c["learn"], str), c["id"]
        assert isinstance(c["deep"], bool), c["id"]
    for a in BOARD["areas"]:
        assert re.fullmatch(r"#[0-9a-f]{6}", a["color"]), a["id"]
        assert -180 <= a["center_deg"] <= 180, a["id"]
    # 分野の中の並び順は重ならない（盤の配置と導きの線の順番が決まる）
    for fid in FIELDS:
        sorts = [c["sort"] for c in BOARD["crystals"] if c["field_id"] == fid]
        assert dupes(sorts) == [], fid


# 「学ぶこと」が空の結晶（深層を除く）。元のサンプル（sample_v2.json）に文がないもの。
# 判定基準の下書き（AI-08）を専門者が承認して埋める予定。Warning として数を記録し、増やさない（2026-11-15 時点 33件）
EMPTY_LEARN_LIMIT = 33


def test_empty_learn_does_not_grow() -> None:
    empty = [c["id"] for c in BOARD["crystals"] if not c["deep"] and not c["learn"].strip()]
    if empty:
        # Warning として結果に出す（pytest の warnings summary に件数が出る）。埋めたら EMPTY_LEARN_LIMIT を下げる
        warnings.warn(f"「学ぶこと」が空の結晶（深層を除く）: {len(empty)}件", stacklevel=1)
    assert len(empty) <= EMPTY_LEARN_LIMIT, f"「学ぶこと」が空の結晶が増えた: {len(empty)}件"


def test_board_proposal_targets_exist() -> None:
    for it in BOARD["proposal"]["items"]:
        assert it["reason"].strip()
        if it["kind"] == "area":
            assert it["target"] in AREAS, it
        elif it["kind"] in ("fade", "restore"):
            assert it["target"] in CRYSTALS, it


@pytest.mark.parametrize("b", BATTLES, ids=[b["id"] for b in BATTLES])
def test_battle_definitions(b: dict[str, Any]) -> None:
    # 取り込みの決まり（loader.insert_battle_def）と同じ条件を、種データの段階で確かめる
    assert b["crystal_id"] in CRYSTALS
    assert b["light"] in (1, 3) and isinstance(b["hp"], int) and b["hp"] > 0
    assert len(b["tech_ids"]) == 6 and len(set(b["tech_ids"])) == 6
    assert set(b["tech_ids"]) <= set(CRYSTALS), set(b["tech_ids"]) - set(CRYSTALS)
    assert not any(CRYSTALS[t]["deep"] for t in b["tech_ids"]), "深層の結晶は技に使えない"
    assert len(b["stances"]) == 3 and [s["no"] for s in b["stances"]] == [0, 1, 2]
    for s in b["stances"]:
        assert 1 <= len(s["weak_ids"]) <= 3 and set(s["weak_ids"]) <= set(b["tech_ids"]), s["no"]
        assert isinstance(s["damage"], int) and s["damage"] > 0 and s["why"].strip()


def test_rule_set_ranges() -> None:
    bt = RULES["battle"]
    bands = [x["within"] for x in bt["focus"]]
    assert bands == sorted(bands) and all(0 < w < 0.5 for w in bands), "集中の帯は内側から順に、0〜0.5"
    mults = [x["mult"] for x in bt["focus"]]
    assert mults == sorted(mults, reverse=True) and min(mults) > bt["focus_else"] > 0
    assert bt["base"] > 0 and bt["per_light"] > 0 and bt["match_mult"] >= 1
    th = [t[0] for t in RULES["titles"]]
    assert th == sorted(th, reverse=True) and th[-1] == 0, "称号は高い順、最後は 0 から"
    w = RULES["wish"]
    assert 0 < w["per_field"] <= w["max_steps"]


def test_wish_rules_reference_board() -> None:
    for g in WISH:
        assert g["keywords"] and all(k.strip() for k in g["keywords"]), g["id"]
        for st in g["steps"]:
            assert st[0] in FIELDS and st[1] in (1, 2, 3, 4), (g["id"], st)


def test_demo_people_are_fictional() -> None:
    # 試験用の人物は架空であること。実在のメールアドレスを種データに入れない（SEC-09・個人情報）
    for p in DEMO["people"]:
        assert p["email"].endswith(".example.invalid"), p["key"]
    keys = {p["key"] for p in DEMO["people"]}
    for c in DEMO["certifiers"]:
        assert c["field_id"] in FIELDS and c["person"] in keys, c
    for s in DEMO["supervisors"]:
        assert s["learner"] in keys and s["supervisor"] in keys and s["learner"] != s["supervisor"], s


def test_demo_lights_and_map_reference_board() -> None:
    for who, lights in DEMO["initial_lights"].items():
        bad = {k: v for k, v in lights.items() if k not in CRYSTALS or v not in (0, 1, 2, 3, 4)}
        assert bad == {}, who
    # 仮データはサンプルの全結晶から作る。盤にない結晶（版2の案で足すもの、筋書きのない10年後の結晶）は、
    # 取り込み（scripts/mscb_ops.py）で読み飛ばす。サンプルにない番号は入っていないこと
    sample = {c["id"] for f in load("sample_v2.json")["fields"] for c in f["crystals"]}
    unknown = set(DEMO["map_dummy"]) - set(CRYSTALS)
    assert unknown <= sample, sorted(unknown - sample)
    added = {it["target"] for it in BOARD["proposal"]["items"] if it["kind"] == "add"}
    assert added <= set(DEMO["map_dummy"]), "版2の案で足す結晶にも、仮データがあること"
    for v in DEMO["map_dummy"].values():
        assert isinstance(v["ex"], int) and isinstance(v["lr"], int) and v["ex"] >= 0 and v["lr"] >= 0
