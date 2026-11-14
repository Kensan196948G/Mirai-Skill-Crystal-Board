#!/usr/bin/env bash
# ランタイムのスモーク（dev 専用）: 実際の uvicorn（127.0.0.1:8770）を起動し、dev トークンで主要な流れを通す。
# 使い方: scripts/smoke_dev.sh <ログを置くディレクトリ>   前提: README「手元で動かす」の 1・3 と dev_token.py init
# 注意: dev の DB に戦い・申請・認定の記録を足す（2回目は申請が「すでに認められています」になる）
set -uo pipefail
cd /home/kensan/Projects/Business-Project/Mirai-Skill-Crystal-Board
set -a; . ~/.config/mscb/dev.env; set +a
export MSCB_ACCESS_TEAM_DOMAIN=mscb-dev.cloudflareaccess.com MSCB_ACCESS_AUD=mscb-dev-aud
export MSCB_ACCESS_CERTS_URL="file://$HOME/.config/mscb/dev_access/jwks.json"
PYTHONPATH=api:worker:. .venv/bin/uvicorn mscb.main:app --host 127.0.0.1 --port 8770 --no-server-header > "$1/uvicorn.log" 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null' EXIT
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:8770/healthz >/dev/null 2>&1 && break; sleep 0.5; done
B=http://127.0.0.1:8770
tok() { .venv/bin/python scripts/dev_token.py "$@"; }
L=$(tok person --email learner@mscb.example.invalid); M=$(tok person --email m1@mscb.example.invalid)
E=$(tok person --email exec@mscb.example.invalid); A=$(tok agent --client-id mscb-worker-dev.access)
g() { curl -s -o /dev/null -w "%{http_code}" -H "Cf-Access-Jwt-Assertion: $1" "$B$2"; }
p() { curl -s -H "Cf-Access-Jwt-Assertion: $1" -H "X-MSCB-Request: 1" -H "Content-Type: application/json" -X "${4:-POST}" -d "${3:-{\}}" "$B$2"; }
echo "healthz: $(curl -s $B/healthz)"
echo "no-token /api/v1/board: $(curl -s -o /dev/null -w '%{http_code}' $B/api/v1/board)"
echo "agent on person route: $(g "$A" /api/v1/board)"
for t in "$L" "$M" "$E"; do v=$(curl -s -H "Cf-Access-Jwt-Assertion: $t" $B/api/v1/me | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["consent_version"])'); p "$t" /api/v1/me/consent "{\"version\":$v}" >/dev/null; done
echo "learner board: $(curl -s -H "Cf-Access-Jwt-Assertion: $L" $B/api/v1/board | .venv/bin/python -c 'import json,sys;d=json.load(sys.stdin);print("version",d["version"]["no"],"fields",len(d["fields"]))')"
RUN=$(p "$L" /api/v1/battles/b1/runs | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["run_id"])')
for a in '{"action":"tech","tech_id":"concrete-2","stop_pos":0.5}' '{"action":"tech","tech_id":"concrete-3","stop_pos":0.5}' '{"action":"tech","tech_id":"concrete-5","stop_pos":0.5}'; do
  p "$L" "/api/v1/battle-runs/$RUN/actions" "$a" | .venv/bin/python -c 'import json,sys;d=json.load(sys.stdin);print("turn",d.get("turn"),"dealt",d.get("dealt"),"status",d.get("status"))'
done
REQ=$(p "$L" /api/v1/cert-requests "{\"crystal_id\":\"concrete-4\",\"light\":3,\"run_ids\":[\"$RUN\"]}" | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["id"])')
echo "worker: $(PYTHONPATH=api:worker:. .venv/bin/python -m mscb_worker run-once 2>/dev/null)"
echo "agent certify (must 403): $(curl -s -o /dev/null -w '%{http_code}' -H "Cf-Access-Jwt-Assertion: $A" -H 'X-MSCB-Request: 1' -X POST $B/api/v1/agent/cert-requests/$REQ/certify)"
echo "expert certify: $(p "$M" /api/v1/cert-requests/$REQ/certify | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["status"])')"
echo "learner concrete-4 light: $(curl -s -H "Cf-Access-Jwt-Assertion: $L" $B/api/v1/crystals/concrete-4 | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["light"])')"
echo "exec map: $(curl -s -H "Cf-Access-Jwt-Assertion: $E" $B/api/v1/map | .venv/bin/python -c 'import json,sys;d=json.load(sys.stdin);print(d["notice"],d["summary"])')"
echo "wish: $(p "$L" /api/v1/wish '{"text":"港湾構造物の施工を任されたい"}' | .venv/bin/python -c 'import json,sys;d=json.load(sys.stdin);print(d["title"],len(d["seq"]),d["notice"])')"
echo "audit chain: $(curl -s -H "Cf-Access-Jwt-Assertion: $M" "$B/api/v1/admin/audit?limit=5" | .venv/bin/python -c 'import json,sys;d=json.load(sys.stdin);print("broken_at",d["chain_broken_at"],"latest",[i["action"] for i in d["items"]])')"
