#!/usr/bin/env bash
# 試用環境の DB（mscb_preview）のバックアップ（NFR-07。置き場所と世代数は 2026-11-15 にユーザーが承認: ~/backups/mscb、7世代）。
#   scripts/backup_db.sh                 # 取得 → 読めるかの確認 → 古い世代を消す（mscb-backup.timer から毎日）
#   scripts/backup_db.sh rotate <dir> <keep>   # 世代の整理だけ（試験用）
# - サーバー（PostgreSQL 16）と同じ版の pg_dump・pg_restore を使う（PATH の 17 の形式は 16 で読めない）
# - 合言葉は環境変数でだけ渡し、画面とログに出さない
# - 消すのは、このスクリプトが作った mscb_preview_daily_*.dump だけ（手で取ったものは消さない）
set -euo pipefail
PGBIN="${MSCB_PGBIN:-/usr/lib/postgresql/16/bin}"
DIR="${MSCB_BACKUP_DIR:-$HOME/backups/mscb}"
KEEP="${MSCB_BACKUP_KEEP:-7}"
ENV_FILE="${MSCB_ENV_FILE:-$HOME/.config/mscb/preview.env}"

rotate() {
  local dir="$1" keep="$2"
  [[ "$keep" =~ ^[1-9][0-9]*$ ]] || { echo "keep は1以上の整数" >&2; return 2; }
  # 名前に日時を入れているので、名前の新しい順に並べ、keep を超えた古いものだけ消す
  find "$dir" -maxdepth 1 -type f -name 'mscb_preview_daily_*.dump' -printf '%f\n' | sort -r | tail -n +"$((keep + 1))" |
    while IFS= read -r f; do rm -f -- "${dir:?}/${f:?}"; echo "removed $f"; done
}

if [ "${1:-}" = "rotate" ]; then
  rotate "${2:?dir}" "${3:?keep}"
  exit 0
fi

umask 077
mkdir -p "$DIR"
chmod 700 "$DIR"
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a
eval "$(python3 -c "
import os, shlex, urllib.parse as u
p = u.urlparse(os.environ['MSCB_DB_DSN_OPS'].replace('+psycopg', ''))
print('export PGHOST=%s PGPORT=%s PGUSER=%s PGDATABASE=%s PGPASSWORD=%s' % (
    shlex.quote(p.hostname or ''), p.port or 5432, shlex.quote(p.username or ''), shlex.quote(p.path[1:]),
    shlex.quote(u.unquote(p.password or ''))))
")"
out="$DIR/mscb_preview_daily_$(date +%Y%m%dT%H%M%S).dump"
tmp="$out.partial"
"$PGBIN/pg_dump" -Fc -f "$tmp"
# 同じ版の pg_restore で読めることを確かめてから、名前を確定する（読めないものを世代に数えない）
tables="$("$PGBIN/pg_restore" --list "$tmp" | grep -c 'TABLE DATA' || true)"
[ "${tables:-0}" -gt 0 ] || { rm -f -- "$tmp"; echo "backup unreadable" >&2; exit 1; }
mv -- "$tmp" "$out"
echo "backup ok: $(basename "$out") bytes=$(stat -c %s "$out") tables=$tables"
rotate "$DIR" "$KEEP"
