"""Access で許可するメールの一覧（deploy/cloudflare/access_emails.py）の決まりごと。通信はしない。

足すときは置き換えない（あとから許可した人を締め出さない）。外すときは、残りが0件になるなら止める
（ポリシー0件の Access アプリは全員拒否になる）。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

PATH = Path(__file__).resolve().parents[1] / "deploy" / "cloudflare" / "access_emails.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mscb_access_emails", PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ae = load()


def test_normalize_lowercases_and_dedupes_in_order() -> None:
    assert ae.normalize([" B@example.com ", "a@example.com", "b@example.com", "", "  "]) == [
        "b@example.com",
        "a@example.com",
    ]


def test_merge_adds_without_dropping_existing() -> None:
    current = ["owner@example.com"]
    assert ae.merge(current, ["New@Example.com"]) == ["owner@example.com", "new@example.com"]
    # すでに居る人は増やさない（何度実行しても同じ）
    assert ae.merge(current, ["OWNER@example.com"]) == current


def test_remove_keeps_the_rest_and_refuses_to_empty_the_list() -> None:
    current = ["owner@example.com", "a@example.com", "b@example.com"]
    assert ae.remove(current, ["A@example.com"]) == ["owner@example.com", "b@example.com"]
    assert ae.remove(current, ["nobody@example.com"]) == current
    with pytest.raises(ValueError):
        ae.remove(current, current)


def test_include_round_trip() -> None:
    emails = ["owner@example.com", "new@example.com"]
    policy = {"include": ae.build_include(emails)}
    assert ae.include_emails(policy) == emails
    assert policy["include"][0] == {"email": {"email": "owner@example.com"}}


def test_include_emails_ignores_other_conditions() -> None:
    policy = {"include": [{"email": {"email": "a@example.com"}}, {"everyone": {}}, {"group": {"id": "x"}}]}
    assert ae.include_emails(policy) == ["a@example.com"]


def test_find_policy_requires_exactly_one_allow_policy_with_emails() -> None:
    one = {
        "policies": [
            {"id": "p1", "decision": "allow", "include": ae.build_include(["a@example.com"])},
            {"id": "p2", "decision": "bypass", "include": []},
        ]
    }
    assert ae.find_policy(one)["id"] == "p1"
    # メールで許可する Allow が2つあると、どちらを直すか決められないので止める
    two = {"policies": [one["policies"][0], {**one["policies"][0], "id": "p3"}]}
    with pytest.raises(SystemExit):
        ae.find_policy(two)


def test_policy_name_stays_as_first_published() -> None:
    # 名前を変えると publish.sh が別のポリシーを作り、許可の一覧が二重になる
    assert ae.POLICY_NAME == "mscb-skill-crystal-owner-only"
