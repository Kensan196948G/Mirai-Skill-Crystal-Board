"""管理・営業の戦いと認定者・上司（提案）のデータ品質。DB を使わない。

提案はまだ盤・DB に入れない。入れる前に、技の参照・6つの技・構え・文言・
認定者の役割が壊れていないことだけを確かめる。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECTIONS = json.loads((ROOT / "data" / "board" / "sections.json").read_text(encoding="utf-8"))
EXISTING_BATTLES = json.loads((ROOT / "data" / "battles" / "battles.json").read_text(encoding="utf-8"))
CONTENT = json.loads((ROOT / "docs" / "proposals" / "2026-11-17-kanri-eigyo-content.json").read_text(encoding="utf-8"))
PROPOSAL = json.loads((ROOT / "docs" / "proposals" / "2026-11-17-kanri-eigyo-battles.json").read_text(encoding="utf-8"))
CRYSTALS = {c["id"]: c for c in CONTENT["crystals"]}
FIELDS = {f["id"]: f for f in CONTENT["fields"]}
SECTION_IDS = {s["id"] for s in SECTIONS["sections"]}
PROFILE_IDS = {s["battle_profile"] for s in SECTIONS["sections"]}


def test_is_marked_as_a_proposal() -> None:
    assert PROPOSAL["status"] == "proposal-expert-review"
    assert len(PROPOSAL["battles"]) == 2


def test_battle_ids_are_unique_and_do_not_collide() -> None:
    ids = [b["id"] for b in PROPOSAL["battles"]]
    assert len(ids) == len(set(ids))
    assert not set(ids) & {b["id"] for b in EXISTING_BATTLES}


def test_battles_reference_the_proposed_crystals() -> None:
    for b in PROPOSAL["battles"]:
        assert b["crystal_id"] in CRYSTALS, b["id"]
        assert b["light"] in (1, 3), b["id"]
        assert b["hp"] > 0, b["id"]
        assert len(b["tech_ids"]) == 6, b["id"]
        assert len(set(b["tech_ids"])) == 6, b["id"]
        assert set(b["tech_ids"]) <= set(CRYSTALS), b["id"]
        assert b["crystal_id"] in b["tech_ids"], b["id"]
        assert len(b["stances"]) == 3, b["id"]
        assert {s["no"] for s in b["stances"]} == {0, 1, 2}, b["id"]
        for s in b["stances"]:
            assert 1 <= len(s["weak_ids"]) <= 3, (b["id"], s["no"])
            assert set(s["weak_ids"]) <= set(b["tech_ids"]), (b["id"], s["no"])
            assert s["damage"] > 0, (b["id"], s["no"])
            for key in ("name", "omen", "why"):
                assert isinstance(s[key], str) and s[key].strip(), (b["id"], s["no"], key)


def test_texts_have_no_personal_contact() -> None:
    def walk(x: object) -> None:
        if isinstance(x, str):
            assert "@" not in x
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(PROPOSAL["battles"])


def test_profiles_follow_the_sections() -> None:
    assert set(PROPOSAL["profiles"]) <= PROFILE_IDS
    for key, p in PROPOSAL["profiles"].items():
        assert p["same_as"] == "battle", key
        for word in ("book_label", "book_action", "ally_label", "quality_label", "foe_label"):
            assert p["words"][word].strip(), (key, word)


def test_certifiers_cover_the_four_fields() -> None:
    rows = {c["field_id"]: c for c in PROPOSAL["certifiers"]}
    assert set(rows) == set(FIELDS)
    assert len(rows) == len(PROPOSAL["certifiers"]) == 4
    for fid, c in rows.items():
        assert c["section_id"] == FIELDS[fid]["section_id"], fid
        assert c["section_id"] in SECTION_IDS, fid
        assert c["lights"]["expert"] == [1, 3, 4], fid
        assert c["lights"]["supervisor"] == [2], fid
        for key in ("expert_role", "supervisor_role", "deputy_role", "current", "next"):
            assert isinstance(c[key], str) and c[key].strip(), (fid, key)
        assert "@" not in c["next"], fid


def test_techs_note_records_the_six_tech_constraint() -> None:
    assert "6" in PROPOSAL["techs_note"]
