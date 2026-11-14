#!/usr/bin/env bash
# 公開後の確かめ（何度でも実行してよい。読み取りだけ）。
# Access 配下の 200 はログイン画面であって、アプリ本体ではない（既知の罠）。本体の確認は、ブラウザでログインしてから行う。
set -uo pipefail
HOST="skill-crystal.mirai-dx-platform.com"
TEAM="winter-lake-f4c9.cloudflareaccess.com"
fail=0
check() { if eval "$2"; then echo "OK   $1"; else echo "NG   $1"; fail=1; fi; }

check "api は 127.0.0.1 だけで待ち受ける（外から直接届かない）" \
  "ss -ltn | awk '{print \$4}' | grep -q '^127.0.0.1:8770$' && ! ss -ltn | awk '{print \$4}' | grep -qE '^(0.0.0.0|\\[::\\]|\\*):8770$'"
check "api の生存（内側）" "curl -fsS http://127.0.0.1:8770/healthz | grep -q '\"status\":\"ok\"'"
check "トークンのない要求は、内側でも 401" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8770/api/v1/me)\" = 401 ]"
check "Tunnel のユニットが動いている" "systemctl --user is-active --quiet mscb-cloudflared.service"
TID="$(awk '/^tunnel:/{print $2}' "$HOME/.cloudflared/mscb-skill-crystal.yml" 2>/dev/null)"
check "Tunnel ${TID:0:8}… に接続がある" "! cloudflared tunnel info \"$TID\" 2>&1 | grep -q 'does not have any active connection'"
TARGET="$(python3 "$(dirname "$0")/dns_target.py" "$HOST" 2>/dev/null)"
check "DNS（CNAME）がこの Tunnel を向いている（${TARGET:0:8}…）" "[ -n \"$TID\" ] && [ \"$TARGET\" = \"${TID}.cfargotunnel.com\" ]"
code="$(curl -s -o /dev/null -w '%{http_code}' "https://${HOST}/")"
loc="$(curl -s -o /dev/null -w '%{redirect_url}' "https://${HOST}/")"
check "公開 URL は Access のログインへ送られる（${code}）" "[ \"$code\" = 302 ] && echo \"$loc\" | grep -q \"${TEAM}\""
check "公開 URL の API も、ログインなしでは本体に届かない" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' https://${HOST}/api/v1/me)\" != 200 ]"
# pipefail の下で grep -q が先に終わると curl が SIGPIPE で失敗扱いになるため、取り終えてから調べる
check "公開鍵（チーム）が取れる" "certs=\$(curl -fsS https://${TEAM}/cdn-cgi/access/certs) && printf '%s' \"\$certs\" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get(\"keys\") else 1)'"
[ "$fail" = 0 ] && echo "verify: OK（ログイン後の画面は、ブラウザで確かめる）" || { echo "verify: NG"; exit 1; }
