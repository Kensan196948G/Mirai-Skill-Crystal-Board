"""試験の共通部品。専用の試験 DB（名前が _test で終わる、MSCB_ENV=test）だけを使う。

接続先は MSCB_TEST_ENV_FILE（既定 ~/.config/mscb/test.env）から読む。値は画面に出さない。
モジュールごとに、スキーマを空から最新まで上げ直す（downgrade base → upgrade head）。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
TEAM = "mscb-test.cloudflareaccess.com"
AUD = "mscb-test-aud"
KID = "test-kid-1"
AGENT_CLIENT = "mscb-worker-dev.access"
EMAIL = {
    "learner": "learner@mscb.example.invalid",
    "m1": "m1@mscb.example.invalid",
    "exec": "exec@mscb.example.invalid",
    "m2": "m2@mscb.example.invalid",
}


def _load_env() -> None:
    env_file = Path(os.environ.get("MSCB_TEST_ENV_FILE", Path.home() / ".config" / "mscb" / "test.env"))
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    if os.environ.get("MSCB_ENV") != "test":
        pytest.exit("MSCB_ENV=test の環境だけで試験します", returncode=2)
    for k in ("MSCB_DB_DSN_OPS", "MSCB_DB_DSN_PERSON", "MSCB_DB_DSN_AGENT"):
        db = make_url(os.environ[k]).database or ""
        if not db.endswith("_test"):
            pytest.exit(f"{k} が試験用の DB（_test で終わる名前）ではありません", returncode=2)


_load_env()
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def jwks_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    d = tmp_path_factory.mktemp("jwks")
    jwk = json.loads(RSAAlgorithm.to_jwk(KEY.public_key())) | {"kid": KID, "alg": "RS256"}
    p = d / "jwks.json"
    p.write_text(json.dumps({"keys": [jwk]}), encoding="utf-8")
    return f"file://{p}"


def make_token(
    claims: dict[str, Any],
    *,
    key: Any = None,
    kid: str = KID,
    aud: str = AUD,
    iss: str | None = None,
    ttl: int = 600,
    alg: str = "RS256",
) -> str:
    now = int(time.time())
    base = {"iss": iss or f"https://{TEAM}", "aud": [aud], "iat": now, "nbf": now, "exp": now + ttl, "type": "app"}
    pem = (key or KEY).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return jwt.encode(base | claims, pem, algorithm=alg, headers={"kid": kid})


def person_token(who: str, **kw: Any) -> str:
    email = EMAIL.get(who, who)
    return make_token({"sub": str(uuid.uuid5(uuid.NAMESPACE_DNS, email)), "email": email}, **kw)


def agent_token(client_id: str = AGENT_CLIENT) -> str:
    return make_token({"sub": "", "common_name": client_id})


def ops(*args: str) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "mscb_ops.py"), *args], check=True, cwd=ROOT, stdout=subprocess.DEVNULL
    )


def reset_db() -> None:
    alembic = [sys.executable, "-m", "alembic", "-c", str(ROOT / "api" / "alembic.ini")]
    subprocess.run([*alembic, "downgrade", "base"], check=True, cwd=ROOT, capture_output=True)
    subprocess.run([*alembic, "upgrade", "head"], check=True, cwd=ROOT, capture_output=True)
    ops("bootstrap-admin", "--email", EMAIL["m1"], "--name", "潮見 匠")
    ops("load-rules")
    ops("load-board", "--approver", EMAIL["m1"])
    ops("load-sections")
    ops("load-shared-skills")
    ops("seed-demo")


def publish_stage_pilot(as_: Any) -> None:
    """段階と前提の辺を持つ版を、公開版として用意する（試験用 DB の中だけ。人の承認・公開の代わりではない）。

    すでに段階を持つ版が公開されていれば、何もしない。前提の灯の判定は公開版で行うため、
    前提を見る試験は、これを呼んでから確かめる。
    """
    board = as_("m1").get("/api/v1/board").json()
    if any(c["stage"] is not None for f in board["fields"] for c in f["crystals"]):
        return
    ops("load-stage-pilot")
    changes = as_("m1").get("/api/v1/board/changes").json()
    no = next(c["no"] for c in changes if c["note"].startswith("段階と前提の辺のパイロット"))
    assert as_("m1").post(f"/api/v1/board/changes/{no}/submit").status_code == 200
    assert as_("exec").post(f"/api/v1/board/versions/{no}/approve").status_code == 200
    assert as_("m1").post(f"/api/v1/board/versions/{no}/publish").status_code == 200


@pytest.fixture(scope="module")
def app_env(jwks_url: str) -> Iterator[None]:
    os.environ.update(
        {
            "MSCB_ACCESS_TEAM_DOMAIN": TEAM,
            "MSCB_ACCESS_AUD": AUD,
            "MSCB_ACCESS_CERTS_URL": jwks_url,
            "MSCB_ALLOWED_ORIGINS": "https://mscb.example.invalid",
            "MSCB_AI_PROVIDER": "none",
        }
    )
    os.environ.pop("MSCB_MAP_DUMMY_ENABLED", None)
    reset_db()
    from mscb import config, db
    from mscb.auth import context

    config.get_settings.cache_clear()
    context.verifier.cache_clear()
    db.reset_engines()
    yield
    db.reset_engines()


class Client:
    def __init__(self, tc: Any, token: str | None) -> None:
        self.tc, self.token = tc, token

    def _h(self, extra: dict[str, str] | None, write: bool) -> dict[str, str]:
        h = {"Cf-Access-Jwt-Assertion": self.token} if self.token else {}
        if write:
            h["X-MSCB-Request"] = "1"
        return h | (extra or {})

    def get(self, path: str, **kw: Any) -> Any:
        return self.tc.get(path, headers=self._h(kw.pop("headers", None), False), **kw)

    def post(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.tc.post(path, json=json, headers=self._h(kw.pop("headers", None), True), **kw)

    def put(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.tc.put(path, json=json, headers=self._h(kw.pop("headers", None), True), **kw)

    def delete(self, path: str, **kw: Any) -> Any:
        return self.tc.delete(path, headers=self._h(kw.pop("headers", None), True), **kw)


@pytest.fixture(scope="module")
def tc(app_env: None) -> Any:
    from fastapi.testclient import TestClient

    from mscb.main import app

    return TestClient(app)


@pytest.fixture(scope="module")
def as_(tc: Any) -> Any:
    def make(who: str) -> Client:
        return Client(tc, agent_token() if who == "agent" else person_token(who))

    return make


@pytest.fixture(scope="module")
def consented_all(as_: Any) -> None:
    for who in ("learner", "m1", "exec"):
        v = as_(who).get("/api/v1/me").json()["consent_version"]
        assert as_(who).post("/api/v1/me/consent", {"version": v}).status_code == 200


def raw_engine(kind: str) -> Any:
    dsn = os.environ[{"ops": "MSCB_DB_DSN_OPS", "person": "MSCB_DB_DSN_PERSON", "agent": "MSCB_DB_DSN_AGENT"}[kind]]
    return create_engine(dsn, connect_args={"options": "-c search_path=mscb"})


def q(kind: str, sql: str, **params: Any) -> list[dict[str, Any]]:
    eng = raw_engine(kind)
    try:
        with eng.begin() as conn:
            res = conn.execute(text(sql), params)
            return [dict(r._mapping) for r in res] if res.returns_rows else []
    finally:
        eng.dispose()


def person_id(who: str) -> str:
    return str(q("ops", "SELECT id FROM person WHERE email = :e", e=EMAIL[who])[0]["id"])
