"""データベースの権限と引き金（SEC-05、SEC-06、TC-05〜TC-08）。アプリと同じ接続の役（mscb_person / mscb_agent）で確かめる。"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .conftest import person_id, q, raw_engine


def _fails(kind: str, sql: str, **params: Any) -> str:
    eng = raw_engine(kind)
    try:
        with pytest.raises(DBAPIError) as ei, eng.begin() as conn:
            conn.execute(text(sql), params)
        return str(getattr(ei.value.orig, "sqlstate", ""))
    finally:
        eng.dispose()


def _a_request(app_env: None) -> dict[str, Any]:
    return q("ops", "SELECT id, learner_id, crystal_id FROM cert_request ORDER BY created_at LIMIT 1")[0]


def test_roles_are_not_superusers(app_env: None) -> None:
    for kind, role in (("person", "mscb_person"), ("agent", "mscb_agent")):
        r = q(kind, "SELECT current_user AS u, rolsuper FROM pg_roles WHERE rolname = current_user")[0]
        assert r["u"] == role and r["rolsuper"] is False


def test_tc05_agent_cannot_write_light_record(app_env: None) -> None:
    req = _a_request(app_env)
    code = _fails(
        "agent",
        "INSERT INTO light_record (learner_id, crystal_id, light, kind, request_id, certified_by) "
        "VALUES (:l, 'kozo-9', 1, 'initial', :r, :l)",
        l=req["learner_id"],
        r=req["id"],
    )
    assert code == "42501"


@pytest.mark.parametrize("table", ["role_assignment", "consent", "person", "mentor_profile", "certifier", "supervisor"])
def test_agent_cannot_write_human_tables(app_env: None, table: str) -> None:
    sql = {
        "role_assignment": "INSERT INTO role_assignment (person_id, role, granted_by) VALUES (:p, 'admin', :p)",
        "consent": "INSERT INTO consent (person_id, text_version) VALUES (:p, 1)",
        "person": "UPDATE person SET status = 'left' WHERE id = :p",
        "mentor_profile": "UPDATE mentor_profile SET public = false WHERE person_id = :p",
        "certifier": "INSERT INTO certifier (field_id, person_id, granted_by) VALUES ('kozo', :p, :p)",
        "supervisor": "UPDATE supervisor SET revoked_at = now() WHERE supervisor_id = :p",
    }[table]
    assert _fails("agent", sql, p=person_id("m1")) == "42501"


@pytest.mark.parametrize("kind", ["person", "agent"])
def test_app_roles_cannot_delete(app_env: None, kind: str) -> None:
    for table in ("cert_request", "battle_run", "person", "crystal"):
        assert _fails(kind, f"DELETE FROM {table} WHERE false") == "42501"


@pytest.mark.parametrize("kind", ["person", "ops"])
def test_tc06_light_record_and_audit_log_are_append_only(app_env: None, kind: str) -> None:
    # 持ち主（mscb_ops）でも、引き金が書き換えと削除を拒否する
    assert _fails(kind, "UPDATE light_record SET light = light WHERE true") == "42501"
    assert _fails(kind, "DELETE FROM light_record WHERE true") == "42501"
    assert _fails(kind, "UPDATE audit_log SET result = 'ok' WHERE true") == "42501"
    assert _fails(kind, "DELETE FROM audit_log WHERE true") == "42501"


def test_tc06_truncate_is_rejected_for_owner(app_env: None) -> None:
    assert _fails("ops", "TRUNCATE light_record CASCADE") == "42501"


def test_tc07_self_certify_rejected_by_db(app_env: None) -> None:
    learner = person_id("learner")
    code = _fails(
        "person",
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by, "
        "decided_by) VALUES (:l, 'kozo-9', 1, 'initial', '{}', :l, :l)",
        l=learner,
    )
    assert code == "23514"


def test_tc08_light_must_be_in_order(app_env: None) -> None:
    learner, m1 = person_id("learner"), person_id("m1")
    eng = raw_engine("person")
    try:
        with pytest.raises(DBAPIError) as ei, eng.begin() as conn:
            rid = conn.execute(
                text(
                    "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
                    "VALUES (:l, 'kozo-9', 2, 'initial', '{}', :m) RETURNING id"
                ),
                {"l": learner, "m": m1},
            ).scalar()
            conn.execute(text("UPDATE cert_request SET status = 'waiting' WHERE id = :r"), {"r": rid})
            conn.execute(
                text(
                    "INSERT INTO light_record (learner_id, crystal_id, light, kind, request_id, certified_by) "
                    "VALUES (:l, 'kozo-9', 2, 'initial', :r, :m)"
                ),
                {"l": learner, "r": rid, "m": m1},
            )
        assert "needs light 1" in str(ei.value)
    finally:
        eng.dispose()


def test_certified_requires_light_record_in_same_tx(app_env: None) -> None:
    learner, m1 = person_id("learner"), person_id("m1")
    eng = raw_engine("person")
    try:
        with pytest.raises(DBAPIError) as ei, eng.begin() as conn:
            rid = conn.execute(
                text(
                    "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
                    "VALUES (:l, 'kozo-8', 1, 'initial', '{}', :m) RETURNING id"
                ),
                {"l": learner, "m": m1},
            ).scalar()
            conn.execute(text("UPDATE cert_request SET status = 'waiting' WHERE id = :r"), {"r": rid})
            conn.execute(text("UPDATE cert_request SET status = 'certified', decided_by = :m WHERE id = :r"), {"r": rid, "m": m1})
        assert "needs light_record" in str(ei.value)
    finally:
        eng.dispose()


def test_agent_may_only_move_submitted_to_waiting(app_env: None) -> None:
    learner, m1 = person_id("learner"), person_id("m1")
    rid = q(
        "person",
        "INSERT INTO cert_request (learner_id, crystal_id, light, kind, evidence, created_by) "
        "VALUES (:l, 'kozo-7', 1, 'initial', '{}', :m) RETURNING id",
        l=learner,
        m=m1,
    )[0]["id"]
    assert _fails("agent", "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=rid) == "42501"
    q("agent", "UPDATE cert_request SET status = 'waiting', sheet = '{}' WHERE id = :r", r=rid)
    assert _fails("agent", "UPDATE cert_request SET status = 'certified' WHERE id = :r", r=rid) == "42501"
    assert _fails("agent", "UPDATE cert_request SET status = 'returned', return_reason = 'x' WHERE id = :r", r=rid) == "42501"
    # 列の権限: 申請の中身や担当は変えられない
    assert _fails("agent", "UPDATE cert_request SET decided_by = :m WHERE id = :r", r=rid, m=m1) == "42501"
    q("person", "UPDATE cert_request SET status = 'withdrawn' WHERE id = :r", r=rid)


def test_agent_can_only_insert_drafts(app_env: None) -> None:
    sql = (
        "INSERT INTO battle_def (id, version, crystal_id, light, foe_name, art, intro, hp, tech_ids, status, confirmed_by) "
        "VALUES ('x1', 1, 'kozo-0', 1, 'f', 'shade', 'i', 10, ARRAY['kozo-0','kozo-1','kozo-2','kozo-3','kozo-4','kozo-5'], "
        "'confirmed', :m)"
    )
    assert _fails("agent", sql, m=person_id("m1")) == "42501"
    assert _fails("agent", "INSERT INTO board_version (no, status, note, created_by) VALUES (99, 'pending', 'x', 'a')") == "42501"
    assert (
        _fails(
            "agent",
            "INSERT INTO seed (owner_id, field_id, body, source_label, status) VALUES (:m, 'kozo', 'b', 's', 'crystal')",
            m=person_id("m1"),
        )
        == "42501"
    )


def test_audit_chain_is_intact_and_hashes_recompute(app_env: None) -> None:
    assert q("person", "SELECT audit_chain_broken() AS b")[0]["b"] is None
    assert q("agent", "SELECT audit_chain_broken() AS b")[0]["b"] is None
    rows = q("ops", "SELECT chain_seq, prev_hash, hash FROM audit_log ORDER BY chain_seq")
    assert len(rows) >= 3 and [r["chain_seq"] for r in rows] == list(range(1, len(rows) + 1))
    for prev, cur in zip(rows, rows[1:], strict=False):
        assert cur["prev_hash"] == prev["hash"]


def test_audit_chain_survives_concurrent_writers(app_env: None) -> None:
    """tx A が2行を書く間に tx B が書いても、つながりが切れない（レビュー H-1 の再現）。"""
    import threading
    import time

    ins = "INSERT INTO audit_log (actor_kind, actor_id, action, target, result, hash) VALUES ('system', :a, 't', '{}', 'ok', '')"
    ea, eb = raw_engine("person"), raw_engine("person")
    errors: list[BaseException] = []
    try:
        ca = ea.connect()
        ta = ca.begin()
        ca.execute(text(ins), {"a": "A1"})  # A がロックを取る（commit まで持つ）

        def writer_b() -> None:
            try:
                with eb.begin() as cb:
                    cb.execute(text(ins), {"a": "B1"})  # id は先に採番され、ロックを待つ
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        th = threading.Thread(target=writer_b)
        th.start()
        time.sleep(0.5)
        ca.execute(text(ins), {"a": "A2"})
        ta.commit()
        ca.close()
        th.join(10)
        assert not errors and not th.is_alive()
    finally:
        ea.dispose()
        eb.dispose()
    order = [r["actor_id"] for r in q("ops", "SELECT actor_id FROM audit_log WHERE action = 't' ORDER BY chain_seq")]
    assert order == ["A1", "A2", "B1"]
    assert q("person", "SELECT audit_chain_broken() AS b")[0]["b"] is None


def test_agent_cannot_log_as_person(app_env: None) -> None:
    q(
        "agent",
        "INSERT INTO audit_log (actor_kind, actor_id, action, target, result, hash) "
        "VALUES ('person', :p, 'cert.certify', '{}', 'ok', '')",
        p=person_id("m1"),
    )
    r = q(
        "ops",
        "SELECT actor_kind FROM audit_log WHERE action = 'cert.certify' AND actor_id = :p ORDER BY chain_seq DESC LIMIT 1",
        p=person_id("m1"),
    )
    assert r == [{"actor_kind": "agent"}]


def test_agent_reads_map_only_as_aggregate(app_env: None) -> None:
    assert _fails("agent", "SELECT * FROM person LIMIT 1") == "42501"
    assert _fails("agent", "SELECT * FROM audit_log LIMIT 1") == "42501"
    assert q("agent", "SELECT count(*) AS n FROM v_map_counts")[0]["n"] > 0


def test_crystal_section_is_readable_master_data(app_env: None) -> None:
    """技の所属本部はマスタ（分野の所属と同じ）。人もエージェントも読めるが、書けるのは運用の役だけ。"""
    shared = q("agent", "SELECT crystal_id, section_id FROM crystal_section")
    assert len(shared) >= 4 and {"crystal_id": "kotei-1", "section_id": "kanri"} in shared
    assert q("person", "SELECT count(*) AS n FROM crystal_section")[0]["n"] == len(shared)
    for kind in ("person", "agent"):
        assert _fails(kind, "INSERT INTO crystal_section (crystal_id, section_id) VALUES ('kotei-1', 'eigyo')") == "42501"
