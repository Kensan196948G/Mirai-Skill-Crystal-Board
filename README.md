# Mirai-Skill-Crystal-Board（MSCB）

みらい建設スキルツリー「技晶盤」の api・worker・ai-port です。技を結晶に見立てた盤に、学んだ技を「灯」としてともしていきます。

> **状態（2026-11-14）: PoC の api・DB・worker と WebUI を実装し、ローカルで確かめました。** 画面は、承認した設計案（[Claude Design](https://claude.ai/artifact/Gm1Lr9q8YQtUn1bsqCnpph)）に沿っています。
> 本番環境と Cloudflare Access の設定は、まだ作っていません。承認の記録は [docs/approvals/](docs/approvals/) にあります。

## 設計書（正）

設計書は [docs/design/](docs/design/) にあります。相互リンクがあるため、同じフォルダーに置いたまま開いてください。

| 文書 | 番号 |
|---|---|
| 要件定義書 V1.0 | MSCB-REQ-001 |
| 詳細仕様書 V1.0 | MSCB-SPC-001 |
| 詳細設計書 V1.0 | MSCB-DD-001 |
| AI機能詳細設計書 V1.0 | MSCB-AI-001 |
| WebUI機能詳細設計書 V1.0 | MSCB-UI-001 |
| 企画構想案 V2.1 | — |

- 画面の正: [docs/sample/](docs/sample/)（オフラインサンプル V2.0）
- 利用手順書とアルティマニア: [docs/guide/](docs/guide/)
- 決めたことの記録: [docs/adr/](docs/adr/)
- 運用の手順: [docs/runbook/](docs/runbook/)
- 要件ごとの実装状況と、PoC で扱わないもの: [docs/poc-status.md](docs/poc-status.md)

## 守ること（要件定義書の要点）

- **灯をともせるのは人だけです。** 戦いに勝っても、AIが推奨しても、灯は自動ではともりません。灯をともすには、担当の専門者または上司が認める必要があります。
- AIエージェントに禁じた操作は、API と DB の権限の両方で止めます。禁じた操作は、灯の確定、役割・同意・公開設定の変更、削除です。
- 灯の履歴（`light_record`）と操作ログ（`audit_log`）は追記だけです。書き換え・削除・TRUNCATE は、DB の引き金が拒否します。テーブルの持ち主でも拒否されます。
- 操作ログは、前の行の hash から自分の hash を計算します。つなぐ順番（`chain_seq`）はロックを取ったあとに振るので、同時に書き込んでも連鎖は切れません。途中を書き換えると検出されます（`audit_chain_broken()`）。

## 構成

```
api/mscb/        FastAPI。トークン検証（auth/）、権限の表（policy.py）、盤と版、戦い、認定、導きの線、師匠、見取り図、管理
api/migrations/  Alembic（SQL は api/migrations/sql/）。接続の役 mscb_ops / mscb_person / mscb_agent / mscb_audit
worker/          認定票の作成（規則）、確認待ちの見回り、操作ログの確認。エージェント用の接続だけを使う
ai_port/         生成AIへの唯一の接続口。入力の検査とマスキング、停止スイッチ、規則への切り替え、記録
web/             画面（TypeScript・Vite・素の SVG/DOM）。盤、書、戦い、認定の儀、見取り図、版、管理、同意。e2e/ は Playwright
data/            盤・戦い・規則・同意文面・試験用データ（JSON）。サンプル V2.0 から scripts/ で生成
deploy/native/   systemd ユーザーユニットと preview への反映スクリプト（Docker は使わない）
```

- 認証: すべての要求に Cloudflare Access の署名つきトークン（`Cf-Access-Jwt-Assertion`）が必要です。api は署名・`aud`・`iss`・`exp` を確かめ、1つでも合わなければ 401 を返します。
- 認可: 人は役割表で照合します。エージェントはアカウント表に加え、`/api/v1/agent/` 以下だけを使えます。
- DB: ローカルの PostgreSQL を使います（開発では PG16、`127.0.0.1:5432`）。DB 名は `mscb_dev` と `mscb_test` です。

## 手元で動かす

前提: Python 3.13（uv）、Node 22、ローカル PostgreSQL（`sudo -u postgres` で操作できること）。

```bash
# 1. 接続の役と DB をつくる。合言葉は ~/.config/mscb/<env>.env（0600）に書かれ、画面には出ない
scripts/db_bootstrap.sh test
scripts/db_bootstrap.sh dev

# 2. 依存を入れて試験する（試験は mscb_test だけを使い、モジュールごとにスキーマを作り直す）
uv sync
uv run pytest -q
(cd web && npm ci --legacy-peer-deps && npm run typecheck && npm test)

# 3. dev の DB に版を当て、初期データと架空の試験用データを入れる
set -a; . ~/.config/mscb/dev.env; set +a
uv run alembic -c api/alembic.ini upgrade head
uv run python scripts/mscb_ops.py bootstrap-admin --email m1@mscb.example.invalid --name "潮見 匠"
uv run python scripts/mscb_ops.py load-rules
uv run python scripts/mscb_ops.py load-board --approver m1@mscb.example.invalid
uv run python scripts/mscb_ops.py seed-demo        # dev/test/preview だけ

# 4. Cloudflare を通さずに確かめる（dev 専用の鍵で、同じ形のトークンをつくる）
export MSCB_ACCESS_TEAM_DOMAIN=mscb-dev.cloudflareaccess.com MSCB_ACCESS_AUD=mscb-dev-aud
export MSCB_ACCESS_CERTS_URL="$(uv run python scripts/dev_token.py init)"
PYTHONPATH=api:worker:. uv run uvicorn mscb.main:app --host 127.0.0.1 --port 8770 &
T=$(uv run python scripts/dev_token.py person --email learner@mscb.example.invalid)
curl -s -H "Cf-Access-Jwt-Assertion: $T" http://127.0.0.1:8770/api/v1/me

# 5. worker（認定票の作成など）を1回動かす
PYTHONPATH=api:worker:. uv run python -m mscb_worker run-once

# 6. 画面（開発）: Vite が /api を 127.0.0.1:8770 へ中継し、dev のトークンを付ける
(cd web && MSCB_DEV_TOKEN="$T" npm run dev)          # http://127.0.0.1:5178
# 画面（配信）: ビルドした web/dist を api から同じ入口で配信する
(cd web && npx vite build) && MSCB_WEB_DIST=$PWD/web/dist PYTHONPATH=api:worker:. uv run uvicorn mscb.main:app --port 8770
```

`file://` の公開鍵が使えるのは `MSCB_ENV` が dev・test・preview のときだけです。本番では起動時に拒否されます。

## 試験

| 種類 | コマンド | 内容 |
|---|---|---|
| api・DB | `uv run pytest -q` | 94件。トークン（TC-02）、未登録（TC-03）、エージェントの禁止操作（TC-04）、DB の権限と引き金（TC-05〜08）、手ごたえの式（TC-09）、戦い→申請→認定→点灯（TC-10・11）、版を進めて戻す（TC-13）、見取り図（TC-14）、AIの停止（TC-15）、師匠の取り下げ（TC-16） |
| 画面の部品 | `cd web && npm test` | 84件。TC-12（66個の結晶の座標がサンプルと小数第1位まで一致）、称号、役割ごとの視点、api の呼び出し |
| 画面の通し | `scripts/e2e_web.sh` | Playwright。試験用 DB を作り直し、3つの役割で 戦い→申請→認定→点灯、登録なし、キーボード操作、AIの停止、幅390 を確かめる |
| 書き方 | `uv run ruff check …`、`uv run ruff format --check …`、`uv run mypy …`、`npm run typecheck` | |
| 依存と秘密 | CI の `deps-audit`（pip-audit）、`npm audit`、`secret-scan`（gitleaks） | |

CI（`.github/workflows/ci.yml`）では、runner に同梱された PostgreSQL を使い、試験用の役と DB をその場で作ります。

## 配置

- 検証の環境（preview）: `deploy/native/deploy.sh <commit>` で反映します。このスクリプトは、commit を固定して取り出し、`alembic upgrade` を実行し、systemd ユーザーユニットを入れ替えます。ユニットは `mscb-api`（127.0.0.1:8770）と `mscb-worker.timer` です。手順は [docs/runbook/](docs/runbook/) にあります。2026-11-14 に、反映（b7e83dc）、healthz、worker、`--rollback` を一度ずつ確認しました。確認のあとユニットは止めて無効にしてあり、常駐させていません。
- 公開（試用環境）: `skill-crystal.mirai-dx-platform.com` に、Cloudflare Access（許可メール1件・One-time PIN）と Tunnel を通して公開する手順を、[deploy/cloudflare/](deploy/cloudflare/) にまとめています。適用は、Approval PR のマージと公開の判定 Y の後に行います。

## 秘密の値

DB の合言葉、Access の Client Secret、生成AIの鍵は、レポジトリに入れません。手元の値は `~/.config/mscb/` に置きます。変数の名前は [.env.example](.env.example) にあります。
