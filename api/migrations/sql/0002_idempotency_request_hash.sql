-- 0002: Idempotency-Key に、要求の本文のハッシュを持たせる（F-6）。
-- 同じ鍵で内容が違う要求を、前の応答で黙って済ませず 422 にするため。
-- 追加だけの変更。既存の行は NULL のまま（比べない）で、古いアプリはこの列を使わずに動く。
SET search_path = mscb, public;
ALTER TABLE idempotency ADD COLUMN IF NOT EXISTS request_hash char(64);
