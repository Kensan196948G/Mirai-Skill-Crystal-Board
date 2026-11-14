"""Idempotency-Key（詳細設計書 7.1、FR-RT）。同じ鍵で同じ内容なら前の応答を返し、違う内容なら 422（F-6）。"""

from __future__ import annotations

from typing import Any

from .conftest import q


def test_same_key_with_different_body_is_rejected(as_: Any, consented_all: None) -> None:
    key = {"Idempotency-Key": "practice-kui2-0001"}
    body = {
        "crystal_id": "kui-2",
        "light": 2,
        "period": "2026年10月",
        "site": "試験現場A",
        "did": "杭の打止め管理",
        "verifier": "潮見 匠",
    }
    r1 = as_("learner").post("/api/v1/cert-requests", body, headers=key)
    assert r1.status_code == 200, r1.text
    # 応答が届かず、同じ内容で送り直した → 前の応答（同じ申請）
    assert as_("learner").post("/api/v1/cert-requests", body, headers=key).json()["id"] == r1.json()["id"]
    # キーの並びが違うだけなら同じ内容
    assert as_("learner").post("/api/v1/cert-requests", dict(reversed(list(body.items()))), headers=key).status_code == 200
    # 内容を直して同じ鍵で送った → 黙って捨てず 422（直した内容は保存されていないと分かるように）
    r3 = as_("learner").post("/api/v1/cert-requests", body | {"did": "杭の打止め管理と記録の整理"}, headers=key)
    assert r3.status_code == 422, r3.text
    rows = q("ops", "SELECT evidence->>'did' AS did FROM cert_request WHERE crystal_id = 'kui-2' AND light = 2")
    assert [r["did"] for r in rows] == ["杭の打止め管理"]


def test_certify_key_is_bound_to_the_request(as_: Any, consented_all: None) -> None:
    # 認定の鍵は申請ごとの操作名（cert.certify:<申請>）に結びつく。同じ鍵を別の申請に使うと 422。本文は空どうしで比べる
    from mscb_worker.tasks import run_once

    learner = q("ops", "SELECT id FROM person WHERE email = 'learner@mscb.example.invalid'")[0]["id"]
    rids = [
        q(
            "ops",
            "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
            "VALUES (:l, :c, 1, 'battle', CAST(:e AS jsonb), :l) RETURNING id",
            l=learner,
            c=c,
            e='{"run_ids": []}',
        )[0]["id"]
        for c in ("kozo-8", "kozo-9")
    ]
    run_once()  # 認定票をつくり、確認待ちに進める
    key = {"Idempotency-Key": "certify-kui2-002"}
    first = as_("m1").post(f"/api/v1/cert-requests/{rids[0]}/certify", headers=key)
    assert first.status_code == 200, first.text
    assert as_("m1").post(f"/api/v1/cert-requests/{rids[0]}/certify", headers=key).json()["status"] == "certified"
    assert as_("m1").post(f"/api/v1/cert-requests/{rids[1]}/certify", headers=key).status_code == 422
