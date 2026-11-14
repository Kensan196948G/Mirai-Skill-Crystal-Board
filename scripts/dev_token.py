"""開発・試験の環境だけで使う、Cloudflare Access のトークンの代わり（本番では使わない）。

Cloudflare を通さずに api を確かめるため、手元の鍵で同じ形の署名つきトークンをつくる。
api は MSCB_ACCESS_CERTS_URL=file://…/jwks.json を、dev/test/preview のときだけ受け付ける（config.validate）。
鍵は ~/.config/mscb/dev_access/ に置き、レポジトリに入れない。

  uv run python scripts/dev_token.py init                    # 鍵をつくり、jwks.json の場所を出す
  uv run python scripts/dev_token.py person --email learner@mscb.example.invalid
  uv run python scripts/dev_token.py agent --client-id mscb-worker-dev.access
"""

from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

DIR = Path(os.environ.get("MSCB_DEV_ACCESS_DIR", Path.home() / ".config" / "mscb" / "dev_access"))
KID = "mscb-dev-1"


def init() -> Path:
    DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DIR, 0o700)
    priv = DIR / "private.pem"
    if not priv.exists():
        new = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        priv.write_bytes(
            new.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        )
        os.chmod(priv, 0o600)
    key = serialization.load_pem_private_key(priv.read_bytes(), password=None)
    assert isinstance(key, rsa.RSAPrivateKey)
    jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    jwk |= {"kid": KID, "alg": "RS256", "use": "sig"}
    (DIR / "jwks.json").write_text(json.dumps({"keys": [jwk]}), encoding="utf-8")
    return DIR / "jwks.json"


def token(claims: dict[str, object], ttl: int = 3600) -> str:
    team = os.environ["MSCB_ACCESS_TEAM_DOMAIN"]
    aud = os.environ["MSCB_ACCESS_AUD"]
    now = int(time.time())
    base = {
        "iss": f"https://{team}",
        "aud": [aud],
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "type": "app",
        "identity_nonce": uuid.uuid4().hex,
    }
    key = (DIR / "private.pem").read_bytes()
    return jwt.encode(base | claims, key, algorithm="RS256", headers={"kid": KID})


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p = sub.add_parser("person")
    p.add_argument("--email", required=True)
    p.add_argument("--sub")
    a = sub.add_parser("agent")
    a.add_argument("--client-id", required=True)
    args = ap.parse_args()
    if args.cmd == "init":
        print(f"file://{init()}")
    elif args.cmd == "person":
        print(token({"sub": args.sub or str(uuid.uuid5(uuid.NAMESPACE_DNS, args.email)), "email": args.email}))
    else:
        print(token({"sub": "", "common_name": args.client_id}))


if __name__ == "__main__":
    main()
