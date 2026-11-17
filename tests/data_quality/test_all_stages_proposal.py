"""全69件の段階と前提（提案）のデータ品質。DB を使わない。

提案はまだ盤・DB に入れない。入れる前に、パイロットの21件と合わせて69件になり、
段階・前提のつながりが壊れていないことだけを確かめる。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOARD = json.loads((ROOT / "data" / "board" / "board.json").read_text(encoding="utf-8"))
PROPOSAL = json.loads((ROOT / "docs" / "proposals" / "2026-11-17-all-stages-proposal.json").read_text(encoding="utf-8"))
PILOT = json.loads((ROOT / "docs" / "proposals" / "2026-11-17-pilot-stages.json").read_text(encoding="utf-8"))
CRYSTALS = {c["id"]: c for c in BOARD["crystals"]}
FIELDS = {f["id"]: f for f in BOARD["fields"]}
STAGED = {c["id"]: c for c in PROPOSAL["crystals"]}
PILOT_IDS = {c["id"] for c in PILOT["crystals"]}


def test_is_marked_as_a_proposal() -> None:
    assert PROPOSAL["status"] == "proposal-expert-review"
    assert len(STAGED) == len(PROPOSAL["crystals"]) == 48


def test_covers_the_remaining_crystals_without_overlap() -> None:
    assert not set(STAGED) & PILOT_IDS
    assert set(STAGED) | PILOT_IDS == set(CRYSTALS)
    for cid, c in STAGED.items():
        assert cid in CRYSTALS, cid
        assert c["field_id"] == CRYSTALS[cid]["field_id"], cid


def test_stages_and_prerequisites() -> None:
    for cid, c in STAGED.items():
        assert 1 <= c["stage"] <= 4, cid
        if CRYSTALS[cid]["deep"]:
            assert c["stage"] == 4, cid  # 深層の結晶は段階4
        assert len(c["requires"]) <= 3, cid
        for r in c["requires"]:
            assert r in STAGED, (cid, r)
            assert STAGED[r]["field_id"] == c["field_id"], (cid, r)
            assert STAGED[r]["stage"] <= c["stage"], (cid, r)


def test_prerequisites_have_no_cycles() -> None:
    graph = {cid: list(c["requires"]) for cid, c in STAGED.items()}
    color = {cid: 0 for cid in graph}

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


def test_every_field_has_an_entry() -> None:
    for fid in FIELDS:
        staged = [c for c in STAGED.values() if c["field_id"] == fid]
        if not staged:
            continue  # パイロット側の分野
        roots = [c for c in staged if c["stage"] == 1 and not c["requires"]]
        assert roots, f"{fid} に入口（段階1・前提なし）がない"
        assert any(CRYSTALS[c["id"]]["sort"] == 0 for c in staged), fid


def test_deep_crystals_are_limited() -> None:
    deep = [c for c in STAGED.values() if CRYSTALS[c["id"]]["deep"]]
    assert {c["id"] for c in deep} == {"kozo-d0", "kui-d0", "kowan-d0"}
