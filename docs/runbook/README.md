# Runbook（PoC / preview）

すべての手順で、接続先が想定の環境であることを先に確かめる（`MSCB_ENV` と DB 名）。値は画面に出さない。

読みやすく組み直した版と、2026-11-17 の変更（本部・段階・前提の線・前提の灯・所属本部×段階、DB 0003〜0005）の反映手順は [運用・管理手順書 V1.1](%E3%81%BF%E3%82%89%E3%81%84%E5%BB%BA%E8%A8%AD%E3%82%B9%E3%82%AD%E3%83%AB%E3%83%84%E3%83%AA%E3%83%BC%E3%80%8C%E6%8A%80%E6%99%B6%E7%9B%A4%E3%80%8D%E9%81%8B%E7%94%A8%E3%83%BB%E7%AE%A1%E7%90%86%E6%89%8B%E9%A0%86%E6%9B%B8%20V1.1.html) にある（2026-11-17）。

## 起動・停止・状態
```bash
systemctl --user status mscb-api.service mscb-worker.timer
systemctl --user restart mscb-api.service
curl -fsS http://127.0.0.1:8770/healthz      # {"status":"ok","board_version":N}
journalctl --user -u mscb-api.service -n 100
```

### 公開 URL が 502 になったとき
Access のログインは出るのに、ログイン後（または別経路）で Cloudflare の 502 になるときは、Tunnel は生きていて api（127.0.0.1:8770）だけが止まっている。
```bash
systemctl --user is-active mscb-api.service mscb-cloudflared.service
systemctl --user is-enabled mscb-api.service                 # enabled であること
journalctl --user -u mscb-cloudflared.service -n 20 -o cat   # connection refused ... :8770 なら api の停止
systemctl --user start mscb-api.service && curl -fsS http://127.0.0.1:8770/healthz
deploy/cloudflare/verify.sh
```
- `disabled` なら `systemctl --user enable mscb-api.service`（`deploy.sh` は `enable --now` するが、手で止めた・外れたホストでは効いていないことがある）。
- ユニットの `StartLimit*` は `[Unit]` に置く（`[Service]` に置くと systemd が無視する）。

## 反映と戻し（preview）
```bash
deploy/native/deploy.sh <commit-sha>   # commit を固定して反映する。alembic upgrade head を含む
deploy/native/deploy.sh --rollback     # アプリだけ直前の commit に戻す
```
- はじめて反映した preview の DB は空。盤とエージェントは人が登録する（`mscb_ops.py bootstrap-admin` → `load-rules` → `load-board` → `add-agent --client-id …`）。エージェントが未登録のあいだ、worker は失敗せずに見送る（`{"skipped": "agent_account_missing"}`）。
- 0004 以降の版では、反映のあとに `mscb_ops.py load-sections` で本部を登録する（実行するまで本部のタブは出ず、盤はすべての分野を1枚に描くこれまでの表示のまま。何度実行しても同じ結果）。段階を盤に出すときは `load-stage-pilot` で下書きをつくり、画面で承認・公開する。
- 0006 以降の版では、`load-shared-skills` で「技を別の本部にも出す」指定を入れられる（`data/board/shared_skills.json`。分野の所属は置き換えない。何度実行しても増えない）。`person.career_horizon_years`（あと何年この仕事を続ける見込みか）は本人がスフィアシートで入れる。未入力のあいだ、技術継承の年数は出ない（推測で埋めない）。
- 画面は HUD の「スフィア / 平面」で見え方を切り替える（既定はスフィア、選んだ方は端末に残る）。「反映」は公開版を取り直す。開いたままなら30秒ごとに版だけを見て、変わっていれば知らせる（過去の版を見ているときは切り替えない）。
- 0001 の migration は追加だけ。preview・本番では downgrade しない（downgrade はスキーマを消す。開発・試験専用）。
- 将来の migration は、追加と後方互換だけにする。破壊的な変更は Approval の対象。

## 人を追加する（試用環境）
入口（Access）と盤（DB）の2か所に登録する。片方だけだと、ログインできても「利用の登録がありません」になる（SEC-03）。

