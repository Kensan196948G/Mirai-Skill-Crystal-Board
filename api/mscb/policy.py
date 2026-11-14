"""権限の表（詳細仕様書 13章）をそのまま持つ。表にない組み合わせは、すべて拒否する。

値: "all"＝○、"self"＝自、"assigned"＝担、"agg"＝集。「自」「担」の判定は、各処理でデータの持ち主・担当と比べる。
"""

from __future__ import annotations

from typing import Final

ROLES: Final = ("learner", "supervisor", "expert", "exec", "admin")
AGENT: Final = "agent"

TABLE: Final[dict[str, dict[str, str]]] = {
    "board.read": {r: "all" for r in (*ROLES, AGENT)},
    "lights.read": {"learner": "self", "supervisor": "assigned", "expert": "assigned", AGENT: "assigned"},
    "profile.read": {"learner": "self"},
    "profile.write": {"learner": "self"},
    "wish.use": {"learner": "self"},
    "battle.play": {"learner": "self"},
    "cert.request": {"learner": "self"},
    "cert.read": {"learner": "self", "supervisor": "assigned", "expert": "assigned", AGENT: "assigned"},
    "cert.sheet.write": {AGENT: "all"},
    "cert.decide": {"supervisor": "assigned", "expert": "assigned"},
    "seed.create": {AGENT: "all"},
    "seed.decide": {"expert": "self"},
    "map.read": {"exec": "agg", "admin": "agg", AGENT: "agg"},
    "priority.draft": {AGENT: "all"},
    "priority.approve": {"exec": "all"},
    "battle_def.draft": {"expert": "all", AGENT: "all"},
    "battle_def.confirm": {"expert": "assigned"},
    "board_change.draft": {"expert": "all", AGENT: "all"},
    "board_change.approve": {"exec": "all"},
    "board.publish": {"admin": "all"},
    # 過去の版と案の版を見る（詳細設計書 7.2 GET /board/versions）
    "board.versions.read": {"exec": "all", "admin": "all"},
    "mentor_profile.write": {r: "self" for r in ROLES},
    "mentor.search": {"learner": "all", "supervisor": "all", "expert": "all"},
    "admin.roles": {"admin": "all"},
    "consent.agree": {r: "self" for r in ROLES},
    "audit.read": {"admin": "all"},
    "ai.switch": {"admin": "all"},
    "import.approve": {"admin": "all"},
    "import.draft": {AGENT: "all"},
    "data.restore_delete": {"admin": "all"},
    "report.create": {r: "all" for r in ROLES},
    # 自分の設定（音、動き、集中の輪）。SP-AD-09。13章にない行のため、人の役割すべてに「自」で足した
    "settings.write": {r: "self" for r in ROLES},
}

# 人の文脈だけで受け付ける操作（SEC-07）。エージェントの列に○を足しても、ここで止める
HUMAN_ONLY: Final = frozenset(
    {
        "cert.decide",
        "board_change.approve",
        "priority.approve",
        "board.publish",
        "admin.roles",
        "consent.agree",
        "mentor_profile.write",
        "ai.switch",
        "import.approve",
        "data.restore_delete",
        "battle_def.confirm",
        "seed.decide",
    }
)


def scopes_for(operation: str, roles: frozenset[str] | set[str]) -> set[str]:
    """その操作で、持っている役割が与える範囲の集合。空なら拒否。"""
    row = TABLE.get(operation)
    if row is None:
        return set()
    return {row[r] for r in roles if r in row}


def agent_allowed(operation: str) -> bool:
    return operation not in HUMAN_ONLY and AGENT in TABLE.get(operation, {})
