"""入口と認証・認可（SEC-02、SEC-03、TC-02、TC-03、TC-04 の一部、SP-AD-03）。"""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import OTHER_KEY, Client, make_token, person_token, q


def test_healthz(tc: Any) -> None:
    r = tc.get("/healthz")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_healthz_accepts_head(tc: Any) -> None:
    # 死活監視の HEAD に 405 を返していた（2026-11-14 本番ログ）。GET と同じ道で 200 を返す。
    # 本文を落とすのは ASGI サーバー（uvicorn）の役目で、TestClient では確かめられないため、ここでは状態だけを見る
    r = tc.head("/healthz")
    assert r.status_code == 200


@pytest.mark.parametrize(
    "token",
    [
        None,
        "not-a-jwt",
        person_token("learner", ttl=-60),  # 期限切れ
        person_token("learner", aud="other-app-aud"),  # 別のアプリの AUD
        person_token("learner", iss="https://evil.cloudflareaccess.com"),  # 別の発行元
        person_token("learner", key=OTHER_KEY),  # 別の鍵で署名
        person_token("learner", kid="unknown-kid"),  # 知らないキーID
    ],
    ids=["none", "garbage", "expired", "wrong-aud", "wrong-iss", "wrong-key", "unknown-kid"],
)
def test_tc02_bad_tokens_are_401(tc: Any, token: str | None) -> None:
    r = Client(tc, token).get("/api/v1/board")
    assert r.status_code == 401
    assert r.json()["code"] == "unauthenticated"


def test_tc02_tampered_signature_is_401(tc: Any) -> None:
    t = person_token("learner")
    head, body, sig = t.split(".")
    sig = ("A" if sig[0] != "A" else "B") + sig[1:]
    assert Client(tc, f"{head}.{body}.{sig}").get("/api/v1/me").status_code == 401


def _b64(b: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def test_tc02_hs256_with_public_key_is_401(tc: Any) -> None:
    # アルゴリズムのすり替え: 公開鍵（PEM）を HMAC の鍵にした HS256 と、alg=none を受け付けない
    import hashlib
    import hmac
    import json
    import time

    from cryptography.hazmat.primitives import serialization

    from .conftest import AUD, KEY, TEAM

    now = int(time.time())
    claims = {
        "sub": "x",
        "email": "learner@mscb.example.invalid",
        "iss": f"https://{TEAM}",
        "aud": [AUD],
        "iat": now,
        "exp": now + 600,
    }
    body = _b64(json.dumps(claims).encode())
    pem = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    head = _b64(json.dumps({"alg": "HS256", "kid": "test-kid-1", "typ": "JWT"}).encode())
    sig = _b64(hmac.new(pem, f"{head}.{body}".encode(), hashlib.sha256).digest())
    assert Client(tc, f"{head}.{body}.{sig}").get("/api/v1/me").status_code == 401
    none_head = _b64(json.dumps({"alg": "none", "kid": "test-kid-1"}).encode())
    assert Client(tc, f"{none_head}.{body}.").get("/api/v1/me").status_code == 401


def test_tc03_unregistered_person_sees_nothing(tc: Any) -> None:
    c = Client(tc, make_token({"sub": "nobody-sub", "email": "nobody@mscb.example.invalid"}))
    for path in ("/api/v1/me", "/api/v1/board", "/api/v1/battles"):
        r = c.get(path)
        assert r.status_code == 403
        assert r.json() == {"code": "not_registered", "message": "利用の登録がありません。管理者にお知らせください。"}


def test_person_without_role_is_not_registered(as_: Any) -> None:
    # 師匠として公開しているが役割のない人（m2）は、入口を通っても何も見えない
    assert as_("m2").get("/api/v1/board").json()["code"] == "not_registered"


def test_consent_required_before_board(as_: Any) -> None:
    me = as_("learner").get("/api/v1/me").json()
    assert me["consent_required"] is True
    assert as_("learner").get("/api/v1/board").json()["code"] == "consent_required"
    text = as_("learner").get("/api/v1/me/consent-text").json()
    assert [i["head"] for i in text["body"]["items"]] == ["使い道", "見られる人", "人事評価に使わない", "AIに渡す内容"]
    assert as_("learner").post("/api/v1/me/consent", {"version": 999}).status_code == 409
    assert as_("learner").post("/api/v1/me/consent", {"version": text["version"]}).status_code == 200
    assert as_("learner").get("/api/v1/board").status_code == 200


def test_write_requires_csrf_header_and_origin(tc: Any, consented_all: None) -> None:
    h = {"Cf-Access-Jwt-Assertion": person_token("learner")}
    assert tc.put("/api/v1/me/settings", json={}, headers=h).json()["code"] == "csrf"
    bad = h | {"X-MSCB-Request": "1", "Origin": "https://evil.example"}
    assert tc.put("/api/v1/me/settings", json={}, headers=bad).status_code == 403
    ok = h | {"X-MSCB-Request": "1", "Origin": "https://mscb.example.invalid"}
    body = {"sound": False, "reduce_motion": True, "use_focus": True}
    assert tc.put("/api/v1/me/settings", json=body, headers=ok).json() == body


def test_security_headers(as_: Any, consented_all: None) -> None:
    r = as_("learner").get("/api/v1/me")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_agent_token_on_person_route_is_403(as_: Any) -> None:
    r = as_("agent").get("/api/v1/board")
    assert r.status_code == 403 and r.json()["code"] == "agent_forbidden"


def test_person_token_on_agent_route_is_403(as_: Any, consented_all: None) -> None:
    assert as_("m1").get("/api/v1/agent/cert-requests").status_code == 403


def test_unknown_agent_is_403(tc: Any) -> None:
    c = Client(tc, make_token({"sub": "", "common_name": "unknown.access"}))
    assert c.get("/api/v1/agent/cert-requests").status_code == 403
    rows = q("ops", "SELECT result FROM audit_log WHERE action = 'agent.login' AND actor_id = 'unknown.access'")
    assert rows and rows[-1]["result"] == "denied"


def test_role_limits_hide_functions(as_: Any, consented_all: None) -> None:
    # 役割によって使えない機能は、APIでも拒否する（UR-08 の裏付け）
    assert as_("learner").get("/api/v1/map").status_code == 403
    assert as_("learner").get("/api/v1/admin/audit").status_code == 403
    assert as_("exec").get("/api/v1/battles").status_code == 403
    assert as_("exec").get("/api/v1/map").status_code == 200
    assert as_("learner").get("/api/v1/board?version=1").status_code == 200  # 最新の版は誰でも


def test_malformed_ids_are_422_not_500(as_: Any, consented_all: None) -> None:
    assert as_("learner").get("/api/v1/cert-requests/not-a-uuid").status_code == 422
    assert as_("learner").get("/api/v1/battle-runs/not-a-uuid").status_code == 422
    assert as_("m1").get("/api/v1/admin/audit?since=not-a-date").status_code == 422