```bash
# 1. 入口: 許可するメールの一覧に足す（置き換えない。残り0件になる外し方はしない）
uv run python deploy/cloudflare/access_emails.py list
uv run python deploy/cloudflare/access_emails.py add someone@example.com

# 2. 盤: 人と、役割・担当（分野の認定者・上司）を付ける
set -a; . ~/.config/mscb/preview.env; set +a
uv run python scripts/mscb_ops.py grant-access --email someone@example.com --name "名前" \
  --roles learner,supervisor,expert,exec --fields concrete,katawaku,kozo,kui,jiban \
  --supervisee learner@mscb.example.invalid --supervisor m1@mscb.example.invalid

# 3. 確かめる
uv run python scripts/mscb_ops.py verify-audit      # 付けた人は操作ログ admin.access に残る
```
- 役割だけでは、認定の儀も上司の確認も画面に出ない。担当（`--fields` の認定者、`--supervisee` / `--supervisor` の上司）まで付ける。
- `grant-access` は何度実行しても増えない（同じ役割・分野・紐付けは足さない）。付け足すときだけ使う。
- 役割を外す・退職の扱いは、行を消さずに `revoked_at` を立てる（画面の管理、または `PUT /api/v1/admin/roles`）。

## AIを止める
- 画面（管理）または `PUT /api/v1/admin/ai-switches {"feature":"all","enabled":false}`（管理者）で止める。
- 設定で止めるときは `MSCB_AI_ENABLED=false` にして api を再起動する。
- 止めているあいだも、盤・戦い・認定は動く。導きの線は規則で提案する。

## 全体を止める
Cloudflare Access のアプリをブロックする。これは入口の設定で、人（管理者）が行う。手元では `systemctl --user stop mscb-api.service` で止める。

## 操作ログの確かめ
```bash
set -a; . ~/.config/mscb/preview.env; set +a
uv run python scripts/mscb_ops.py verify-audit    # broken_at=None なら正常
```
worker も毎回確かめる（`audit_chain_ok`）。false なら、改ざんか障害を疑い、管理者が調べる。

## バックアップと復元（PoC: 毎日・7世代。NFR-07）
```bash
# サーバー（PostgreSQL 16）と同じ版の道具を使う。PATH の pg_dump は 17 で、その形式は pg_restore 16 で読めない（2026-11-15）
PGBIN=/usr/lib/postgresql/16/bin
$PGBIN/pg_dump -h 127.0.0.1 -U mscb_ops -Fc mscb_preview > ~/backups/mscb/mscb_preview_$(date +%F).dump
# 復元は人が行う。必ず別の DB に戻して中身を確かめてから切り替える
createdb -h 127.0.0.1 -U postgres -O mscb_ops mscb_restore_check
$PGBIN/pg_restore -h 127.0.0.1 -U mscb_ops -d mscb_restore_check ~/backups/mscb/<file>.dump
```
定期実行: `mscb-backup.timer` が毎日 03:00 に `scripts/backup_db.sh` を動かし、`~/backups/mscb/mscb_preview_daily_*.dump` を7世代残す（置き場所と世代数は 2026-11-15 にユーザーが承認。O-15 の PoC での決定）。取得のあと、同じ版の `pg_restore --list` で読めることを確かめてから名前を確定する。手で取ったバックアップ（`daily` の付かない名前）は消さない。
- 状態の確認: `systemctl --user list-timers mscb-backup.timer`、`journalctl --user -u mscb-backup.service -n 20`
- 置き場所は同じサーバー（/home は USB HDD）。オフサイトへの写しは別の判断（未決）
- `deploy.sh --rollback` で、バックアップの仕組みを持たない版（2026-11-15 の PR #19 より前）に戻すと、timer は自動で止まる。その間は手で `pg_dump` を取る。止めるだけなら `systemctl --user disable --now mscb-backup.timer`
- 失敗は `systemctl --user --failed` と `journalctl --user -u mscb-backup.service` で分かる（通知の仕組みはまだない）

## 鍵の入れ替え
- DB の合言葉: `scripts/db_bootstrap.sh` は既存の値を使い回す。入れ替えるときは `~/.config/mscb/roles.env` の該当行を消してから再実行し、api と worker を再起動する。
- Access のサービストークン: Cloudflare で新しいトークンを作り、エージェントのアカウント表（`agent_account.access_client_id`）を更新してから、古いものを消す。

## migration を当てたあとの戻し方（2026-11-15）
- アプリを戻すときは `deploy/native/deploy.sh --rollback` を使う（alembic を実行しない）。
- migration（例: 0002）を当てた DB に、それより古い commit を `deploy.sh <古いSHA>` で配備すると、古いコードが新しい revision を知らず `alembic upgrade head` で止まる。古い commit を配るときは `--rollback` を使うか、DB を戻す必要があるかを人が判断する（DB の downgrade は本番ではしない）。
- 追加だけの migration（0002: `idempotency.request_hash`）は、古いアプリのままでも動く。
