"""本部ごとの戦いの規則（battle_profile）。分野の主たる本部で rule_set の battle.<profile> を選ぶ。"""

from __future__ import annotations

import json
from typing import Any

from .conftest import q


def _remap(field_id: str, section_id: str) -> None:
    q("ops", "UPDATE field_section SET is_primary = false WHERE field_id = :f", f=field_id)
    q(
        "ops",
        "INSERT INTO field_section (field_id, section_id, is_primary) VALUES (:f, :s, true) "
        "ON CONFLICT (field_id, section_id) DO UPDATE SET is_primary = true",
        f=field_id,
        s=section_id,
    )


def test_battle_rule_follows_primary_section(as_: Any, consented_all: None) -> None:
    base = q("ops", "SELECT value FROM rule_set WHERE key = 'battle'")[0]["value"]
    custom = dict(base)
    custom["base"] = 1000  # 既定（12）と見分けがつく値
    q(
        "ops",
        "INSERT INTO rule_set (key, value) VALUES ('battle.eigyo', CAST(:v AS jsonb)) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
        v=json.dumps(custom, ensure_ascii=False),
    )
    _remap("concrete", "eigyo")

    start = as_("learner").post("/api/v1/battles/b1/runs")
    assert start.status_code == 200
    body = start.json()
    assert body["profile"] == "eigyo"
    out = (
        as_("learner")
        .post(
            f"/api/v1/battle-runs/{body['run_id']}/actions",
            {"action": "tech", "tech_id": "concrete-4", "stop_pos": 0.5},
        )
        .json()
    )
    assert out["dealt"] >= 1000  # 顧客（eigyo）の規則が使われた


def test_battle_rule_falls_back_to_default(as_: Any, consented_all: None) -> None:
    # 管理（kanri）の専用規則は置かない → 現場（battle）に戻る
    _remap("concrete", "kanri")
    start = as_("learner").post("/api/v1/battles/b1/runs").json()
    assert start["profile"] == "kanri"
    out = (
        as_("learner")
        .post(
            f"/api/v1/battle-runs/{start['run_id']}/actions",
            {"action": "tech", "tech_id": "concrete-4", "stop_pos": 0.5},
        )
        .json()
    )
    assert 0 < out["dealt"] < 500  # 既定（現場）の規則
