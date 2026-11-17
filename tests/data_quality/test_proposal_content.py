"""管理・営業の技の内容（提案）のデータ品質。DB を使わない。

提案はまだ盤・DB に入れない。入れる前に、番号・段階・前提のつながりが壊れていないことだけを確かめる。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOARD = json.loads((ROOT / "data" / "board" / "board.json").read_text(encoding="utf-8"))
FIELDS = {f["id"] for f in BOARD["fields"]}
CRYSTALS = {c["id"] for c in BOARD["crystals"]}
PROPOSAL = json.loads((ROOT / "docs" / "proposals" / "2026-11-17-kanri-eigyo-content.json").read_text(encoding="utf-8"))
SECTIONS = {s["id"] for s in json.loads((ROOT / "data" / "board" / "sections.json").read_text(encoding="utf-8"))["sections"]}
FIELDS_IN_PROPOSAL = {f["id"]: f for f in PROPOSAL["fields"]}
CRYSTALS_IN_PROPOSAL = {c["id"]: c for c in PROPOSAL["crystals"]}


def test_is_marked_as_a_proposal() -> None:
    assert PROPOSAL["status"] == "proposal-expert-review"
    assert set(PROPOSAL["sections"]) == {"kanri", "eigyo"}
    assert set(PROPOSAL["sections"]) <= SECTIONS


def test_ids_do_not_collide_with_the_board() -> None:
    assert not set(FIELDS_IN_PROPOSAL) & FIELDS
    assert not set(CRYSTALS_IN_PROPOSAL) & CRYSTALS


def test_fields_and_crystals_are_consistent() -> None:
    assert len(FIELDS_IN_PROPOSAL) == len(PROPOSAL["fields"])
    assert len(CRYSTALS_IN_PROPOSAL) == len(PROPOSAL["crystals"])
    for field in PROPOSAL["fields"]:
        assert field["section_id"] in PROPOSAL["sections"], field["id"]
    for c in PROPOSAL["crystals"]:
        assert c["field_id"] in FIELDS_IN_PROPOSAL, c["id"]
        assert 1 <= c["stage"] <= 4, c["id"]
        for r in c["requires"]:
            assert r in CRYSTALS_IN_PROPOSAL, (c["id"], r)
            assert CRYSTALS_IN_PROPOSAL[r]["field_id"] == c["field_id"], (c["id"], r)
            assert CRYSTALS_IN_PROPOSAL[r]["stage"] <= c["stage"], (c["id"], r)
        assert len(c["requires"]) <= 3, c["id"]


def test_prerequisites_have_no_cycles() -> None:
    graph: dict[str, list[str]] = {cid: list(c["requires"]) for cid, c in CRYSTALS_IN_PROPOSAL.items()}
    color: dict[str, int] = {cid: 0 for cid in graph}

    def visit(node: str, path: list[str]) -> None:
        color[node] = 1
        for nxt in graph.get(node, []):
            assert color.get(nxt) != 1, f"cycle: {' -> '.join([*path, nxt])}"
            if color.get(nxt) == 0:
                visit(nxt, [*path, nxt])
        color[node] = 2

    for cid in graph:
        if color[cid] == 0:
            visit(cid, [cid])


def test_shape_of_content() -> None:
    assert len(PROPOSAL["fields"]) == 4
    assert len(PROPOSAL["crystals"]) == 18
    assert {f["section_id"] for f in PROPOSAL["fields"]} == {"kanri", "eigyo"}
    for c in PROPOSAL["crystals"]:
        assert isinstance(c.get("learn"), str) and c["learn"].strip(), c["id"]
