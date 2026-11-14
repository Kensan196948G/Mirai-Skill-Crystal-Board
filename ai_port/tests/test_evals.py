"""版を固定した評価セット（ai_port/evals）を流す。期待値は設計書の決まりから決めたもの（AI機能詳細設計書 4章・6.1・11章）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ai_port.checks import find_pii, mask
from mscb.wish import valid_output

EVALS = Path(__file__).resolve().parents[1] / "evals"
FIELDS = {"concrete", "katawaku", "kotei", "keikaku", "kozo", "jiban", "kui", "fem", "kowan", "ict", "rnd", "yojo"}


def load(name: str) -> list[dict[str, Any]]:
    cases = [json.loads(line) for line in (EVALS / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), f"{name}: id が重複しています"
    return cases


INPUT = load("input_check_v1.jsonl")
OUTPUT = load("wish_output_check_v1.jsonl")


@pytest.mark.parametrize("case", INPUT, ids=[c["id"] for c in INPUT])
def test_input_check_eval(case: dict[str, Any]) -> None:
    assert find_pii(case["input"]) == sorted(case["expected"]), case["basis"]
    if case["expected"]:
        # 検出したら、マスクのあとに同じ種類が残らない
        assert find_pii(mask(case["input"])) == []


@pytest.mark.parametrize("case", OUTPUT, ids=[c["id"] for c in OUTPUT])
def test_wish_output_check_eval(case: dict[str, Any]) -> None:
    assert valid_output(case["output"], FIELDS, case["user_text"]) is case["expected"], case["basis"]


def test_fields_match_board_seed() -> None:
    # 評価セットの分野の番号は、種データの盤と一致していること（盤が変わったら評価セットの版を上げる）
    board = json.loads((Path(__file__).resolve().parents[2] / "data" / "board" / "board.json").read_text(encoding="utf-8"))
    assert {f["id"] for f in board["fields"]} == FIELDS
