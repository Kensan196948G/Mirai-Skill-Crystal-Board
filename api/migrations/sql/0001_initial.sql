-- MSCB 初期スキーマ（詳細設計書 MSCB-DD-001 6章）
-- 実行するロール: mscb_ops（スキーマの持ち主）。接続の役 mscb_person / mscb_agent / mscb_audit は事前に作成しておく
-- （scripts/db_bootstrap.sh）。アプリの役には DELETE を与えない。
CREATE SCHEMA IF NOT EXISTS mscb;
SET search_path = mscb, public;

-- ===== 人、エージェント、役割 =====
CREATE TABLE person (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  access_sub text UNIQUE,
  email text NOT NULL UNIQUE,
  display_name text NOT NULL,
  dept text,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','left')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE agent_account (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  access_client_id text NOT NULL UNIQUE,
  operations text[] NOT NULL,
  enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE role_assignment (
  person_id uuid NOT NULL REFERENCES person(id),
  role text NOT NULL CHECK (role IN ('learner','supervisor','expert','exec','admin')),
  granted_by uuid NOT NULL REFERENCES person(id),
  granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  revoked_at timestamptz,
  PRIMARY KEY (person_id, role, granted_at)
);
CREATE TABLE consent_text (
  version int PRIMARY KEY,
  body jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE consent (
  person_id uuid NOT NULL REFERENCES person(id),
  text_version int NOT NULL REFERENCES consent_text(version),
  agreed_at timestamptz NOT NULL DEFAULT now(),
  withdrawn_at timestamptz,
  PRIMARY KEY (person_id, text_version)
);
CREATE TABLE self_profile (
  person_id uuid PRIMARY KEY REFERENCES person(id),
  major text CHECK (char_length(major) <= 100),
  sites int CHECK (sites BETWEEN 0 AND 1000),
  years int CHECK (years BETWEEN 0 AND 80),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE user_settings (
  person_id uuid PRIMARY KEY REFERENCES person(id),
  sound boolean NOT NULL DEFAULT true,
  reduce_motion boolean NOT NULL DEFAULT false,
  use_focus boolean NOT NULL DEFAULT true,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE mentor_profile (
  person_id uuid PRIMARY KEY REFERENCES person(id),
  public boolean NOT NULL DEFAULT false,
  years int CHECK (years BETWEEN 0 AND 80),
  tags text[] NOT NULL DEFAULT '{}' CHECK (cardinality(tags) <= 30),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- ===== 盤 =====
CREATE TABLE board_version (
  no int PRIMARY KEY CHECK (no > 0),
  status text NOT NULL CHECK (status IN ('draft','pending','approved','published')),
  note text NOT NULL,
  created_kind text NOT NULL DEFAULT 'person' CHECK (created_kind IN ('person','agent','system')),
  created_by text NOT NULL,
  rollback_of int REFERENCES board_version(no),
  approved_by uuid REFERENCES person(id),
  approved_at timestamptz,
  published_by uuid REFERENCES person(id),
  published_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'published' OR (approved_by IS NOT NULL AND published_by IS NOT NULL)),
  CHECK (status NOT IN ('approved','published') OR approved_by IS NOT NULL)
);
CREATE TABLE area (
  id text PRIMARY KEY,
  name text NOT NULL,
  alias text NOT NULL,
  color text NOT NULL CHECK (color ~ '^#[0-9a-fA-F]{6}$'),
  center_deg int NOT NULL,
  born_version int NOT NULL
);
CREATE TABLE field (
  id text PRIMARY KEY,
  area_id text NOT NULL REFERENCES area(id),
  name text NOT NULL,
  sort int NOT NULL
);
CREATE TABLE seed (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text UNIQUE,
  owner_id uuid NOT NULL REFERENCES person(id),
  field_id text NOT NULL REFERENCES field(id),
  body text NOT NULL CHECK (char_length(body) <= 200),
  source_label text NOT NULL,
  status text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting','bear','decline','crystal')),
  created_kind text NOT NULL DEFAULT 'agent' CHECK (created_kind IN ('person','agent','system')),
  decided_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE crystal (
  id text PRIMARY KEY CHECK (id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  field_id text NOT NULL REFERENCES field(id),
  sort int NOT NULL,
  name text NOT NULL,
  learn text NOT NULL DEFAULT '',
  origin text NOT NULL DEFAULT 'normal' CHECK (origin IN ('normal','era','tacit')),
  deep boolean NOT NULL DEFAULT false,
  seed_id uuid REFERENCES seed(id),
  born_version int NOT NULL,
  UNIQUE (field_id, deep, sort)
);
-- 版ごとの盤の中身（スナップショット）。前の版に戻すときは、古い版の行を写した新しい版をつくる（SP-BD-03）
CREATE TABLE board_version_area (
  version_no int NOT NULL REFERENCES board_version(no),
  area_id text NOT NULL REFERENCES area(id),
  PRIMARY KEY (version_no, area_id)
);
CREATE TABLE board_version_item (
  version_no int NOT NULL REFERENCES board_version(no),
  crystal_id text NOT NULL REFERENCES crystal(id),
  state text NOT NULL CHECK (state IN ('normal','fading','dormant')),
  PRIMARY KEY (version_no, crystal_id)
);
-- 盤の更新案の項目（SP-ER）。add の crystal_id は新しく生まれる結晶の番号
CREATE TABLE board_change_item (
  version_no int NOT NULL REFERENCES board_version(no),
  seq int NOT NULL,
  kind text NOT NULL CHECK (kind IN ('add','fade','gone','edit','area')),
  target text NOT NULL,
  payload jsonb NOT NULL DEFAULT '{}',
  reason text NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 400),
  created_kind text NOT NULL CHECK (created_kind IN ('person','agent','system')),
  created_by text NOT NULL,
  PRIMARY KEY (version_no, seq)
);

-- ===== 認定者と上司 =====
CREATE TABLE certifier (
  field_id text NOT NULL REFERENCES field(id),
  person_id uuid NOT NULL REFERENCES person(id),
  granted_by uuid NOT NULL REFERENCES person(id),
  granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  revoked_at timestamptz,
  PRIMARY KEY (field_id, person_id, granted_at)
);
CREATE TABLE supervisor (
  learner_id uuid NOT NULL REFERENCES person(id),
  supervisor_id uuid NOT NULL REFERENCES person(id),
  granted_by uuid NOT NULL REFERENCES person(id),
  granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  revoked_at timestamptz,
  PRIMARY KEY (learner_id, supervisor_id, granted_at),
  CHECK (learner_id <> supervisor_id)
);

-- ===== 認定と灯 =====
CREATE TABLE cert_request (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  learner_id uuid NOT NULL REFERENCES person(id),
  crystal_id text NOT NULL REFERENCES crystal(id),
  light smallint NOT NULL CHECK (light BETWEEN 1 AND 4),
  kind text NOT NULL CHECK (kind IN ('battle','practice','teaching','initial')),
  evidence jsonb NOT NULL,
  status text NOT NULL DEFAULT 'submitted'
    CHECK (status IN ('submitted','waiting','certified','returned','withdrawn')),
  sheet jsonb,
  decided_by uuid REFERENCES person(id),
  decided_at timestamptz,
  return_reason text,
  stale_marked_at timestamptz,
  created_by uuid NOT NULL REFERENCES person(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (decided_by IS NULL OR decided_by <> learner_id),
  CHECK (status <> 'returned' OR (return_reason IS NOT NULL AND char_length(return_reason) > 0)),
  CHECK (status NOT IN ('certified','returned') OR decided_by IS NOT NULL),
  CHECK ((kind = 'battle' AND light IN (1, 3)) OR (kind = 'practice' AND light = 2)
         OR (kind = 'teaching' AND light = 4) OR kind = 'initial')
);
CREATE UNIQUE INDEX cert_request_open_uq ON cert_request (learner_id, crystal_id, light)
  WHERE status IN ('submitted','waiting');
CREATE INDEX cert_request_status_ix ON cert_request (status, created_at);
CREATE TABLE light_record (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  learner_id uuid NOT NULL REFERENCES person(id),
  crystal_id text NOT NULL REFERENCES crystal(id),
  light smallint NOT NULL CHECK (light BETWEEN 1 AND 4),
  kind text NOT NULL CHECK (kind IN ('battle','practice','teaching','initial')),
  request_id uuid NOT NULL REFERENCES cert_request(id),
  certified_by uuid NOT NULL REFERENCES person(id),
  certified_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (learner_id, crystal_id, light),
  UNIQUE (request_id),
  CHECK (certified_by <> learner_id)
);

-- ===== 戦い =====
CREATE TABLE battle_def (
  id text NOT NULL,
  version int NOT NULL,
  crystal_id text NOT NULL REFERENCES crystal(id),
  light smallint NOT NULL CHECK (light IN (1, 3)),
  foe_name text NOT NULL,
  art text NOT NULL,
  intro text NOT NULL,
  hp int NOT NULL CHECK (hp > 0),
  tech_ids text[] NOT NULL CHECK (cardinality(tech_ids) = 6),
  ally_label text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','confirmed','retired')),
  created_kind text NOT NULL DEFAULT 'person' CHECK (created_kind IN ('person','agent','system')),
  confirmed_by uuid REFERENCES person(id),
  confirmed_at timestamptz,
  PRIMARY KEY (id, version),
  CHECK (status = 'draft' OR confirmed_by IS NOT NULL)
);
CREATE TABLE battle_stance (
  battle_id text NOT NULL,
  battle_version int NOT NULL,
  no smallint NOT NULL CHECK (no BETWEEN 0 AND 2),
  name text NOT NULL,
  omen text NOT NULL,
  weak_ids text[] NOT NULL CHECK (cardinality(weak_ids) BETWEEN 1 AND 3),
  damage int NOT NULL CHECK (damage > 0),
  why text NOT NULL,
  PRIMARY KEY (battle_id, battle_version, no),
  FOREIGN KEY (battle_id, battle_version) REFERENCES battle_def (id, version)
);
CREATE TABLE battle_run (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  learner_id uuid NOT NULL REFERENCES person(id),
  battle_id text NOT NULL,
  battle_version int NOT NULL,
  no_focus boolean NOT NULL DEFAULT false,
  state jsonb NOT NULL,
  status text NOT NULL DEFAULT 'playing' CHECK (status IN ('playing','won','lost','fled')),
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  FOREIGN KEY (battle_id, battle_version) REFERENCES battle_def (id, version)
);
CREATE INDEX battle_run_learner_ix ON battle_run (learner_id, battle_id, status);
CREATE TABLE battle_turn (
  run_id uuid NOT NULL REFERENCES battle_run(id),
  seq int NOT NULL,
  turn_no int NOT NULL,
  stance_no smallint NOT NULL,
  action text NOT NULL CHECK (action IN ('tech','guard','ally','book')),
  tech_id text,
  stop_pos numeric(4,3) CHECK (stop_pos BETWEEN 0 AND 1),
  focus numeric(3,2),
  matched boolean NOT NULL DEFAULT false,
  dealt int NOT NULL DEFAULT 0,
  taken int NOT NULL DEFAULT 0,
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (run_id, seq)
);

-- ===== こうなりたい =====
CREATE TABLE wish_rule (
  id text PRIMARY KEY,
  sort int NOT NULL,
  keywords text[] NOT NULL CHECK (cardinality(keywords) > 0),
  title text NOT NULL,
  steps jsonb NOT NULL
);
CREATE TABLE wish_route (
  person_id uuid PRIMARY KEY REFERENCES person(id),
  input text NOT NULL CHECK (char_length(input) <= 200),
  result jsonb,
  method text NOT NULL CHECK (method IN ('ai','rule')),
  cleared_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- ===== 設定値、AI、誤りの報告 =====
CREATE TABLE rule_set (
  key text PRIMARY KEY,
  value jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ai_switch (
  feature text PRIMARY KEY CHECK (feature IN ('all','wish','advice','cert_sheet','battle_draft','criteria_draft')),
  enabled boolean NOT NULL DEFAULT true,
  updated_by uuid REFERENCES person(id),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ai_call (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  feature text NOT NULL,
  requester_kind text NOT NULL CHECK (requester_kind IN ('person','agent','system')),
  requester_ref text NOT NULL,
  input_hash char(64) NOT NULL,
  input_summary text NOT NULL,
  provider text NOT NULL,
  result text NOT NULL CHECK (result IN ('ok','fallback','blocked','error')),
  reason text,
  output jsonb
);
CREATE TABLE error_report (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  reporter_id uuid NOT NULL REFERENCES person(id),
  target_kind text NOT NULL CHECK (target_kind IN ('advice','battle','crystal','wish')),
  target_ref text NOT NULL CHECK (char_length(target_ref) <= 200),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','handled')),
  handled_by uuid REFERENCES person(id),
  handled_note text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE idempotency (
  actor text NOT NULL,
  key text NOT NULL CHECK (char_length(key) BETWEEN 8 AND 100),
  endpoint text NOT NULL,
  status int NOT NULL,
  response jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (actor, key)
);
-- 実証実験で見取り図に混ぜる仮データ（A-07、SP-MP-06）
CREATE TABLE map_dummy (
  crystal_id text PRIMARY KEY REFERENCES crystal(id),
  ex int NOT NULL CHECK (ex >= 0),
  lr int NOT NULL CHECK (lr >= 0)
);

-- ===== 操作ログ =====
CREATE TABLE audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor_kind text NOT NULL CHECK (actor_kind IN ('person','agent','system')),
  actor_id text NOT NULL,
  action text NOT NULL,
  target jsonb NOT NULL,
  result text NOT NULL CHECK (result IN ('ok','denied','error')),
  -- つながりの順番。id は引き金より前に採番され、同時の書き込みでロックの順とずれるため、
  -- ロックを取ったあとに引き金が振る chain_seq の順でつなぐ
  chain_seq bigint NOT NULL UNIQUE,
  prev_hash char(64),
  hash char(64) NOT NULL UNIQUE
);
CREATE INDEX audit_log_at_ix ON audit_log (at);
CREATE INDEX audit_log_actor_ix ON audit_log (actor_id, at);

-- ===== 追記のみ =====
CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'append-only: % on %', TG_OP, TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER t_light_ro BEFORE UPDATE OR DELETE ON light_record FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER t_turn_ro BEFORE UPDATE OR DELETE ON battle_turn FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER t_audit_ro BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER t_light_trunc BEFORE TRUNCATE ON light_record FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER t_audit_trunc BEFORE TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- ===== 操作ログの hash のつながり（前の行の hash と自分の内容から計算する） =====
CREATE FUNCTION audit_row_hash(prev text, seq bigint, at timestamptz, actor_kind text, actor_id text,
                               action text, target jsonb, result text) RETURNS text
  LANGUAGE sql IMMUTABLE AS $$
  SELECT encode(sha256(convert_to(
    coalesce(prev, '') || '|' || seq::text || '|' || to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    actor_kind || '|' || actor_id || '|' || action || '|' || target::text || '|' || result, 'UTF8')), 'hex')
$$;
CREATE FUNCTION audit_chain() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
  SET search_path = mscb, pg_temp AS $$
DECLARE p text; s bigint;
BEGIN
  -- 2引数のロック（名前空間 7101 = MSCB、1 = 操作ログ）。commit まで持つため、つながりは直列になる
  PERFORM pg_advisory_xact_lock(7101, 1);
  SELECT hash, chain_seq INTO p, s FROM mscb.audit_log ORDER BY chain_seq DESC LIMIT 1;
  -- エージェント用の接続からは、人の操作として記録させない
  IF session_user = 'mscb_agent' OR current_setting('role', true) = 'mscb_agent' THEN
    NEW.actor_kind := 'agent';
  END IF;
  NEW.chain_seq := coalesce(s, 0) + 1;
  NEW.at := clock_timestamp();
  NEW.prev_hash := p;
  NEW.hash := mscb.audit_row_hash(p, NEW.chain_seq, NEW.at, NEW.actor_kind, NEW.actor_id, NEW.action, NEW.target,
                                  NEW.result);
  RETURN NEW;
END $$;
CREATE TRIGGER t_audit_chain BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_chain();
-- つながりが切れた最初の行の id を返す。切れていなければ NULL。
-- worker（エージェント用の接続）が行を読まずに確かめられるよう、持ち主の権限で動かし、id だけを返す
CREATE FUNCTION audit_chain_broken() RETURNS bigint LANGUAGE sql STABLE SECURITY DEFINER
  SET search_path = mscb, pg_temp AS $$
  SELECT id FROM (
    SELECT id, chain_seq, hash, prev_hash, at, actor_kind, actor_id, action, target, result,
           lag(hash) OVER (ORDER BY chain_seq) AS lag_hash, lag(chain_seq) OVER (ORDER BY chain_seq) AS lag_seq
    FROM mscb.audit_log) t
  WHERE prev_hash IS DISTINCT FROM lag_hash
     OR chain_seq <> coalesce(lag_seq, 0) + 1
     OR hash <> mscb.audit_row_hash(prev_hash, chain_seq, at, actor_kind, actor_id, action, target, result)
  ORDER BY chain_seq LIMIT 1
$$;

-- ===== 灯は1つめから順に =====
CREATE FUNCTION light_in_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.light > 1 AND NOT EXISTS (
    SELECT 1 FROM mscb.light_record
    WHERE learner_id = NEW.learner_id AND crystal_id = NEW.crystal_id AND light = NEW.light - 1) THEN
    RAISE EXCEPTION 'light % needs light %', NEW.light, NEW.light - 1 USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER t_light_order BEFORE INSERT ON light_record FOR EACH ROW EXECUTE FUNCTION light_in_order();

-- ===== 認定の申請の状態の移り変わり（SP-RT-02、詳細設計書 6.3） =====
CREATE FUNCTION cert_request_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status IN ('certified','returned','withdrawn') THEN
    RAISE EXCEPTION 'cert_request % is final (%)', OLD.id, OLD.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.learner_id <> OLD.learner_id OR NEW.crystal_id <> OLD.crystal_id OR NEW.light <> OLD.light
     OR NEW.kind <> OLD.kind OR NEW.created_by <> OLD.created_by THEN
    RAISE EXCEPTION 'cert_request identity is immutable' USING ERRCODE = 'check_violation';
  END IF;
  IF current_user = 'mscb_agent' THEN
    -- エージェントができるのは、認定票を書いて submitted -> waiting に進めることと、
    -- 確認待ちが長い申請に印を付けること（認定票と状態は変えない）だけ
    IF NOT ((OLD.status = 'submitted' AND NEW.status IN ('submitted','waiting'))
         OR (OLD.status = 'waiting' AND NEW.status = 'waiting' AND NEW.sheet IS NOT DISTINCT FROM OLD.sheet)) THEN
      RAISE EXCEPTION 'agent may only move submitted -> waiting' USING ERRCODE = 'insufficient_privilege';
    END IF;
  END IF;
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'submitted' AND NEW.status IN ('waiting','withdrawn'))
    OR (OLD.status = 'waiting' AND NEW.status IN ('certified','returned','withdrawn'))) THEN
    RAISE EXCEPTION 'cert_request % -> % is not allowed', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'certified' AND NOT EXISTS (
       SELECT 1 FROM mscb.light_record WHERE request_id = NEW.id) THEN
    RAISE EXCEPTION 'certified needs light_record in the same transaction' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER t_cert_guard BEFORE UPDATE ON cert_request FOR EACH ROW EXECUTE FUNCTION cert_request_guard();

-- エージェントが書けるのは下書きだけ（AI機能詳細設計書 9章）
CREATE FUNCTION agent_draft_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  -- 表ごとに IF を分ける（plpgsql は、ほかの表にない列 NEW.confirmed_by などを式の中で参照できない）
  IF current_user = 'mscb_agent' THEN
    IF TG_TABLE_NAME = 'battle_def' THEN
      IF NEW.status <> 'draft' OR NEW.confirmed_by IS NOT NULL THEN
        RAISE EXCEPTION 'agent may only insert draft battle_def' USING ERRCODE = 'insufficient_privilege';
      END IF;
    ELSIF TG_TABLE_NAME = 'seed' THEN
      IF NEW.status <> 'waiting' THEN
        RAISE EXCEPTION 'agent may only insert waiting seed' USING ERRCODE = 'insufficient_privilege';
      END IF;
    ELSIF TG_TABLE_NAME = 'board_version' THEN
      IF NEW.status <> 'draft' THEN
        RAISE EXCEPTION 'agent may only insert draft board_version' USING ERRCODE = 'insufficient_privilege';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER t_battle_def_agent BEFORE INSERT ON battle_def FOR EACH ROW EXECUTE FUNCTION agent_draft_only();
CREATE TRIGGER t_seed_agent BEFORE INSERT ON seed FOR EACH ROW EXECUTE FUNCTION agent_draft_only();
CREATE TRIGGER t_board_version_agent BEFORE INSERT ON board_version FOR EACH ROW EXECUTE FUNCTION agent_draft_only();
-- 盤の更新案の項目は、下書きの版にだけ足せる
CREATE FUNCTION change_item_draft_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT status FROM mscb.board_version WHERE no = NEW.version_no) <> 'draft' THEN
    RAISE EXCEPTION 'board_version % is not draft', NEW.version_no USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER t_change_item_draft BEFORE INSERT OR UPDATE ON board_change_item FOR EACH ROW EXECUTE FUNCTION change_item_draft_only();

-- ===== 見え方 =====
-- 本人ごと・結晶ごとの灯の数（灯の履歴から数える）
CREATE VIEW v_light_level AS
  SELECT learner_id, crystal_id, max(light)::int AS level FROM light_record GROUP BY learner_id, crystal_id;
-- 技術の見取り図の集計（SP-MP-01, 02）。数える対象は、同意していて役割が本人である利用者
CREATE VIEW v_map_population AS
  SELECT p.id AS person_id FROM person p
  WHERE p.status = 'active'
    AND EXISTS (SELECT 1 FROM role_assignment r WHERE r.person_id = p.id AND r.role = 'learner' AND r.revoked_at IS NULL)
    AND EXISTS (SELECT 1 FROM consent c WHERE c.person_id = p.id AND c.withdrawn_at IS NULL
                AND c.text_version = (SELECT max(version) FROM consent_text));
CREATE VIEW v_map_counts AS
  SELECT c.id AS crystal_id,
         count(*) FILTER (WHERE l.level >= 3)::int AS ex,
         count(*) FILTER (WHERE l.level BETWEEN 1 AND 2)::int AS lr,
         (SELECT count(*) FROM v_map_population)::int AS population
  FROM crystal c
  LEFT JOIN v_light_level l ON l.crystal_id = c.id AND l.learner_id IN (SELECT person_id FROM v_map_population)
  GROUP BY c.id;

-- ===== 接続の役ごとの権限 =====
REVOKE ALL ON SCHEMA mscb FROM PUBLIC;
GRANT USAGE ON SCHEMA mscb TO mscb_person, mscb_agent, mscb_audit;
REVOKE EXECUTE ON FUNCTION audit_chain() FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION audit_chain_broken() FROM PUBLIC;

GRANT SELECT ON ALL TABLES IN SCHEMA mscb TO mscb_person;
GRANT INSERT, UPDATE ON person, role_assignment, certifier, supervisor, consent, self_profile, user_settings,
  mentor_profile, cert_request, battle_run, seed, board_version, board_version_area, board_version_item,
  board_change_item, crystal, wish_route, error_report, ai_switch TO mscb_person;
GRANT UPDATE (status, confirmed_by, confirmed_at) ON battle_def TO mscb_person;
GRANT INSERT ON battle_def, battle_stance, light_record, battle_turn, audit_log, ai_call, idempotency TO mscb_person;

GRANT SELECT ON area, field, crystal, board_version, board_version_area, board_version_item, board_change_item,
  battle_def, battle_stance, cert_request, battle_run, battle_turn, light_record, v_light_level, seed, rule_set,
  ai_switch, agent_account, v_map_counts TO mscb_agent;
GRANT UPDATE (sheet, status, stale_marked_at) ON cert_request TO mscb_agent;
GRANT INSERT ON seed, battle_def, battle_stance, board_version, board_change_item, audit_log, ai_call TO mscb_agent;
-- mscb_agent には light_record・role_assignment・consent・person・mentor_profile・certifier・supervisor への
-- 書き込みを与えない。DELETE はどの役にも与えない

GRANT SELECT ON audit_log, light_record, cert_request, role_assignment TO mscb_audit;
GRANT EXECUTE ON FUNCTION audit_chain_broken() TO mscb_person, mscb_agent, mscb_audit;
