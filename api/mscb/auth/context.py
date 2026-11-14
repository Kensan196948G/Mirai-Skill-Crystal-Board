"""要求ごとの文脈（誰が、どの役割で）。Cloudflare は「誰か」まで、何ができるかはアプリが決める（P-02、SEC-03）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from fastapi import Depends, Request

from .. import audit, policy
from ..config import get_settings
from ..db import execute, row, rows, scalar, tx
from ..errors import AppError, forbidden
from .access import HEADER, AccessVerifier, Identity


@lru_cache(maxsize=1)
def verifier() -> AccessVerifier:
    return AccessVerifier(get_settings())


@dataclass
class Ctx:
    kind: str
    person_id: str | None = None
    display_name: str = ""
    roles: frozenset[str] = field(default_factory=frozenset)
    consent_ok: bool = False
    agent_id: str | None = None
    agent_name: str = ""
    agent_ops: frozenset[str] = field(default_factory=frozenset)

    @property
    def actor_id(self) -> str:
        return (self.person_id if self.kind == "person" else self.agent_id) or ""

    @property
    def db_kind(self) -> str:
        # エージェントの要求は、エージェント用の接続だけを使う（詳細設計書 5.3）
        return "agent" if self.kind == "agent" else "person"

    def require(self, operation: str, target: dict[str, Any] | None = None) -> set[str]:
        """権限の表で許される範囲を返す。表にない組み合わせは拒否し、操作ログに「拒否」を残す。"""
        if self.kind == "agent":
            ok = policy.agent_allowed(operation) and operation in self.agent_ops
            scopes = {policy.TABLE[operation][policy.AGENT]} if ok else set()
        else:
            scopes = policy.scopes_for(operation, self.roles)
        if not scopes:
            audit.write_denied(self.kind, self.actor_id, operation, target or {}, self.db_kind)
            raise forbidden("agent_forbidden" if self.kind == "agent" else "forbidden")
        return scopes

    def deny(self, operation: str, target: dict[str, Any] | None = None, code: str = "forbidden") -> AppError:
        audit.write_denied(self.kind, self.actor_id, operation, target or {}, self.db_kind)
        return forbidden(code)


def identity(request: Request) -> Identity:
    cached = getattr(request.state, "identity", None)
    if cached is not None:
        return cached
    ident = verifier().verify(request.headers.get(HEADER))
    request.state.identity = ident
    return ident


def _load_person(ident: Identity) -> Ctx:
    with tx("person") as conn:
        p = None
        if ident.sub:
            p = row(conn, "SELECT id, display_name, status, access_sub FROM person WHERE access_sub = :s", s=ident.sub)
        if p is None and ident.email:
            p = row(conn, "SELECT id, display_name, status, access_sub FROM person WHERE email = :e", e=ident.email)
            # はじめて入ったときに、入口の識別子を結び付ける（別の識別子が結び付いていれば拒否）
            if p is not None and ident.sub:
                if p["access_sub"] is None:
                    execute(conn, "UPDATE person SET access_sub = :s WHERE id = :i", s=ident.sub, i=p["id"])
                elif p["access_sub"] != ident.sub:
                    p = None
        if p is None or p["status"] != "active":
            raise AppError(403, "not_registered")
        roles = frozenset(
            r["role"]
            for r in rows(conn, "SELECT role FROM role_assignment WHERE person_id = :i AND revoked_at IS NULL", i=p["id"])
        )
        if not roles:
            raise AppError(403, "not_registered")
        consent_ok = bool(
            scalar(
                conn,
                "SELECT EXISTS (SELECT 1 FROM consent WHERE person_id = :i AND withdrawn_at IS NULL "
                "AND text_version = (SELECT max(version) FROM consent_text))",
                i=p["id"],
            )
        )
    return Ctx(kind="person", person_id=str(p["id"]), display_name=p["display_name"], roles=roles, consent_ok=consent_ok)


def person_ctx(ident: Identity = Depends(identity)) -> Ctx:
    if ident.kind != "person":
        # エージェントは /api/v1/agent/ だけ。人の宛先に来たら 403（詳細設計書 5.2）
        audit.write_denied("agent", ident.client_id, "route.person", {}, "agent")
        raise forbidden("agent_forbidden")
    return _load_person(ident)


def consented(ctx: Ctx = Depends(person_ctx)) -> Ctx:
    """同意しなければ、盤は使えない（SP-AD-03）。"""
    if not ctx.consent_ok:
        raise AppError(403, "consent_required")
    return ctx


def agent_ctx(ident: Identity = Depends(identity)) -> Ctx:
    if ident.kind != "agent":
        raise forbidden("forbidden")
    with tx("agent") as conn:
        a = row(
            conn,
            "SELECT id, name, operations, enabled FROM agent_account WHERE access_client_id = :c",
            c=ident.client_id,
        )
    if a is None or not a["enabled"]:
        audit.write_denied("agent", ident.client_id, "agent.login", {}, "agent")
        raise forbidden("agent_forbidden")
    return Ctx(kind="agent", agent_id=str(a["id"]), agent_name=a["name"], agent_ops=frozenset(a["operations"]))
