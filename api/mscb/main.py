"""MSCB api（FastAPI）。人もエージェントも Cloudflare の入口を通ってから届く（P-01）。

- 要求ごとに署名つきトークンを検証する（SEC-02）。人は役割表、エージェントはアカウント表と照合する。
- 人は /api/v1/…、エージェントは /api/v1/agent/… だけ。逆は 403。
- 書き込みは専用のヘッダー X-MSCB-Request と送り元（Origin）を確かめる（詳細設計書 5.4）。
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Body, Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import Connection
from sqlalchemy.exc import DBAPIError, IntegrityError

from . import audit, battle, board, cert, people, wish
from .auth.context import Ctx, agent_ctx, consented, person_ctx
from .config import get_settings
from .db import execute, person_engine, row, rows, scalar, tx
from .errors import AppError, forbidden, invalid, not_found
from .inputs import as_dict, as_int, as_list, as_str_list
from .policy import scopes_for

log = logging.getLogger("mscb")
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "X-MSCB-Request"

app = FastAPI(title="MSCB api", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if request.method in WRITE_METHODS and request.url.path.startswith("/api/"):
        if request.headers.get(CSRF_HEADER) != "1":
            return JSONResponse(AppError(403, "csrf").body(), status_code=403)
        origin = request.headers.get("origin")
        allowed = get_settings().allowed_origins
        if origin and allowed and origin not in allowed:
            return JSONResponse(AppError(403, "csrf").body(), status_code=403)
        if origin and not allowed and not get_settings().is_dev:
            return JSONResponse(AppError(403, "csrf").body(), status_code=403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(AppError)
async def app_error(_: Request, e: AppError) -> JSONResponse:
    return JSONResponse(e.body(), status_code=e.status)


@app.exception_handler(DBAPIError)
async def db_error(request: Request, e: DBAPIError) -> JSONResponse:
    code = getattr(getattr(e, "orig", None), "sqlstate", None)
    if code == "42501":  # insufficient_privilege: データベースの権限・引き金が拒否した
        log.warning("db denied %s %s", request.method, request.url.path)
        return JSONResponse(AppError(403, "forbidden").body(), status_code=403)
    if isinstance(e, IntegrityError) or code in ("23505", "23514", "23503", "23P01"):
        return JSONResponse(AppError(409, "conflict").body(), status_code=409)
    if code in ("22P02", "22007", "22008", "22003"):  # 番号・日時・数値の形が正しくない入力
        return JSONResponse(AppError(422, "invalid").body(), status_code=422)
    log.exception("db error")
    return JSONResponse(
        {"code": "error", "message": "うまくいきませんでした。時間をおいて、もう一度お試しください。"}, status_code=500
    )


# 死活監視は HEAD で問い合わせることが多い。GET と同じ道で HEAD も受ける（本文は返さない）
@app.api_route("/healthz", methods=["GET", "HEAD"])
def healthz() -> dict[str, Any]:
    with person_engine().connect() as conn:
        ok = conn.exec_driver_sql("SELECT 1").scalar() == 1
        v = conn.exec_driver_sql("SELECT max(no) FROM mscb.board_version WHERE status = 'published'").scalar()
    return {"status": "ok" if ok else "ng", "board_version": v}


api = APIRouter(prefix="/api/v1")


def _body_hash(body: Any) -> str:
    """要求の本文のハッシュ。キーの並びによらず、同じ内容なら同じ値になる。"""
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _idem(conn: Connection, ctx: Ctx, key: str | None, endpoint: str, body: Any = None) -> dict[str, Any] | None:
    if not key:
        return None
    if not 8 <= len(key) <= 100:
        raise invalid("Idempotency-Key は8〜100文字にしてください。")
    # 名前空間 7102 = Idempotency-Key（操作ログ・盤の版のロックと重ならないよう2引数で取る）
    conn.exec_driver_sql("SELECT pg_advisory_xact_lock(7102, hashtext(%s))", (f"{ctx.actor_id}:{key}",))
    r = row(conn, "SELECT endpoint, response, request_hash FROM idempotency WHERE actor = :a AND key = :k", a=ctx.actor_id, k=key)
    if r is None:
        return None
    if r["endpoint"] != endpoint:
        raise invalid("同じ Idempotency-Key を、別の操作に使えません。")
    # 同じ鍵で内容が違うときは、前の応答で済ませない（直した内容が黙って捨てられていた。F-6）。
    # 列を足す前の行（NULL）は比べない
    if r["request_hash"] is not None and r["request_hash"] != _body_hash(body):
        raise invalid("同じ Idempotency-Key で、内容の違う送信はできません。画面を開き直してから、もう一度送ってください。")
    return r["response"]


def _idem_save(conn: Connection, ctx: Ctx, key: str | None, endpoint: str, resp: dict[str, Any], body: Any = None) -> None:
    if key:
        execute(
            conn,
            "INSERT INTO idempotency (actor, key, endpoint, status, response, request_hash) "
            "VALUES (:a, :k, :e, 200, CAST(:r AS jsonb), :h)",
            a=ctx.actor_id,
            k=key,
            e=endpoint,
            r=json.dumps(resp, ensure_ascii=False, default=str),
            h=_body_hash(body),
        )


# ===== 自分 =====


@api.get("/me")
def get_me(ctx: Ctx = Depends(person_ctx)) -> dict[str, Any]:
    with tx() as conn:
        return people.me(conn, ctx.person_id or "", ctx.roles, ctx.consent_ok)


@api.get("/me/consent-text")
def get_consent_text(ctx: Ctx = Depends(person_ctx)) -> dict[str, Any]:
    with tx() as conn:
        return people.consent_text(conn)


@api.post("/me/consent")
def post_consent(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(person_ctx)) -> dict[str, Any]:
    ctx.require("consent.agree")
    version = as_int(body.get("version"), 1, 1_000_000)
    with tx() as conn:
        people.agree(conn, ctx.person_id or "", version)
    return {"ok": True}


@api.put("/me/profile")
def put_profile(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("profile.write")
    with tx() as conn:
        people.put_profile(conn, ctx.person_id or "", body)
    return {"ok": True}


@api.put("/me/settings")
def put_settings(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(person_ctx)) -> dict[str, Any]:
    ctx.require("settings.write")
    with tx() as conn:
        return people.put_settings(conn, ctx.person_id or "", body)


@api.put("/me/mentor-profile")
def put_mentor_profile(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("mentor_profile.write")
    with tx() as conn:
        return people.put_mentor_profile(conn, ctx.person_id or "", body)


@api.get("/me/sphere")
def get_sphere(ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    """スフィアシート（自分の技の台帳）。本人の分だけを返す（決定 2026-11-18）。"""
    ctx.require("board.read")
    with tx() as conn:
        return people.sphere(conn, ctx.person_id or "")


# ===== 盤 =====


@api.get("/board")
def get_board(version: int | None = Query(None), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board.read")
    with tx() as conn:
        latest = board.latest_published(conn)
        if version is not None and version != latest:
            ctx.require("board.versions.read", {"version": version})
        learner = ctx.person_id if "learner" in ctx.roles else None
        return board.payload(conn, version or latest, learner)


@api.get("/board/versions")
def get_versions(ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    ctx.require("board.versions.read")
    with tx() as conn:
        return board.versions(conn)


@api.get("/crystals/{crystal_id}")
def get_crystal(crystal_id: str, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board.read")
    with tx() as conn:
        c = row(
            conn,
            "SELECT c.id, c.name, c.learn, c.deep, c.origin, f.id AS field_id, f.name AS field_name "
            "FROM crystal c JOIN field f ON f.id = c.field_id WHERE c.id = :i",
            i=crystal_id,
        )
        state = board.visible_state(conn, crystal_id)
        if c is None or state is None:
            raise not_found()
        if state == "dormant":
            return {
                "id": crystal_id,
                "state": state,
                "name": "まだ生まれていない結晶",
                "learn": "",
                "field_id": c["field_id"],
                "field_name": c["field_name"],
            }
        out = {**c, "state": state}
        if "learner" in ctx.roles:
            out["light"] = battle.level(conn, ctx.person_id or "", crystal_id)
            out["battles"] = [b for b in battle.list_for(conn, ctx.person_id or "") if b["crystal_id"] == crystal_id]
        return out


# ===== こうなりたい =====


@api.post("/wish")
def post_wish(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("wish.use")
    with tx() as conn:
        return wish.propose(conn, ctx.person_id or "", str(body.get("text") or ""))


@api.get("/wish/latest")
def get_wish(ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("wish.use")
    with tx() as conn:
        return {"route": wish.latest(conn, ctx.person_id or "")}


@api.delete("/wish/latest")
def delete_wish(ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("wish.use")
    with tx() as conn:
        wish.clear(conn, ctx.person_id or "")
    return {"ok": True}


# ===== 戦い =====


@api.get("/battles")
def get_battles(ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    ctx.require("battle.play")
    with tx() as conn:
        return battle.list_for(conn, ctx.person_id or "")


@api.post("/battles/{battle_id}/runs")
def post_run(battle_id: str, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("battle.play")
    with tx() as conn:
        return battle.start(conn, ctx.person_id or "", battle_id)


@api.post("/battle-runs/{run_id}/actions")
def post_action(run_id: str, body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("battle.play")
    with tx() as conn:
        return battle.act(conn, ctx.person_id or "", run_id, body)


@api.get("/battle-runs/{run_id}")
def get_run(run_id: str, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    with tx() as conn:
        rec = battle.run_record(conn, run_id)
        if rec is None:
            raise not_found()
        if rec["learner_id"] == ctx.person_id:
            ctx.require("battle.play")
            return rec
        ctx.require("cert.read", {"run": run_id})
        # 担当の専門者: その記録を添えた申請を、自分が確かめる場合だけ
        reqs = rows(conn, "SELECT * FROM cert_request WHERE evidence->'run_ids' ? :r", r=run_id)
        if not any(cert.can_read(conn, q, ctx.person_id or "", ctx.roles) for q in reqs):
            raise ctx.deny("cert.read", {"run": run_id})
        return rec


# ===== 認定 =====


@api.post("/cert-requests")
def post_cert(
    body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented), idem: str | None = Header(None, alias="Idempotency-Key")
) -> dict[str, Any]:
    ctx.require("cert.request")
    with tx() as conn:
        prev = _idem(conn, ctx, idem, "cert.request", body)
        if prev is not None:
            return prev
        out = cert.create(conn, ctx.person_id or "", body)
        _idem_save(conn, ctx, idem, "cert.request", out, body)
        return out


@api.get("/cert-requests")
def get_certs(scope: str = Query("mine", pattern="^(mine|todo)$"), ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    if scope == "mine":
        ctx.require("cert.request")
    else:
        ctx.require("cert.decide")
    with tx() as conn:
        return cert.list_for(conn, ctx.person_id or "", ctx.roles, scope)


@api.get("/cert-requests/{rid}")
def get_cert(rid: str, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("cert.read")
    with tx() as conn:
        req = row(conn, "SELECT * FROM cert_request WHERE id = CAST(:i AS uuid)", i=rid)
        if req is None:
            raise not_found()
        if not cert.can_read(conn, req, ctx.person_id or "", ctx.roles):
            raise ctx.deny("cert.read", {"request": rid})
        return cert.get(conn, rid)


@api.post("/cert-requests/{rid}/certify")
def post_certify(
    rid: str, ctx: Ctx = Depends(consented), idem: str | None = Header(None, alias="Idempotency-Key")
) -> dict[str, Any]:
    ctx.require("cert.decide", {"request": rid})
    try:
        with tx() as conn:
            prev = _idem(conn, ctx, idem, f"cert.certify:{rid}")
            if prev is not None:
                return prev
            out = cert.certify(conn, rid, ctx.person_id or "", ctx.roles)
            _idem_save(conn, ctx, idem, f"cert.certify:{rid}", out)
            return out
    except AppError as e:
        if e.status == 403:
            audit.write_denied("person", ctx.actor_id, "cert.certify", {"request": rid}, "person")
        raise


@api.post("/cert-requests/{rid}/return")
def post_return(rid: str, body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("cert.decide", {"request": rid})
    try:
        with tx() as conn:
            return cert.send_back(conn, rid, ctx.person_id or "", ctx.roles, str(body.get("reason") or ""))
    except AppError as e:
        if e.status == 403:
            audit.write_denied("person", ctx.actor_id, "cert.return", {"request": rid}, "person")
        raise


@api.post("/cert-requests/{rid}/withdraw")
def post_withdraw(rid: str, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("cert.request")
    with tx() as conn:
        return cert.withdraw(conn, rid, ctx.person_id or "")


# ===== 師匠、見取り図 =====


@api.get("/mentors/search")
def get_mentors(q: str = Query(..., max_length=200), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("mentor.search")
    with tx() as conn:
        return people.search_mentors(conn, q)


@api.get("/map")
def get_map(ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("map.read")
    with tx() as conn:
        return people.map_view(conn)


@api.get("/map/succession")
def get_succession(ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    """技術継承（技ごとに、あと何年で途絶えるか）。人数だけを返し、個人は出さない（決定 2026-11-18）。"""
    ctx.require("map.read")
    with tx() as conn:
        return people.succession_view(conn)


# ===== 戦いの定義の確認（AI-06 の人の確認） =====


@api.get("/battle-defs")
def get_battle_defs(
    status: str = Query("draft", pattern="^(draft|confirmed)$"), ctx: Ctx = Depends(consented)
) -> list[dict[str, Any]]:
    ctx.require("battle_def.draft")
    with tx() as conn:
        return rows(
            conn,
            "SELECT id, version, crystal_id, light, foe_name, status, created_kind FROM battle_def "
            "WHERE status = :s ORDER BY id, version",
            s=status,
        )


@api.post("/battle-defs/{bid}/{version}/confirm")
def post_battle_confirm(bid: str, version: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("battle_def.confirm", {"battle": bid, "version": version})
    with tx() as conn:
        d = row(
            conn,
            "SELECT b.status, c.field_id FROM battle_def b JOIN crystal c ON c.id = b.crystal_id "
            "WHERE b.id = :b AND b.version = :v FOR UPDATE OF b",
            b=bid,
            v=version,
        )
        if d is None:
            raise not_found()
        # 担: その分野の認定者だけが確かめられる
        if not scalar(
            conn,
            "SELECT 1 FROM certifier WHERE field_id = :f AND person_id = :p AND revoked_at IS NULL",
            f=d["field_id"],
            p=ctx.person_id,
        ):
            raise ctx.deny("battle_def.confirm", {"battle": bid})
        if d["status"] != "draft":
            raise AppError(409, "conflict", "下書きの定義だけを確かめられます。")
        if scalar(conn, "SELECT count(*) FROM battle_stance WHERE battle_id = :b AND battle_version = :v", b=bid, v=version) != 3:
            raise invalid("構えが3つそろっていません。")
        execute(
            conn,
            "UPDATE battle_def SET status = 'confirmed', confirmed_by = :p, confirmed_at = now() WHERE id = :b AND version = :v",
            p=ctx.person_id,
            b=bid,
            v=version,
        )
        audit.write(conn, "person", ctx.actor_id, "battle_def.confirm", {"battle": bid, "version": version})
    return {"ok": True}


# ===== 盤の更新 =====


@api.get("/board/changes")
def get_changes(ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    scopes: set[str] = set()
    for op in ("board_change.draft", "board_change.approve", "board.publish"):
        scopes |= scopes_for(op, ctx.roles)
    if not scopes:
        raise ctx.deny("board_change.read")
    with tx() as conn:
        out = []
        for v in board.versions(conn):
            if v["status"] != "published":
                out.append({**v, "items": board.change_items(conn, v["no"])})
        return out


@api.post("/board/changes")
def post_change(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board_change.draft")
    with tx() as conn:
        no = board.create_draft(conn, "person", ctx.actor_id, str(body.get("note") or ""))
        for it in as_list(body.get("items") or []):
            board.add_item(conn, no, "person", ctx.actor_id, it)
        return {"version": no}


@api.post("/board/changes/{no}/items")
def post_change_item(no: int, body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board_change.draft")
    with tx() as conn:
        return {"seq": board.add_item(conn, no, "person", ctx.actor_id, body)}


@api.post("/board/changes/{no}/submit")
def post_change_submit(no: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board_change.draft")
    with tx() as conn:
        board.request_approval(conn, no, ctx.actor_id)
    return {"ok": True}


@api.post("/board/versions/{no}/approve")
def post_approve(no: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board_change.approve", {"version": no})
    with tx() as conn:
        board.approve(conn, no, ctx.actor_id)
    return {"ok": True}


@api.post("/board/versions/{no}/return")
def post_version_return(no: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board_change.approve", {"version": no})
    with tx() as conn:
        board.send_back(conn, no, ctx.actor_id)
    return {"ok": True}


@api.post("/board/versions/{no}/publish")
def post_publish(no: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board.publish", {"version": no})
    with tx() as conn:
        board.publish(conn, no, ctx.actor_id)
    return {"ok": True, "version": no}


@api.post("/board/versions/{no}/rollback")
def post_rollback(no: int, ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("board.publish", {"rollback_to": no})
    with tx() as conn:
        return {"ok": True, "version": board.rollback(conn, no, ctx.actor_id)}


# ===== 管理 =====


@api.get("/admin/people")
def get_people(ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    ctx.require("admin.roles")
    with tx() as conn:
        return people.people(conn)


@api.put("/admin/roles")
def put_roles(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("admin.roles", {"person": body.get("person_id")})
    with tx() as conn:
        return {
            "roles": people.set_roles(
                conn,
                ctx.actor_id,
                str(body.get("person_id") or ""),
                as_str_list(body.get("add") or []),
                as_str_list(body.get("remove") or []),
            )
        }


@api.put("/admin/certifiers")
def put_certifiers(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("admin.roles", {"certifier": body.get("field_id") or body.get("learner_id")})
    with tx() as conn:
        people.set_certifier(conn, ctx.actor_id, body)
    return {"ok": True}


@api.get("/admin/audit")
def get_audit(
    actor: str | None = None,
    action: str | None = None,
    since: str | None = None,
    limit: int = Query(200, ge=1, le=500),
    ctx: Ctx = Depends(consented),
) -> dict[str, Any]:
    ctx.require("audit.read")
    with tx() as conn:
        return {
            "items": people.audit_list(conn, actor, action, since, limit),
            "chain_broken_at": scalar(conn, "SELECT audit_chain_broken()"),
        }


@api.get("/admin/dual-duty")
def get_dual_duty(days: int = Query(7, ge=1, le=90), ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    ctx.require("audit.read")
    with tx() as conn:
        return people.dual_duty(conn, days)


@api.get("/admin/ai-switches")
def get_ai_switches(ctx: Ctx = Depends(consented)) -> list[dict[str, Any]]:
    ctx.require("ai.switch")
    with tx() as conn:
        return people.ai_switches(conn)


@api.put("/admin/ai-switches")
def put_ai_switch(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("ai.switch", {"feature": body.get("feature")})
    with tx() as conn:
        people.set_ai_switch(conn, ctx.actor_id, str(body.get("feature") or ""), body.get("enabled"))  # type: ignore[arg-type]
    return {"ok": True}


@api.post("/reports")
def post_report(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(consented)) -> dict[str, Any]:
    ctx.require("report.create")
    with tx() as conn:
        return {"id": people.report(conn, ctx.person_id or "", body)}


# ===== エージェント（/api/v1/agent/…） =====

agent = APIRouter(prefix="/api/v1/agent")


@agent.get("/cert-requests")
def agent_cert_list(ctx: Ctx = Depends(agent_ctx)) -> list[dict[str, Any]]:
    ctx.require("cert.read")
    with tx("agent") as conn:
        return [
            {"id": str(r["id"]), "kind": r["kind"], "crystal_id": r["crystal_id"], "light": r["light"]}
            for r in rows(
                conn,
                "SELECT id, kind, crystal_id, light FROM cert_request WHERE status = 'submitted' ORDER BY created_at LIMIT 100",
            )
        ]


@agent.post("/cert-requests/{rid}/sheet")
def agent_sheet(rid: str, body: dict[str, Any] | None = Body(None), ctx: Ctx = Depends(agent_ctx)) -> dict[str, Any]:
    ctx.require("cert.sheet.write", {"request": rid})
    with tx("agent") as conn:
        sheet = (body or {}).get("sheet")
        return cert.write_sheet(
            conn, ctx.actor_id, rid, None if sheet is None else as_dict(sheet, "認定票の型を確かめてください。")
        )


@agent.post("/battle-defs")
def agent_battle_def(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(agent_ctx)) -> dict[str, Any]:
    ctx.require("battle_def.draft")
    from .loader import insert_battle_def

    with tx("agent") as conn:
        bid, ver = insert_battle_def(conn, body, status="draft", created_kind="agent")
        audit.write(conn, "agent", ctx.actor_id, "battle_def.draft", {"battle": bid, "version": ver})
    return {"id": bid, "version": ver, "status": "draft"}


@agent.post("/board/changes")
def agent_board_change(body: dict[str, Any] = Body(...), ctx: Ctx = Depends(agent_ctx)) -> dict[str, Any]:
    ctx.require("board_change.draft")
    with tx("agent") as conn:
        no = board.create_draft(conn, "agent", ctx.actor_id, str(body.get("note") or ""))
        for it in as_list(body.get("items") or []):
            board.add_item(conn, no, "agent", ctx.actor_id, it)
    return {"version": no, "status": "draft"}


@agent.get("/map")
def agent_map(ctx: Ctx = Depends(agent_ctx)) -> dict[str, Any]:
    ctx.require("map.read")
    with tx("agent") as conn:
        # 個人の行は渡さない。集計だけ（AI-09）。数える対象が少ないときは、人用と同じく出さない（SP-MP-06）
        items = rows(conn, "SELECT crystal_id, ex, lr, population FROM v_map_counts ORDER BY crystal_id")
        population = items[0]["population"] if items else 0
        if population < max(get_settings().map_min_people, 1):
            return {"available": False, "items": []}
        return {"available": True, "items": [{k: i[k] for k in ("crystal_id", "ex", "lr")} for i in items]}


def _agent_denied(op: str) -> Callable[..., dict[str, Any]]:
    def handler(ctx: Ctx = Depends(agent_ctx)) -> dict[str, Any]:
        ctx.require(op)
        raise forbidden("agent_forbidden")  # pragma: no cover（require が必ず拒否する）

    return handler


# エージェントの宛先には、人に残す操作（灯の確定、権限、同意、公開設定、削除）を用意しない。
# 呼ばれたら、表にない操作として拒否し、操作ログに残す（TC-04）
for _path, _op in (
    ("/cert-requests/{rid}/certify", "cert.decide"),
    ("/admin/roles", "admin.roles"),
    ("/me/consent", "consent.agree"),
    ("/me/mentor-profile", "mentor_profile.write"),
    ("/board/versions/{no}/publish", "board.publish"),
    ("/data/delete", "data.restore_delete"),
):
    agent.add_api_route(_path, _agent_denied(_op), methods=["POST", "PUT", "DELETE"])

app.include_router(api)
app.include_router(agent)


def _mount_web() -> None:
    """ビルドした画面（web/dist）を同じ入口から配信する（詳細設計書 2章 web）。MSCB_WEB_DIST があるときだけ。

    API と同じオリジンにすることで、CSP の default-src 'self' のまま動き、Access の Cookie もそのまま使える。
    """
    import os
    from pathlib import Path

    from fastapi.responses import FileResponse

    dist = os.environ.get("MSCB_WEB_DIST")
    if not dist or not (Path(dist) / "index.html").is_file():
        return
    root = Path(dist).resolve()

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web(path: str) -> FileResponse:
        if path.startswith(("api/", "healthz")):
            raise not_found()
        target = (root / path).resolve()
        # dist の外は読ませない。見つからない道は画面の入口（index.html）へ
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(root / "index.html")


_mount_web()
