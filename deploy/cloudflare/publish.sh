#!/usr/bin/env bash
# 技晶盤の試用環境を Cloudflare で公開する（Approval PR の承認後に、人の指示で実行する）。
#
#   deploy/cloudflare/publish.sh --sha <main にマージ済みの commit> --email <Access で許可するメール> [--email ...] --name "<表示名>"
#
# 決めたこと（2026-11-14、docs/approvals/2026-11-14-cloudflare.md）:
#   ホスト skill-crystal.mirai-dx-platform.com、Access は One-time PIN、試用データ（架空）＋持ち主に全役割
#   許可するメールは、ポリシーの一覧に足す（置き換えない）。人の追加は access_emails.py add で行う（2026-11-16）
# 順番（公開の穴をつくらない）:
#   1. 版を固定して反映（deploy/native/deploy.sh）  2. 試用データと持ち主の役割
#   3. Access の再利用ポリシーとアプリ（許可メールだけ）→ AUD を preview.env に入れて api を再起動
#   4. Tunnel（ローカル管理）を作り、ユーザーユニットで起動  5. 最後に DNS（CNAME）を向ける  6. verify.sh
# api は要求ごとに Access の署名つきトークンを検証するため、途中の段階でも、入口を通らない要求は 401 になる。
# 秘密の値（API トークン、Tunnel の資格情報）は画面に出さない。資格情報は ~/.cloudflared/ に置き、レポジトリに入れない。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOST="skill-crystal.mirai-dx-platform.com"
ZONE="mirai-dx-platform.com"
TEAM="winter-lake-f4c9.cloudflareaccess.com"
TUNNEL="mscb-skill-crystal"
ENV_FILE="${HOME}/.config/mscb/preview.env"
SHA="" NAME="" EMAILS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --sha) SHA="$2"; shift 2;;
    --email) EMAILS+=("$2"); shift 2;;
    --name) NAME="$2"; shift 2;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done
[ -n "$SHA" ] && [ "${#EMAILS[@]}" -ge 1 ] && [ -n "$NAME" ] || { echo "使い方: publish.sh --sha <sha> --email <mail> [--email ...] --name <名前>" >&2; exit 2; }
TOKEN="${MSCB_CF_API_TOKEN:-${CLOUDFLARE_MCP_API_TOKEN:-}}"
ACCOUNT="${CLOUDFLARE_ACCOUNT_ID:-}"
[ -n "$TOKEN" ] && [ -n "$ACCOUNT" ] || { echo "Cloudflare の API トークンとアカウント ID がありません" >&2; exit 2; }
command -v cloudflared >/dev/null || { echo "cloudflared がありません" >&2; exit 2; }

# 組織方針 §4: 本番相当の公開は、main にマージ済みの commit からだけ行う
git -C "$ROOT" fetch -q origin main
git -C "$ROOT" merge-base --is-ancestor "$SHA" origin/main || { echo "$SHA は origin/main に含まれていません" >&2; exit 2; }

cf() { # cf METHOD PATH [JSON] — 応答の JSON を返す。トークンは画面に出さない
  local m="$1" p="$2" d="${3:-}"
  curl -sS -X "$m" "https://api.cloudflare.com/client/v4${p}" -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json" ${d:+--data "$d"}
}
ok() { python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("success") else (print(json.dumps(d.get("errors")), file=sys.stderr) or 1))'; }
jq_py() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
setenv() { # setenv KEY VALUE — preview.env の1行を置き換える（なければ足す）
  python3 - "$ENV_FILE" "$1" "$2" <<'PY'
import sys
p, k, v = sys.argv[1:]
lines = [l for l in open(p).read().splitlines() if not l.startswith(k + "=")]
lines.append(f"{k}={v}")
open(p, "w").write("\n".join(lines) + "\n")
PY
}

echo "== 1. 反映（$SHA）"
"$ROOT/deploy/native/deploy.sh" "$SHA"

echo "== 2. 試用データと持ち主"
(
  set -a; . "$ENV_FILE"; set +a
  cd "$ROOT"
  # 試用データがまだなければ入れる（あれば触らない）
  seeded="$(.venv/bin/python -c 'import os; from sqlalchemy import create_engine, text; c = create_engine(os.environ["MSCB_DB_DSN_OPS"]).connect(); print(c.execute(text("SELECT count(*) FROM mscb.board_version")).scalar())')"
  if [ "$seeded" = "0" ]; then
    .venv/bin/python scripts/mscb_ops.py bootstrap-admin --email m1@mscb.example.invalid --name "潮見 匠"
    .venv/bin/python scripts/mscb_ops.py load-rules
    .venv/bin/python scripts/mscb_ops.py load-board --approver m1@mscb.example.invalid
  fi
  .venv/bin/python scripts/mscb_ops.py seed-demo
  .venv/bin/python scripts/mscb_ops.py grant-trial-owner --email "${EMAILS[0]}" --name "$NAME"
)

