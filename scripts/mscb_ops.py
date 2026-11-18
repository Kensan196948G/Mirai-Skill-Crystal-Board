"""運用の手作業（mscb_ops の接続で、人が実行する）。接続先は MSCB_DB_DSN_OPS。

uv run python scripts/mscb_ops.py bootstrap-admin --email a@example.com --name "名前"
uv run python scripts/mscb_ops.py load-rules
uv run python scripts/mscb_ops.py load-board --approver a@example.com
uv run python scripts/mscb_ops.py load-sections            # 本部（分野の所属）。seed-demo より先に
uv run python scripts/mscb_ops.py load-shared-skills       # 技を分野の所属に足して、別の本部にも共有する
uv run python scripts/mscb_ops.py load-battles            # 下書きとして登録。確認は専門者が画面/API で行う
uv run python scripts/mscb_ops.py add-agent --client-id <Access の Client ID>   # worker の業務エージェントを登録
uv run python scripts/mscb_ops.py grant-trial-owner --email <Access のメール> --name "名前"   # 試用環境の持ち主に役割を付ける
uv run python scripts/mscb_ops.py grant-access --email <Access のメール> --name "名前" \\
    --roles learner,supervisor,expert,exec --fields concrete,katawaku,kozo,kui,jiban \\
    --supervisee learner@mscb.example.invalid --supervisor <上司のメール>   # 人を登録し、役割・認定者・上司を付ける
uv run python scripts/mscb_ops.py seed-demo               # dev/test/preview だけ。架空の試験用データ
uv run python scripts/mscb_ops.py verify-audit            # 操作ログの hash のつながりを確かめる
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, create_engine

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from mscb import audit, loader  # noqa: E402
from mscb.db import execute, scalar  # noqa: E402
from mscb.errors import AppError  # noqa: E402


def data(rel: str) -> object:
    return json.loads((ROOT / "data" / rel).read_text(encoding="utf-8"))


def ops_conn():
    dsn = os.environ.get("MSCB_DB_DSN_OPS")
    if not dsn:
        raise SystemExit("MSCB_DB_DSN_OPS が設定されていません")
    eng = create_engine(dsn, connect_args={"options": "-c search_path=mscb -c timezone=Asia/Tokyo"})
    return eng.begin()


def person_id(conn: Connection, email: str) -> str:
    pid = scalar(conn, "SELECT id FROM person WHERE email = :e", e=email.lower())
    if pid is None:
        raise SystemExit(f"利用者が見つかりません: {email}")
    return str(pid)


def bootstrap_admin(conn: Connection, email: str, name: str, sub: str | None) -> None:
    if scalar(conn, "SELECT 1 FROM role_assignment WHERE role = 'admin' AND revoked_at IS NULL"):
        raise SystemExit("管理者がすでにいます。役割の付与は画面（管理）から行ってください。")
    pid = scalar(
        conn,
        "INSERT INTO person (email, display_name, access_sub) VALUES (:e, :n, :s) "
        "ON CONFLICT (email) DO UPDATE SET display_name = EXCLUDED.display_name RETURNING id",
        e=email.lower(),
        n=name,
        s=sub,
    )
    execute(conn, "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (:p, 'admin', :p)", p=pid)
    audit.write(conn, "system", "mscb_ops", "admin.bootstrap", {"person": str(pid)})
    print(f"admin ready: {pid}")


def seed_demo(conn: Connection) -> None:
    if os.environ.get("MSCB_ENV") not in ("dev", "test", "preview"):
        raise SystemExit("seed-demo は dev/test/preview だけで実行できます")
    d = data("demo/demo.json")
    assert isinstance(d, dict)
    if d["people"] and d["people"][0].get("section") and not scalar(conn, "SELECT 1 FROM section LIMIT 1"):
        raise SystemExit("先に load-sections を実行してください（本部がありません）")
    ids: dict[str, str] = {}
    for p in d["people"]:
        ids[p["key"]] = str(
            scalar(
                conn,
                "INSERT INTO person (email, display_name, dept, section_id, career_horizon_years) "
                "VALUES (:e, :n, :d, :s, :h) "
                "ON CONFLICT (email) DO UPDATE SET display_name = EXCLUDED.display_name, "
                "section_id = EXCLUDED.section_id, "
                "career_horizon_years = coalesce(EXCLUDED.career_horizon_years, person.career_horizon_years) "
                "RETURNING id",
                e=p["email"],
                n=p["display_name"],
                d=p["dept"],
                s=p.get("section"),
                # あと何年この仕事を続ける見込みか（本人の申告の初期値。0〜60）
                h=p.get("horizon_years"),
            )
        )
    admin = ids["m1"]
    for p in d["people"]:
        for r in p["roles"]:
            if not scalar(
                conn,
                "SELECT 1 FROM role_assignment WHERE person_id = :p AND role = :r AND revoked_at IS NULL",
                p=ids[p["key"]],
                r=r,
            ):
                execute(
                    conn,
                    "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (:p, :r, :a)",
                    p=ids[p["key"]],
                    r=r,
                    a=admin,
                )
        if p.get("mentor"):
            m = p["mentor"]
            execute(
                conn,
                "INSERT INTO mentor_profile (person_id, public, years, tags) VALUES (:p, :pub, :y, :t) "
                "ON CONFLICT (person_id) DO NOTHING",
                p=ids[p["key"]],
                pub=m["public"],
                y=m["years"],
                t=m["tags"],
            )
    for c in d["certifiers"]:
        if not scalar(
            conn,
            "SELECT 1 FROM certifier WHERE field_id = :f AND person_id = :p AND revoked_at IS NULL",
            f=c["field_id"],
            p=ids[c["person"]],
        ):
            execute(
                conn,
                "INSERT INTO certifier (field_id, person_id, granted_by) VALUES (:f, :p, :a)",
                f=c["field_id"],
                p=ids[c["person"]],
                a=admin,
            )
    for s in d["supervisors"]:
        if not scalar(
            conn,
            "SELECT 1 FROM supervisor WHERE learner_id = :l AND supervisor_id = :s AND revoked_at IS NULL",
            l=ids[s["learner"]],
            s=ids[s["supervisor"]],
        ):
            execute(
                conn,
                "INSERT INTO supervisor (learner_id, supervisor_id, granted_by) VALUES (:l, :s, :a)",
                l=ids[s["learner"]],
                s=ids[s["supervisor"]],
                a=admin,
            )
    board = data("board/board.json")
    assert isinstance(board, dict)
    seed_crystal = {c["seed_code"]: c["id"] for c in board["crystals"] if c.get("seed_code")}
    for s in d["seeds"]:
        sid = scalar(conn, "SELECT id FROM seed WHERE code = :c", c=s["code"])
        if sid is None:
            cid = seed_crystal[s["code"]]
            fid = scalar(conn, "SELECT field_id FROM crystal WHERE id = :c", c=cid)
            sid = scalar(
                conn,
                "INSERT INTO seed (code, owner_id, field_id, body, source_label, status, created_kind) "
                "VALUES (:c, :o, :f, :b, :src, :st, 'system') RETURNING id",
                c=s["code"],
                o=ids[s["owner"]],
                f=fid,
                b=s["body"],
                src=s["source_label"],
                st=s["status"],
            )
            execute(conn, "UPDATE crystal SET seed_id = :s WHERE id = :c", s=sid, c=cid)
    # はじめの登録（SP-LT-02）: 専門者がまとめて認め、灯の履歴には1件ずつ追記する
    learner = ids["learner"]
    for cid, lv in d["initial_lights"]["learner"].items():
        have = int(
            scalar(
                conn,
                "SELECT coalesce(max(light), 0) FROM light_record WHERE learner_id = :l AND crystal_id = :c",
                l=learner,
                c=cid,
            )
        )
        for light in range(have + 1, lv + 1):
            rid = scalar(
                conn,
                "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
                "VALUES (:l, :c, :g, 'initial', CAST(:e AS jsonb), :a) RETURNING id",
                l=learner,
                c=cid,
                g=light,
                e=json.dumps({"source": "demo"}),
                a=admin,
            )
            execute(conn, "UPDATE cert_request SET status = 'waiting' WHERE id = :r", r=rid)
            execute(
                conn,
                "INSERT INTO light_record (learner_id, crystal_id, light, kind, request_id, certified_by) "
                "VALUES (:l, :c, :g, 'initial', :r, :a)",
                l=learner,
                c=cid,
                g=light,
                r=rid,
                a=admin,
            )
            execute(
                conn,
                "UPDATE cert_request SET status = 'certified', decided_by = :a, decided_at = now() WHERE id = :r",
                a=admin,
                r=rid,
            )
    battles = data("battles/battles.json")
    assert isinstance(battles, list)
    for b in battles:
        if not scalar(conn, "SELECT 1 FROM battle_def WHERE id = :i", i=b["id"]):
            loader.insert_battle_def(conn, b, status="confirmed", created_kind="system", confirmed_by=admin)
    a = d["agent"]
    execute(
        conn,
        "INSERT INTO agent_account (name, access_client_id, operations) VALUES (:n, :c, :o) "
        "ON CONFLICT (name) DO UPDATE SET operations = EXCLUDED.operations",
        n=a["name"],
        c=a["client_id"],
        o=a["operations"],
    )
    for cid, v in d["map_dummy"].items():
        if scalar(conn, "SELECT 1 FROM crystal WHERE id = :c", c=cid):
            execute(
                conn,
                "INSERT INTO map_dummy (crystal_id, ex, lr) VALUES (:c, :e, :l) ON CONFLICT DO NOTHING",
                c=cid,
                e=v["ex"],
                l=v["lr"],
            )
    audit.write(conn, "system", "mscb_ops", "demo.seed", {"people": len(ids)})
    print(f"demo ready: people={len(ids)}")


def grant_trial_owner(conn: Connection, email: str, name: str, section: str | None = None) -> None:
    """試用環境（dev/test/preview）の持ち主に、上司・専門者・経営・WG・管理者の役割と、試験用の本人の上司・各分野の認定者を付ける。

    本人の役割は付けない（自分の申請は自分で認められないため、架空の若手「朝日 陽向」の申請で流れを試す）。
    """
    if os.environ.get("MSCB_ENV") not in ("dev", "test", "preview"):
        raise SystemExit("grant-trial-owner は dev/test/preview だけで実行できます")
    admin = scalar(conn, "SELECT id FROM person WHERE email = 'm1@mscb.example.invalid'")
    if admin is None:
        raise SystemExit("先に seed-demo を実行してください")
    if section and not scalar(conn, "SELECT 1 FROM section WHERE id = :s", s=section):
        raise SystemExit(f"本部を確かめてください: {section}")
    pid = str(
        scalar(
            conn,
            "INSERT INTO person (email, display_name, dept, section_id) VALUES (:e, :n, '試用環境の持ち主', :s) "
            "ON CONFLICT (email) DO UPDATE SET display_name = EXCLUDED.display_name, "
            "section_id = coalesce(EXCLUDED.section_id, person.section_id) RETURNING id",
            e=email.lower(),
            n=name,
            s=section,
        )
    )
    for r in ("supervisor", "expert", "exec", "admin"):
        q = "SELECT 1 FROM role_assignment WHERE person_id = :p AND role = :r AND revoked_at IS NULL"
        if not scalar(conn, q, p=pid, r=r):
            execute(conn, "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (:p, :r, :a)", p=pid, r=r, a=admin)
    for f in ("concrete", "katawaku", "kozo", "kui", "jiban"):
        if not scalar(conn, "SELECT 1 FROM certifier WHERE field_id = :f AND person_id = :p AND revoked_at IS NULL", f=f, p=pid):
            execute(conn, "INSERT INTO certifier (field_id, person_id, granted_by) VALUES (:f, :p, :a)", f=f, p=pid, a=admin)
    learner = scalar(conn, "SELECT id FROM person WHERE email = 'learner@mscb.example.invalid'")
    if learner and not scalar(
        conn, "SELECT 1 FROM supervisor WHERE learner_id = :l AND supervisor_id = :p AND revoked_at IS NULL", l=learner, p=pid
    ):
        ins = "INSERT INTO supervisor (learner_id, supervisor_id, granted_by) VALUES (:l, :p, :a)"
        execute(conn, ins, l=learner, p=pid, a=admin)
    audit.write(conn, "system", "mscb_ops", "trial.owner", {"person": pid})
    print("trial owner ready: roles=supervisor,expert,exec,admin certifier=5 fields")


ACCESS_ROLES = ("learner", "supervisor", "expert", "exec", "admin")


def _split(v: str) -> list[str]:
    return [x.strip() for x in v.split(",") if x.strip()]


def grant_access(
    conn: Connection,
    *,
    email: str,
    name: str,
    dept: str | None,
    roles: list[str],
    fields: list[str],
    supervisees: list[str],
    supervisor: str | None,
    granted_by: str,
    section: str | None = None,
) -> dict[str, Any]:
    """利用者を登録し、役割・認定者（分野）・上司の紐付けを付ける（dev/test/preview だけ）。

    役割だけでは、認定の儀も上司の確認も動かない。担当（分野の認定者・上司）まで付けて、はじめて画面に仕事が出る。
    同じ役割・分野・紐付けは足さないので、何度実行しても増えない（付け足したいときだけ使う）。
    """
    if os.environ.get("MSCB_ENV") not in ("dev", "test", "preview"):
        raise SystemExit("grant-access は dev/test/preview だけで実行できます")
    unknown = sorted({r for r in roles if r not in ACCESS_ROLES})
    if unknown:
        raise SystemExit(f"役割を確かめてください: {','.join(unknown)}")
    missing = sorted({f for f in fields if not scalar(conn, "SELECT 1 FROM field WHERE id = :f", f=f)})
    if missing:
        raise SystemExit(f"分野を確かめてください: {','.join(missing)}")
    if section and not scalar(conn, "SELECT 1 FROM section WHERE id = :s", s=section):
        raise SystemExit(f"本部を確かめてください: {section}")
    gb = scalar(conn, "SELECT id FROM person WHERE email = :e", e=granted_by.lower())
    if gb is None:
        raise SystemExit(f"付与する人が見つかりません（先に管理者を作ってください）: {granted_by}")
    addr = email.strip().lower()
    if addr.count("@") != 1 or not addr.split("@")[1]:
        raise SystemExit(f"メールアドレスを確かめてください: {email}")
    pid = str(
        scalar(
            conn,
            "INSERT INTO person (email, display_name, dept, section_id) VALUES (:e, :n, :d, :s) "
            "ON CONFLICT (email) DO UPDATE SET display_name = EXCLUDED.display_name, "
            "dept = coalesce(EXCLUDED.dept, person.dept), "
            "section_id = coalesce(EXCLUDED.section_id, person.section_id) RETURNING id",
            e=addr,
            n=name,
            d=dept,
            s=section,
        )
    )
    added: dict[str, list[str]] = {"roles": [], "fields": [], "supervisees": [], "supervisors": []}
    for r in roles:
        if not scalar(
            conn, "SELECT 1 FROM role_assignment WHERE person_id = :p AND role = :r AND revoked_at IS NULL", p=pid, r=r
        ):
            execute(
                conn,
                "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (:p, :r, :g)",
                p=pid,
                r=r,
                g=gb,
            )
            added["roles"].append(r)
    for f in fields:
        if not scalar(conn, "SELECT 1 FROM certifier WHERE field_id = :f AND person_id = :p AND revoked_at IS NULL", f=f, p=pid):
            execute(
                conn,
                "INSERT INTO certifier (field_id, person_id, granted_by) VALUES (:f, :p, :g)",
                f=f,
                p=pid,
                g=gb,
            )
            added["fields"].append(f)
    for who in supervisees:
        lid = scalar(conn, "SELECT id FROM person WHERE email = :e", e=who.strip().lower())
        if lid is None:
            raise SystemExit(f"上司として確かめる人が見つかりません: {who}")
        if str(lid) == pid:
            raise SystemExit("本人を自分の上司にはできません。")
        if not scalar(
            conn,
            "SELECT 1 FROM supervisor WHERE learner_id = :l AND supervisor_id = :p AND revoked_at IS NULL",
            l=str(lid),
            p=pid,
        ):
            execute(
                conn,
                "INSERT INTO supervisor (learner_id, supervisor_id, granted_by) VALUES (:l, :p, :g)",
                l=str(lid),
                p=pid,
                g=gb,
            )
            added["supervisees"].append(who.strip().lower())
    if supervisor:
        sid = scalar(conn, "SELECT id FROM person WHERE email = :e", e=supervisor.strip().lower())
        if sid is None:
            raise SystemExit(f"上司が見つかりません: {supervisor}")
        if str(sid) == pid:
            raise SystemExit("本人を自分の上司にはできません。")
        if not scalar(
            conn,
            "SELECT 1 FROM supervisor WHERE learner_id = :l AND supervisor_id = :s AND revoked_at IS NULL",
            l=pid,
            s=str(sid),
        ):
            execute(
                conn,
                "INSERT INTO supervisor (learner_id, supervisor_id, granted_by) VALUES (:l, :s, :g)",
                l=pid,
                s=str(sid),
                g=gb,
            )
            added["supervisors"].append(supervisor.strip().lower())
    audit.write(conn, "person", str(gb), "admin.access", {"person": pid, "roles": roles, "fields": fields})
    return {"person": pid, "email": addr, "added": added}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bootstrap-admin")
    b.add_argument("--email", required=True)
    b.add_argument("--name", required=True)
    b.add_argument("--sub")
    sub.add_parser("load-rules")
    lb = sub.add_parser("load-board")
    lb.add_argument("--approver", required=True)
    sub.add_parser("load-battles")
    ag = sub.add_parser("add-agent")
    ag.add_argument("--name", default="mscb-worker")
    ag.add_argument("--client-id", required=True)
    tg = sub.add_parser("grant-trial-owner")
    tg.add_argument("--email", required=True)
    tg.add_argument("--name", required=True)
    tg.add_argument("--section", help="所属本部（例: seko）。省略すると変えない")
    ga = sub.add_parser("grant-access")
    ga.add_argument("--email", required=True)
    ga.add_argument("--name", required=True)
    ga.add_argument("--dept")
    ga.add_argument("--roles", default="learner,supervisor,expert,exec")
    ga.add_argument("--fields", default="")
    ga.add_argument("--supervisee", action="append", default=[])
    ga.add_argument("--supervisor")
    ga.add_argument("--section", help="所属本部（例: seko）。省略すると変えない")
    ga.add_argument("--granted-by", default="m1@mscb.example.invalid")
    sub.add_parser("load-sections")
    sub.add_parser("load-stage-pilot")
    sub.add_parser("load-shared-skills")
    sub.add_parser("seed-demo")
    sub.add_parser("verify-audit")
    a = ap.parse_args()
    with ops_conn() as conn:
        if a.cmd == "bootstrap-admin":
            bootstrap_admin(conn, a.email, a.name, a.sub)
        elif a.cmd == "load-rules":
            rs, wr, cs = data("rules/rule_set.json"), data("rules/wish_rules.json"), data("rules/consent_v1.json")
            loader.load_rules(conn, rs, wr, cs)  # type: ignore[arg-type]
            print("rules loaded")
        elif a.cmd == "load-board":
            no = loader.load_board(conn, data("board/board.json"), person_id(conn, a.approver))  # type: ignore[arg-type]
            print(f"board loaded: version={no}" if no else "board already loaded")
        elif a.cmd == "load-sections":
            n = loader.load_sections(conn, data("board/sections.json"))  # type: ignore[arg-type]
            print(f"sections loaded: {n}")
        elif a.cmd == "load-stage-pilot":
            no = loader.load_stage_pilot(conn, data("board/stages_pilot.json"))  # type: ignore[arg-type]
            print(f"stage pilot loaded: version={no}" if no else "stage pilot already drafted")
        elif a.cmd == "load-shared-skills":
            # 存在しない結晶・本部があれば、1件も入れずに非 0 で止める（番号の打ち間違いを読み飛ばさない）
            try:
                n = loader.load_shared_skills(conn, data("board/shared_skills.json"))  # type: ignore[arg-type]
            except AppError as e:
                raise SystemExit(e.message) from e
            print(f"shared skills loaded: {n}")
        elif a.cmd == "load-battles":
            for bd in data("battles/battles.json"):  # type: ignore[attr-defined]
                if not scalar(conn, "SELECT 1 FROM battle_def WHERE id = :i", i=bd["id"]):
                    loader.insert_battle_def(conn, bd, status="draft", created_kind="system")
            print("battles loaded as draft")
        elif a.cmd == "add-agent":
            demo = data("demo/demo.json")
            assert isinstance(demo, dict)
            # 実行してよい操作は、業務エージェントの範囲（人に残す操作は、足しても policy.HUMAN_ONLY が止める）
            execute(
                conn,
                "INSERT INTO agent_account (name, access_client_id, operations) VALUES (:n, :c, :o) "
                "ON CONFLICT (name) DO UPDATE SET access_client_id = EXCLUDED.access_client_id, operations = EXCLUDED.operations",
                n=a.name,
                c=a.client_id,
                o=demo["agent"]["operations"],
            )
            audit.write(conn, "system", "mscb_ops", "agent.register", {"name": a.name})
            print(f"agent ready: {a.name}")
        elif a.cmd == "grant-trial-owner":
            grant_trial_owner(conn, a.email, a.name, section=a.section)
        elif a.cmd == "grant-access":
            res = grant_access(
                conn,
                email=a.email,
                name=a.name,
                dept=a.dept,
                roles=_split(a.roles),
                fields=_split(a.fields),
                supervisees=a.supervisee,
                supervisor=a.supervisor,
                section=a.section,
                granted_by=a.granted_by,
            )
            done = res["added"]
            print(
                f"access ready: {res['email']} "
                f"roles+={','.join(done['roles']) or '-'} "
                f"fields+={','.join(done['fields']) or '-'} "
                f"supervisees+={','.join(done['supervisees']) or '-'} "
                f"supervisors+={','.join(done['supervisors']) or '-'}"
            )
        elif a.cmd == "seed-demo":
            seed_demo(conn)
        elif a.cmd == "verify-audit":
            broken = scalar(conn, "SELECT audit_chain_broken()")
            n = scalar(conn, "SELECT count(*) FROM audit_log")
            print(f"audit rows={n} broken_at={broken}")
            if broken is not None:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
