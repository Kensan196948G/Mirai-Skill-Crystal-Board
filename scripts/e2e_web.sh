#!/usr/bin/env bash
# 画面の通しの試験（Playwright）。試験用 DB（名前が _test で終わる）を作り直し、ビルドした画面を api から配信して動かす。
#   scripts/e2e_web.sh            # 前提: scripts/db_bootstrap.sh test、uv sync、(cd web && npm ci --legacy-peer-deps)
# Cloudflare の代わりに dev 専用の鍵でトークンをつくり、役割ごとのブラウザに付ける（ADR-0005）。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ENV_FILE="${MSCB_TEST_ENV_FILE:-$HOME/.config/mscb/test.env}"
set -a; . "$ENV_FILE"; set +a
[ "${MSCB_ENV:-}" = "test" ] || { echo "MSCB_ENV=test の環境だけで動かします" >&2; exit 2; }
for dsn in "$MSCB_DB_DSN_OPS" "$MSCB_DB_DSN_PERSON" "$MSCB_DB_DSN_AGENT"; do
  case "$dsn" in *_test) ;; *) echo "試験用の DB（_test）ではありません" >&2; exit 2;; esac
done
export MSCB_ACCESS_TEAM_DOMAIN=mscb-e2e.cloudflareaccess.com MSCB_ACCESS_AUD=mscb-e2e-aud
if [ -z "${MSCB_DEV_ACCESS_DIR:-}" ]; then
  MSCB_DEV_ACCESS_DIR="$(mktemp -d)"; CLEAN_DIR="$MSCB_DEV_ACCESS_DIR"
fi
export MSCB_DEV_ACCESS_DIR
export MSCB_ACCESS_CERTS_URL="$(uv run python scripts/dev_token.py init)"
PORT="${MSCB_E2E_PORT:-8779}"
export MSCB_ALLOWED_ORIGINS="http://127.0.0.1:${PORT}"

uv run alembic -c api/alembic.ini downgrade base >/dev/null 2>&1
uv run alembic -c api/alembic.ini upgrade head >/dev/null 2>&1
uv run python scripts/mscb_ops.py bootstrap-admin --email m1@mscb.example.invalid --name "潮見 匠" >/dev/null
uv run python scripts/mscb_ops.py load-rules >/dev/null
uv run python scripts/mscb_ops.py load-board --approver m1@mscb.example.invalid >/dev/null
uv run python scripts/mscb_ops.py load-sections >/dev/null
# 技を分野の所属に足して、別の本部にも共有する（指定のファイルがあるときだけ）
if [ -f data/board/shared_skills.json ]; then
  uv run python scripts/mscb_ops.py load-shared-skills >/dev/null
fi
uv run python scripts/mscb_ops.py seed-demo >/dev/null
# 段階と前提の試行（21件）を下書きとして入れる。公開は画面の試験（スフィア盤の階層）で人が行う
if [ -f data/board/stages_pilot.json ]; then
  uv run python scripts/mscb_ops.py load-stage-pilot >/dev/null
fi

export MSCB_E2E_TOKEN_LEARNER="$(uv run python scripts/dev_token.py person --email learner@mscb.example.invalid)"
export MSCB_E2E_TOKEN_M1="$(uv run python scripts/dev_token.py person --email m1@mscb.example.invalid)"
export MSCB_E2E_TOKEN_EXEC="$(uv run python scripts/dev_token.py person --email exec@mscb.example.invalid)"
export MSCB_E2E_TOKEN_NOBODY="$(uv run python scripts/dev_token.py person --email nobody@mscb.example.invalid)"

(cd web && npx --no-install vite build >/dev/null)
export MSCB_WEB_DIST="$ROOT/web/dist"
PYTHONPATH=api:worker:. .venv/bin/uvicorn mscb.main:app --host 127.0.0.1 --port "$PORT" --no-server-header > "${MSCB_E2E_LOG:-/dev/null}" 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null || true; [ -n "${CLEAN_DIR:-}" ] && rm -rf "$CLEAN_DIR"' EXIT
up=0
for _ in $(seq 1 40); do curl -fsS "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1 && { up=1; break; }; sleep 0.5; done
[ "$up" = 1 ] || { echo "api が起動しませんでした" >&2; exit 1; }
export MSCB_E2E_BASE="http://127.0.0.1:${PORT}" MSCB_E2E_ROOT="$ROOT"
(cd web && npx --no-install playwright test "$@")
