"""Cloudflare Access の署名つきトークン（Cf-Access-Jwt-Assertion）の検証（詳細設計書 5.1、SEC-02）。

確かめること: 署名（チームの公開鍵、キーIDで選ぶ）、宛先 aud、発行元 iss、期限 exp。
1つでも合わなければ 401。公開鍵は入れ替わるため、取得した結果は短い時間（MSCB_ACCESS_CERTS_TTL_S）だけ持つ。
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

from ..config import Settings
from ..errors import AppError

HEADER = "Cf-Access-Jwt-Assertion"
ALGORITHMS = ["RS256"]


@dataclass(frozen=True)
class Identity:
    kind: str  # "person" | "agent"
    sub: str
    email: str
    client_id: str
    claims: dict[str, Any]


class KeySet:
    """公開鍵の置き場。キーIDが見つからないときは、TTL 内でも1回だけ取り直す（鍵の入れ替えに追従する）。"""

    def __init__(self, url: str, ttl_s: int) -> None:
        self.url = url
        self.ttl_s = ttl_s
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0
        self._lock = threading.Lock()

    def _load(self) -> dict[str, Any]:
        if self.url.startswith("file://"):
            data = json.loads(Path(urlparse(self.url).path).read_text(encoding="utf-8"))
        else:
            resp = httpx.get(self.url, timeout=5.0)
            resp.raise_for_status()
            data = resp.json()
        keys: dict[str, Any] = {}
        if not isinstance(data, dict):
            raise ValueError("JWKS の形が正しくありません")
        for k in data.get("keys", []):
            if isinstance(k, dict) and k.get("kty") == "RSA" and k.get("kid"):
                try:
                    keys[k["kid"]] = RSAAlgorithm.from_jwk(json.dumps(k))
                except jwt.PyJWTError:
                    continue  # 読めない鍵は使わない。ほかの鍵で検証を続ける
        return keys

    def get(self, kid: str) -> Any | None:
        with self._lock:
            now = time.monotonic()
            if not self._keys or now - self._fetched_at > self.ttl_s:
                self._keys, self._fetched_at = self._load(), now
            key = self._keys.get(kid)
            if key is None and now - self._fetched_at > 5:
                self._keys, self._fetched_at = self._load(), now
                key = self._keys.get(kid)
            return key


class AccessVerifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.keys = KeySet(settings.access_certs_url, settings.access_certs_ttl_s)

    def verify(self, token: str | None) -> Identity:
        if not token:
            raise AppError(401, "unauthenticated")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise AppError(401, "unauthenticated") from e
        if header.get("alg") not in ALGORITHMS or not header.get("kid"):
            raise AppError(401, "unauthenticated")
        try:
            key = self.keys.get(str(header["kid"]))
        except (httpx.HTTPError, OSError, ValueError, jwt.PyJWTError) as e:
            # 公開鍵を取れないときは、通さない（fail closed）
            raise AppError(401, "unauthenticated") from e
        if key is None:
            raise AppError(401, "unauthenticated")
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=ALGORITHMS,
                audience=self.settings.access_aud,
                issuer=self.settings.issuer,
                options={"require": ["exp", "iat", "iss", "aud"]},
                leeway=5,
            )
        except jwt.PyJWTError as e:
            raise AppError(401, "unauthenticated") from e
        sub = str(claims.get("sub") or "")
        email = str(claims.get("email") or "")
        common_name = str(claims.get("common_name") or "")
        # サービストークンで通った要求は sub が空で、common_name に Client ID が入る（詳細設計書 5.2）
        if not sub and common_name:
            return Identity("agent", "", "", common_name, claims)
        if not sub and not email:
            raise AppError(401, "unauthenticated")
        return Identity("person", sub, email.lower(), "", claims)
