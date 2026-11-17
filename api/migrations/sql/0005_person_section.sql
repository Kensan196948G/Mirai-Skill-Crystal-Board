-- 0005: 人の所属する本部（決定 2026-11-17）。追加だけの変更。既存の人は NULL のまま。
SET search_path = mscb, public;
ALTER TABLE person ADD COLUMN IF NOT EXISTS section_id text REFERENCES section(id);
CREATE INDEX IF NOT EXISTS person_section_idx ON person (section_id);
