"""設定値（詳細設計書 9章）。秘密の値は環境変数か鍵の置き場から読み、プログラムに書かない。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

DEV_ENVS = frozenset({"dev", "test", "preview"})


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw in (None, ""):
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    env: str
    access_team_domain: str
    access_aud: str
    access_certs_url: str
    access_certs_ttl_s: int
    db_dsn_person: str
    db_dsn_agent: str
    allowed_origins: tuple[str, ...]
    ai_enabled: bool
    ai_timeout_s: int
    cert_sheet_wait_min: int
    cert_stale_days: int
    map_min_people: int
    map_dummy_enabled: bool
    wish_max_steps: int
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def issuer(self) -> str:
        return f"https://{self.access_team_domain}"

    @property
    def is_dev(self) -> bool:
        return self.env in DEV_ENVS


def load_settings() -> Settings:
    env = os.environ.get("MSCB_ENV", "dev")
    team = os.environ.get("MSCB_ACCESS_TEAM_DOMAIN", "")
    certs = os.environ.get("MSCB_ACCESS_CERTS_URL") or (f"https://{team}/cdn-cgi/access/certs" if team else "")
    origins = tuple(o.strip() for o in os.environ.get("MSCB_ALLOWED_ORIGINS", "").split(",") if o.strip())
    s = Settings(
        env=env,
        access_team_domain=team,
        access_aud=os.environ.get("MSCB_ACCESS_AUD", ""),
        access_certs_url=certs,
        access_certs_ttl_s=_int("MSCB_ACCESS_CERTS_TTL_S", 600),
        db_dsn_person=os.environ.get("MSCB_DB_DSN_PERSON", ""),
        db_dsn_agent=os.environ.get("MSCB_DB_DSN_AGENT", ""),
        allowed_origins=origins,
        ai_enabled=_bool("MSCB_AI_ENABLED", True),
        ai_timeout_s=_int("MSCB_AI_TIMEOUT_S", 10),
        cert_sheet_wait_min=_int("MSCB_CERT_SHEET_WAIT_MIN", 10),
        cert_stale_days=_int("MSCB_CERT_STALE_DAYS", 14),
        map_min_people=_int("MSCB_MAP_MIN_PEOPLE", 5),
        # 仮データを混ぜた集計（A-07）は実証実験の間だけ。dev 系の環境の外では既定で切る
        map_dummy_enabled=_bool("MSCB_MAP_DUMMY_ENABLED", env in DEV_ENVS),
        wish_max_steps=_int("MSCB_WISH_MAX_STEPS", 14),
    )
    validate(s)
    return s


def validate(s: Settings) -> None:
    missing = [
        n
        for n, v in (
            ("MSCB_ACCESS_TEAM_DOMAIN", s.access_team_domain),
            ("MSCB_ACCESS_AUD", s.access_aud),
            ("MSCB_DB_DSN_PERSON", s.db_dsn_person),
            ("MSCB_DB_DSN_AGENT", s.db_dsn_agent),
        )
        if not v
    ]
    if missing:
        raise RuntimeError("設定が足りません: " + ", ".join(missing))
    # 公開鍵をファイルから読むのは、開発・試験の環境だけ（本番は Cloudflare のチームの公開鍵）
    if s.access_certs_url.startswith("file://") and not s.is_dev:
        raise RuntimeError("MSCB_ACCESS_CERTS_URL に file:// を使えるのは dev/test/preview だけです")
    if not (s.access_certs_url.startswith("https://") or s.access_certs_url.startswith("file://")):
        raise RuntimeError("MSCB_ACCESS_CERTS_URL は https:// で指定してください")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
