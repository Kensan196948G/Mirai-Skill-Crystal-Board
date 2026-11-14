#!/usr/bin/env bash
# MSCB のローカル PostgreSQL（開発・試験用）の接続の役と DB をつくる。
#   使い方: scripts/db_bootstrap.sh <env名: dev|test> [port]
# - ロール（クラスタ共通）: mscb_ops（持ち主・版の更新）, mscb_person, mscb_agent, mscb_audit
# - DB: mscb_<env>
# - 合言葉は無作為に作り、~/.config/mscb/<env>.env（0600）にだけ書く。画面には出さない。
# - 既にあるロールの合言葉は、~/.config/mscb/roles.env にある値を使い回す（他の env と共有）。
# - DROP はしない。既にある DB はそのまま使う。
set -euo pipefail
ENV_NAME="${1:?dev|test}"
PORT="${2:-5432}"
case "$ENV_NAME" in dev|test|preview) ;; *) echo "env は dev|test|preview のみ" >&2; exit 2;; esac
DB="mscb_${ENV_NAME}"
CONF_DIR="${HOME}/.config/mscb"
mkdir -p "$CONF_DIR"; chmod 700 "$CONF_DIR"
ROLES="$CONF_DIR/roles.env"
umask 077
touch "$ROLES"
psql_su() { sudo -n -u postgres psql -p "$PORT" -v ON_ERROR_STOP=1 -qAt "$@"; }

for r in mscb_ops mscb_person mscb_agent mscb_audit; do
  var="PW_${r^^}"
  pw="$(grep -E "^${var}=" "$ROLES" | cut -d= -f2- || true)"
  if [ -z "$pw" ]; then
    pw="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
    echo "${var}=${pw}" >> "$ROLES"
  fi
  exists="$(psql_su -c "SELECT 1 FROM pg_roles WHERE rolname='${r}'")"
  if [ "$exists" != "1" ]; then
    psql_su -c "CREATE ROLE ${r} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT" >/dev/null
  fi
  # 合言葉は標準入力で渡し、コマンドラインと画面に出さない
  printf "ALTER ROLE %s PASSWORD '%s';\n" "$r" "$pw" | psql_su >/dev/null
done

if [ "$(psql_su -c "SELECT 1 FROM pg_database WHERE datname='${DB}'")" != "1" ]; then
  psql_su -c "CREATE DATABASE ${DB} OWNER mscb_ops ENCODING 'UTF8' TEMPLATE template0" >/dev/null
fi
psql_su -d "$DB" -c "REVOKE ALL ON DATABASE ${DB} FROM PUBLIC; GRANT CONNECT ON DATABASE ${DB} TO mscb_person, mscb_agent, mscb_audit;" >/dev/null

# shellcheck disable=SC1090
. "$ROLES"
OUT="$CONF_DIR/${ENV_NAME}.env"
{
  echo "MSCB_ENV=${ENV_NAME}"
  echo "MSCB_DB_DSN_OPS=postgresql+psycopg://mscb_ops:${PW_MSCB_OPS}@127.0.0.1:${PORT}/${DB}"
  echo "MSCB_DB_DSN_PERSON=postgresql+psycopg://mscb_person:${PW_MSCB_PERSON}@127.0.0.1:${PORT}/${DB}"
  echo "MSCB_DB_DSN_AGENT=postgresql+psycopg://mscb_agent:${PW_MSCB_AGENT}@127.0.0.1:${PORT}/${DB}"
  echo "MSCB_DB_DSN_AUDIT=postgresql+psycopg://mscb_audit:${PW_MSCB_AUDIT}@127.0.0.1:${PORT}/${DB}"
} > "$OUT"
chmod 600 "$OUT"
echo "ready: db=${DB} port=${PORT} env-file=${OUT}"
