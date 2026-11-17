-- 0004: 本部（面）と、分野が属する本部（決定 2026-11-17）。追加だけの変更。
-- 分野は複数の本部に属してよい（field_section）。主たる本部（is_primary）を 1 つだけ持つ。
SET search_path = mscb, public;
CREATE TABLE IF NOT EXISTS section (
  id text PRIMARY KEY CHECK (id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  name text NOT NULL,
  color text NOT NULL,
  sort int NOT NULL,
  battle_profile text NOT NULL DEFAULT 'genba' CHECK (battle_profile IN ('genba', 'eigyo', 'kanri'))
);
CREATE TABLE IF NOT EXISTS field_section (
  field_id text NOT NULL REFERENCES field(id),
  section_id text NOT NULL REFERENCES section(id),
  is_primary boolean NOT NULL DEFAULT false,
  PRIMARY KEY (field_id, section_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS field_section_one_primary ON field_section (field_id) WHERE is_primary;
GRANT SELECT ON section, field_section TO mscb_person, mscb_agent;
