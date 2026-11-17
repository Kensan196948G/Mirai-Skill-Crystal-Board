"""利用者の登録と、役割・担当（分野の認定者・上司）の付与（scripts/mscb_ops.py grant-access）。

役割だけでは、認定の儀も上司の確認も動かない。担当まで付けて、はじめて画面に仕事が出る。
試用環境の人を増やす道は、この1つにそろえる（画面の管理は、いる人の役割を変えるため）。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .conftest import EMAIL, q

ROOT = Path(__file__).resolve().parents[2]
FIELDS = "concrete,katawaku,kozo,kui,jiban"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "mscb_ops.py"), *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


def grant(email: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return run(
        "grant-access",
        "--email",
        email,
        "--name",
        "新井 見習",
        "--dept",
        "技術部（試験）",
        "--roles",
        "learner,supervisor,expert,exec",
        "--fields",
        FIELDS,
        "--supervisee",
        EMAIL["learner"],
        "--supervisor",
        EMAIL["m1"],
        *extra,
    )


def person(email: str) -> dict[str, str] | None:
    rows = q("ops", "SELECT id, display_name, dept, status FROM person WHERE email = :e", e=email)
    return rows[0] if rows else None


def roles(pid: str) -> list[str]:
    return [
        r["role"]
        for r in q("ops", "SELECT role FROM role_assignment WHERE person_id = :p AND revoked_at IS NULL ORDER BY role", p=pid)
    ]


def test_grant_access_adds_person_roles_and_assignments(app_env: None) -> None:  # noqa: ARG001
    new = "new.person@mscb.example.invalid"
    done = grant(new)
    assert done.returncode == 0, done.stderr
    p = person(new)
    assert p is not None
    assert p["display_name"] == "新井 見習"
    assert p["dept"] == "技術部（試験）"
    assert p["status"] == "active"
    assert roles(p["id"]) == ["exec", "expert", "learner", "supervisor"]
    certifier_fields = [
        r["field_id"]
        for r in q(
            "ops",
            "SELECT field_id FROM certifier WHERE person_id = :p AND revoked_at IS NULL ORDER BY field_id",
            p=p["id"],
        )
    ]
    assert certifier_fields == ["concrete", "jiban", "katawaku", "kozo", "kui"]
    # 上司として見る人と、この人の上司（実践経験を確かめる人）の両方
    sup = q(
        "ops",
        "SELECT l.email AS learner, s.email AS supervisor FROM supervisor sp "
        "JOIN person l ON l.id = sp.learner_id JOIN person s ON s.id = sp.supervisor_id "
        "WHERE (l.id = :p OR s.id = :p) AND sp.revoked_at IS NULL ORDER BY 1",
        p=p["id"],
    )
    assert sup == [
        {"learner": EMAIL["learner"], "supervisor": new},
        {"learner": new, "supervisor": EMAIL["m1"]},
    ]
    # 付けた人は、操作ログに残る（人が付けた、が分かる）
    assert q("ops", "SELECT result FROM audit_log WHERE action = 'admin.access' ORDER BY id DESC LIMIT 1")[0]["result"] == "ok"


def test_grant_access_is_idempotent(app_env: None) -> None:  # noqa: ARG001
    new = "again.person@mscb.example.invalid"
    assert grant(new).returncode == 0
    p = person(new)
    assert p is not None
    before = len(roles(p["id"]))
    assert grant(new).returncode == 0
    assert len(roles(p["id"])) == before
    assert q("ops", "SELECT count(*) AS n FROM certifier WHERE person_id = :p AND revoked_at IS NULL", p=p["id"])[0]["n"] == 5
    assert q("ops", "SELECT count(*) AS n FROM supervisor WHERE learner_id = :p AND revoked_at IS NULL", p=p["id"])[0]["n"] == 1


def test_unknown_role_is_rejected_and_nothing_is_written(app_env: None) -> None:  # noqa: ARG001
    bad = "bad.role@mscb.example.invalid"
    done = grant(bad, "--roles", "learner,king")
    assert done.returncode != 0
    assert "役割" in done.stderr
    assert person(bad) is None  # 途中まで書かない


def test_cannot_be_own_supervisor(app_env: None) -> None:  # noqa: ARG001
    me = "self.boss@mscb.example.invalid"
    done = grant(me, "--supervisor", me)
    assert done.returncode != 0
    assert "自分の上司" in done.stderr
    assert person(me) is None


def test_unknown_field_and_unknown_supervisee_are_rejected(app_env: None) -> None:  # noqa: ARG001
    bad_field = "bad.field@mscb.example.invalid"
    done = grant(bad_field, "--fields", "concrete,nope")
    assert done.returncode != 0
    assert "分野" in done.stderr
    assert person(bad_field) is None

    bad_who = "bad.supervisee@mscb.example.invalid"
    done = grant(bad_who, "--supervisee", "nobody@mscb.example.invalid")
    assert done.returncode != 0
    assert "見つかりません" in done.stderr
    assert person(bad_who) is None


def test_grant_access_sets_section(app_env: None) -> None:  # noqa: ARG001
    new = "section.person@mscb.example.invalid"
    done = grant(new, "--section", "seko")
    assert done.returncode == 0, done.stderr
    row = q("ops", "SELECT section_id FROM person WHERE email = :e", e=new)[0]
    assert row["section_id"] == "seko"
    # 本部がないときは、理由を出して止まる
    bad = grant("bad.section@mscb.example.invalid", "--section", "nope")
    assert bad.returncode != 0 and "本部を確かめてください" in bad.stderr
