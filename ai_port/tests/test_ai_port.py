"""ai-port の規則の検査と切り替え（AI機能詳細設計書 4章・12章）。DB を使わない部分だけを試す。"""

from __future__ import annotations

from typing import Any

import pytest

import ai_port
from ai_port.checks import find_pii, mask


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("連絡は taro@example.com へ", ["email"]),
        ("電話 03-1234-5678", ["phone"]),
        ("社員番号: A123456 の件", ["employee_no"]),
        ("潮見さんに聞きたい", ["honorific_name"]),
        ("港湾構造物の施工を任されたい", []),
        ("ｔａｒｏ＠ｅｘａｍｐｌｅ．ｃｏｍ", ["email"]),  # 全角も正規化して見つける
    ],
)
def test_find_pii(text: str, found: list[str]) -> None:
    assert find_pii(text) == found


def test_mask_removes_values() -> None:
    m = mask("taro@example.com と 090-1111-2222")
    assert "taro@" not in m and "090" not in m and "［email］" in m


def test_none_provider_is_unavailable() -> None:
    with pytest.raises(ai_port.Unavailable):
        ai_port.NoneProvider().complete("wish", "", {}, 10)


def test_unapproved_provider_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSCB_AI_PROVIDER", "some-llm")
    with pytest.raises(RuntimeError):
        ai_port.provider()


class FakeConn:
    def __init__(self, switches: dict[str, bool]) -> None:
        self.switches, self.logged = switches, []

    def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> Any:
        sql = str(stmt)
        if sql.startswith("SELECT feature"):
            rows = [(k, v) for k, v in self.switches.items()]
            return type("R", (), {"all": lambda self_: rows})()
        self.logged.append(params)
        return None


def _run(conn: FakeConn, ai_enabled: bool = True) -> ai_port.Result:
    return ai_port.run(
        conn,
        feature="wish",
        requester=("person", "p"),
        user_text="所長になりたい",
        payload={},
        prompt="",
        validate=lambda o: True,
        fallback=lambda: {"title": "規則", "steps": []},
        ai_enabled=ai_enabled,
        timeout_s=10,
    )


def test_switch_off_uses_rule_and_logs() -> None:
    c = FakeConn({"all": True, "wish": False})
    r = _run(c)
    assert r.method == "rule" and r.notice == ai_port.NOTICE_STOPPED and c.logged[0]["res"] == "fallback"


def test_global_switch_off() -> None:
    assert _run(FakeConn({"all": False}), ai_enabled=True).reason == "switch_off"
    assert _run(FakeConn({}), ai_enabled=False).reason == "switch_off"


def test_unavailable_provider_falls_back() -> None:
    c = FakeConn({})
    r = _run(c)
    assert r.method == "rule" and r.notice == ai_port.NOTICE_RULE and r.reason == "unavailable"
    assert "所長" not in c.logged[0]["s"]  # 記録には入力の文そのものを残さない
