-- 0006: 技を複数の本部に共有する（分野の所属に足す）と、本人の申告（あと何年この仕事を続けるか）。追加だけの変更。
-- 決定 2026-11-18。crystal_section は「分野の所属に追加する本部」で、既存の所属（field_section）を置き換えない。
-- 既存の行は変えない。crystal_section が空の技は、これまでどおり分野の所属だけで出る。
SET search_path = mscb, public;
CREATE TABLE IF NOT EXISTS crystal_section (
  crystal_id text NOT NULL REFERENCES crystal(id),
  section_id text NOT NULL REFERENCES section(id),
  PRIMARY KEY (crystal_id, section_id)
);
-- 技の継承: あと何年この仕事を続ける見込みか（本人が入れる。集計にだけ使う）。
-- 生年月日・年齢・評価は持たない。未入力（NULL）のままでもよい。
ALTER TABLE person ADD COLUMN IF NOT EXISTS career_horizon_years smallint
  CHECK (career_horizon_years IS NULL OR career_horizon_years BETWEEN 0 AND 60);
GRANT SELECT ON crystal_section TO mscb_person, mscb_agent;