echo "== 3. Access（許可メールだけ・One-time PIN）"
OTP_ID="${MSCB_CF_OTP_IDP_ID:-$(cf GET "/accounts/${ACCOUNT}/access/identity_providers" | jq_py '[i["id"] for i in d.get("result",[]) if i["type"]=="onetimepin"][0] if d.get("success") else ""')}"
[ -n "$OTP_ID" ] || { echo "One-time PIN の IdP を特定できません（MSCB_CF_OTP_IDP_ID で指定してください）" >&2; exit 1; }
POLICY_NAME="mscb-skill-crystal-owner-only"
POLICIES="$(cf GET "/accounts/${ACCOUNT}/access/policies")"
PID="$(echo "$POLICIES" | jq_py "next((p['id'] for p in d['result'] if p['name']=='${POLICY_NAME}'),'')")"
# 既にある一覧に足す（publish を流し直して、あとから許可した人を締め出さない）
POLICY_JSON="$(echo "$POLICIES" | python3 -c 'import json,sys
name, *new = sys.argv[1:]
d = json.load(sys.stdin)
p = next((x for x in d["result"] if x["name"] == name), None)
cur = [i["email"]["email"] for i in (p or {}).get("include", []) if "email" in i]
emails = list(dict.fromkeys([e.strip().lower() for e in [*cur, *new] if e and e.strip()]))
print(json.dumps({"name": name, "decision": "allow", "session_duration": "24h",
                  "include": [{"email": {"email": e}} for e in emails]}))' "$POLICY_NAME" "${EMAILS[@]}")"
if [ -z "$PID" ]; then
  PID="$(cf POST "/accounts/${ACCOUNT}/access/policies" "$POLICY_JSON" | jq_py 'd["result"]["id"] if d.get("success") else ""')"
else
  cf PUT "/accounts/${ACCOUNT}/access/policies/${PID}" "$POLICY_JSON" | ok
fi
[ -n "$PID" ] || { echo "Access ポリシーを作れませんでした（API トークンの権限を確認）" >&2; exit 1; }
APP_JSON="$(python3 -c 'import json,sys; print(json.dumps({"name":"技晶盤 skill-crystal","domain":sys.argv[1],"type":"self_hosted","session_duration":"24h","allowed_idps":[sys.argv[2]],"auto_redirect_to_identity":True,"app_launcher_visible":False,"policies":[{"id":sys.argv[3],"precedence":1}]}))' "$HOST" "$OTP_ID" "$PID")"
APP_ID="$(cf GET "/accounts/${ACCOUNT}/access/apps?per_page=200" | jq_py "next((a['id'] for a in d['result'] if a.get('domain')=='${HOST}'),'')")"
if [ -z "$APP_ID" ]; then
  RES="$(cf POST "/accounts/${ACCOUNT}/access/apps" "$APP_JSON")"
else
  RES="$(cf PUT "/accounts/${ACCOUNT}/access/apps/${APP_ID}" "$APP_JSON")"
fi
echo "$RES" | ok
AUD="$(echo "$RES" | jq_py 'd["result"]["aud"]')"
# ポリシー0件のアプリは全員拒否になる（既知の罠）。必ず1件あることを確かめる
NPOL="$(echo "$RES" | jq_py 'len(d["result"].get("policies",[]))')"
[ "$NPOL" -ge 1 ] || { echo "Access アプリにポリシーがありません" >&2; exit 1; }
setenv MSCB_ACCESS_TEAM_DOMAIN "$TEAM"
setenv MSCB_ACCESS_AUD "$AUD"
setenv MSCB_ACCESS_CERTS_URL "https://${TEAM}/cdn-cgi/access/certs"
setenv MSCB_ALLOWED_ORIGINS "https://${HOST}"
chmod 600 "$ENV_FILE"
systemctl --user restart mscb-api.service

echo "== 4. Tunnel（ローカル管理、外向きだけ）"
TID="$(cloudflared tunnel list -o json 2>/dev/null | python3 -c "import json,sys; print(next((t['id'] for t in json.load(sys.stdin) if t['name']=='${TUNNEL}'),''))")"
if [ -z "$TID" ]; then
  cloudflared tunnel create "$TUNNEL" >/dev/null
  TID="$(cloudflared tunnel list -o json | python3 -c "import json,sys; print(next(t['id'] for t in json.load(sys.stdin) if t['name']=='${TUNNEL}'))")"
fi
CONF="${HOME}/.cloudflared/${TUNNEL}.yml"
cat > "$CONF" <<YML
tunnel: ${TID}
credentials-file: ${HOME}/.cloudflared/${TID}.json
ingress:
  - hostname: ${HOST}
    service: http://127.0.0.1:8770
    originRequest:
      httpHostHeader: ${HOST}
  - service: http_status:404
YML
chmod 600 "$CONF"
install -m 0644 "$ROOT/deploy/cloudflare/mscb-cloudflared.service" "${HOME}/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now mscb-cloudflared.service >/dev/null

echo "== 5. DNS（最後に向ける）"
# 既定の ~/.cloudflared/config.yml にある別の Tunnel を使わないよう、この Tunnel の設定を明示する（2026-11-14 の障害）
cloudflared --config "$CONF" tunnel route dns --overwrite-dns "$TUNNEL" "$HOST"

echo "== 6. 確かめる"
"$ROOT/deploy/cloudflare/verify.sh"
