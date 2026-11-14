#!/usr/bin/env bash
# 検証の環境（preview）への反映。commit を固定して取り出し、版を上げ、ユニットを入れ替える。
#   deploy/native/deploy.sh <commit-sha>     # 反映
#   deploy/native/deploy.sh --rollback       # 直前の commit に戻す（DB の版は戻さない。runbook/rollback.md）
# 前提: ~/.config/mscb/preview.env（scripts/db_bootstrap.sh preview と、Access の設定を足したもの）
# 本番への反映は、人の承認のあとに行う（詳細設計書 10章）。このスクリプトは preview 専用。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
BASE="${HOME}/.local/share/mscb"
UNIT_DIR="${HOME}/.config/systemd/user"
ENV_FILE="${HOME}/.config/mscb/preview.env"
mkdir -p "$BASE/releases" "$UNIT_DIR"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE" >&2; exit 2; }
grep -q '^MSCB_ENV=preview$' "$ENV_FILE" || { echo "preview.env の MSCB_ENV は preview にしてください" >&2; exit 2; }

if [ "${1:-}" = "--rollback" ]; then
  prev="$(cat "$BASE/previous" 2>/dev/null || true)"
  [ -n "$prev" ] && [ -d "$BASE/releases/$prev" ] || { echo "戻す先がありません" >&2; exit 1; }
  ln -sfn "$BASE/releases/$prev" "$BASE/current"
  # 戻す先がバックアップの仕組みを持たない版なら、timer を止める（毎晩失敗し続けないように。runbook）
  if [ ! -x "$BASE/releases/$prev/scripts/backup_db.sh" ]; then
    systemctl --user disable --now mscb-backup.timer 2>/dev/null || true
    echo "mscb-backup.timer を止めました（戻した版にバックアップの仕組みがないため）。手で pg_dump を取ってください" >&2
  fi
  systemctl --user reset-failed mscb-api.service 2>/dev/null || true
  systemctl --user restart mscb-api.service
  echo "rolled back to $prev"; exit 0
fi

SHA="${1:?commit sha}"
git -C "$REPO" cat-file -e "${SHA}^{commit}"
SHA="$(git -C "$REPO" rev-parse "$SHA")"
DEST="$BASE/releases/$SHA"
if [ ! -d "$DEST" ]; then
  git -C "$REPO" worktree add --detach "$DEST" "$SHA" >/dev/null
fi
(cd "$DEST" && uv sync --frozen --no-dev -q)
(cd "$DEST/web" && npm ci --legacy-peer-deps --no-fund --no-audit --silent && npx --no-install vite build >/dev/null)
set -a; . "$ENV_FILE"; set +a
(cd "$DEST" && .venv/bin/alembic -c api/alembic.ini upgrade head)
cur="$(readlink "$BASE/current" 2>/dev/null | xargs -r basename || true)"
[ -n "$cur" ] && [ "$cur" != "$SHA" ] && echo "$cur" > "$BASE/previous"
ln -sfn "$DEST" "$BASE/current"
install -m 0644 "$DEST"/deploy/native/mscb-api.service "$DEST"/deploy/native/mscb-worker.service "$DEST"/deploy/native/mscb-worker.timer \
  "$DEST"/deploy/native/mscb-backup.service "$DEST"/deploy/native/mscb-backup.timer "$UNIT_DIR/"
systemctl --user daemon-reload
systemctl --user reset-failed mscb-api.service 2>/dev/null || true
systemctl --user enable --now mscb-api.service mscb-worker.timer mscb-backup.timer >/dev/null
systemctl --user restart mscb-api.service
for i in $(seq 1 20); do
  # api の生存に加えて、画面（index.html）が配信されていることも確かめる
  if curl -fsS http://127.0.0.1:8770/healthz >/dev/null 2>&1 && curl -fsS http://127.0.0.1:8770/ | grep -q '<title>技晶盤'; then
    echo "deployed $SHA"; exit 0
  fi
  sleep 1
done
echo "health check failed" >&2; exit 1
