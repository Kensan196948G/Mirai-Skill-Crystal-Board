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
  # 置き場所が無い・読めないときは失敗にする（< <(find …) では find の失敗が終了コードに出ないため）
  if [ ! -d "$dir" ] || [ ! -r "$dir" ] || [ ! -x "$dir" ]; then
    echo "置き場所を読めません: $dir" >&2
    return 1
  fi
  # 名前に日時を入れているので、名前の新しい順に並べ、keep を超えた古いものだけ消す。
  # 名前は NUL で区切り（改行を含む名前で別のファイルを消さない）、消す前に名前の型をもう一度確かめる。
  # -H: 置き場所が symlink でも、その先のディレクトリを見る
  local n=0 f
  while IFS= read -r -d '' f; do
    n=$((n + 1))
    [ "$n" -le "$keep" ] && continue
    [[ "$f" =~ ^mscb_preview_daily_[0-9]{8}T[0-9]{6}\.dump$ ]] || continue
    rm -f -- "${dir:?}/${f:?}"
    echo "removed $f"
  done < <(find -H "$dir" -maxdepth 1 -type f -name 'mscb_preview_daily_*.dump' -printf '%f\0' | sort -rz)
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
# 代入してから eval する（python の失敗に set -e を効かせる。eval "$(…)" では失敗しても進んでしまう）
vars="$(python3 -c "
import os, shlex, sys, urllib.parse as u
try:
    p = u.urlparse(os.environ['MSCB_DB_DSN_OPS'].replace('+psycopg', ''))
    host, port, user, db = p.hostname, p.port or 5432, p.username, p.path[1:]
    pw = u.unquote(p.password or '')
except Exception:
    sys.exit('MSCB_DB_DSN_OPS を読めません')  # 値の断片をログに出さない
if not (host and user and db and pw):
    sys.exit('MSCB_DB_DSN_OPS に接続先が足りません')
print('export PGHOST=%s PGPORT=%s PGUSER=%s PGDATABASE=%s PGPASSWORD=%s' % (
    shlex.quote(host), port, shlex.quote(user), shlex.quote(db), shlex.quote(pw)))
")"
eval "$vars"
unset vars
out="$DIR/mscb_preview_daily_$(date +%Y%m%dT%H%M%S).dump"
tmp="$out.partial"
trap 'rm -f -- "$tmp"' EXIT  # 失敗したときに途中のファイルを残さない（確定したあとは mv 済みで消える対象がない）
"$PGBIN/pg_dump" -Fc -f "$tmp"
# 同じ版の pg_restore で読めることを確かめてから、名前を確定する（読めないものを世代に数えない）
tables="$("$PGBIN/pg_restore" --list "$tmp" | grep -c 'TABLE DATA' || true)"
[ "${tables:-0}" -gt 0 ] || { rm -f -- "$tmp"; echo "backup unreadable" >&2; exit 1; }
mv -- "$tmp" "$out"
echo "backup ok: $(basename "$out") bytes=$(stat -c %s "$out") tables=$tables"
rotate "$DIR" "$KEEP"
