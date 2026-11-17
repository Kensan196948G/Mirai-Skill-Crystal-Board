-- 0003: 段階（基本/専門/高度/深層）と、前提の辺を、版の中身に持たせる（面と深度のパイロット）。
-- 追加だけの変更。版1の行は stage = NULL、requires = [] のままで、これまでの見た目を変えない。
SET search_path = mscb, public;
ALTER TABLE board_version_item ADD COLUMN IF NOT EXISTS stage smallint
  CHECK (stage IS NULL OR (stage BETWEEN 1 AND 4));
ALTER TABLE board_version_item ADD COLUMN IF NOT EXISTS requires jsonb NOT NULL DEFAULT '[]'::jsonb
  CHECK (jsonb_typeof(requires) = 'array');
