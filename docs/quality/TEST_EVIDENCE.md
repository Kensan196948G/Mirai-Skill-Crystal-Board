# 試験の証拠（TEST_EVIDENCE）

要求・試験・対象の commit・環境・結果を結びつける。大量のログや秘密・個人情報はここに入れず、参照先（GitHub Actions の run、ローカルの保存場所）だけを書く。
判定の方法: 自動（CI・ローカルの試験）／規則（評価セット）／人（目視・受入）。

## 1. Baseline（修正前）

| ID | 対象 | 環境 | コマンド | 結果 | 時点 |
|---|---|---|---|---|---|
| EV-BASE-01 | main `551dfb6` | ローカル（Ubuntu、PG16、試験用 DB `mscb_test`） | `ruff check`・`ruff format --check`・`mypy`・`pytest -q`・`npm run typecheck`・`npm test`・`vite build`・`npm audit --audit-level=high`・`pip-audit`・`scripts/e2e_web.sh` | すべて終了コード 0。pytest 94 passed、vitest 85、e2e 6 passed。gitleaks はローカルに無く NOT_RUN（CI の secret-scan で代替） | 2026-11-15 00:12 JST |
| EV-BASE-02 | 公開中の試用環境（`551dfb6` を配備済み） | `journalctl --user -u mscb-api`（24時間） | 状態コードの集計 | 217要求、5xx 0、401 14（verify.sh のトークンなしの確認）、403 1（登録の前）、**405 1（`HEAD /`）** | 同上 |
| EV-BASE-03 | 同上 | worker の毎分の実行 | ログ | `audit_chain_ok: true`、時間切れ・風化 0 | 同上 |

## 2. 不具合の再現と修正

| ID | 課題（重大度） | 分類 | 修正前の失敗 | 修正後 | PR・commit |
|---|---|---|---|---|---|
| EV-HEAD | `HEAD /`・`/healthz` が 405（P3） | Product Bug | 本番の内側で `curl -I` が 405 | pytest・e2e で 200。本文 0 バイトは uvicorn 上で確認（独立レビュー） | #11 → main `f162a3a` |
| EV-SECSCAN | 試験用の Idempotency-Key を gitleaks が API キーと誤検出（PR #15 の CI） | Test Data（誤検知） | secret-scan が失敗 | 既存の方針どおり値で除外（`.gitleaks.toml`）し、success | #15 |
| EV-AI01 | AI-01 の出力の検査が設計書 4章⑤ に足りない（P2、潜在） | Product Bug | 修正前の式で評価セットの5件（WO-005・007・008・014・015）が期待と違う | 評価セット 48件が全件一致、`ai_port/tests` 62 passed。検査の例外は規則へ、不合格の出力は伏せて記録 | #12 → main `644c280` |
| EV-F1 | 拒否の記録が NaN・NUL・サロゲートで抜け、巨大な値で膨らむ（medium） | Product Bug | 拒否の件数が増えない、記録が 100014 文字 | 拒否が必ず1件増え、対象は 500 文字以下か伏せた形 | #13 → main `8c05241` |
| EV-F2 | `1e999` で 500（low） | Product Bug | OverflowError | 422 | 同上 |
| EV-F3 | 結晶を足す項目の検査不足で、承認済みの版が公開で止まる（medium） | Product Bug | 不正な番号・真偽値の並び順・重なりを受け付ける。別の案と重なると汎用の 409 | 足す時点で 422。別の案と重なる公開は「案をつくり直してください」の 409 | 同上 |
| EV-F4 | 本文の形の違いで 500（low） | Product Bug | AttributeError・TypeError・DatatypeMismatch | 422 | 同上 |
| EV-F5 | 別のタブで集中の輪を入れると技が使えない（low） | Product Bug | e2e で「いまだ」が出ない（422） | e2e 8 passed | #14 → main `02360b5` |
| EV-F6 | 同じ Idempotency-Key で内容違いを黙って捨てる（low） | Product Bug | 422 を期待して 200 | 422、直した内容は保存されない。migration 0002（追加だけ）。0001 の行を残したまま 0002 へ上げ、行がそのまま・新しい列が NULL を確認。downgrade は何もしない（データを消さない） | #15 → main `2320af4` |
| EV-STOP | 止めた位置に `true` が通り、手番が進む（P3、境界の試験で発見） | Product Bug | `true` で 200 | 範囲外・NaN・無限大・真偽値・文字で 422 | 品質基盤の PR |
| EV-DQ | 種データの品質 | Test Bug（2件）→ 修正 | 「学ぶこと」と見取り図の仮データの試験が厳しすぎた（深層の結晶は設計どおり空、盤にない結晶は取り込みで読み飛ばす） | 13件 PASS。深層でない結晶の「学ぶこと」の欠け 33件は Warning（増やさない） | 品質基盤の PR |
| EV-NAME | 氏名の過検出を減らす除外語（レビュー対応で試行） | 回帰を検出して取り下げ | 「本多様」「健一様」など7件を見逃した | 元の規則に戻し、7件を評価セットに追加（見逃し 0）。過検出は既知の限界 | #12 |

## 3. CI（必須チェック5件）

**EV-CI**: TEST_MATRIX の自動試験の根拠。リリースする commit の CI（api・web・e2e・secret-scan・deps-audit）がすべて success であること。下の表の run を参照する。この PR（品質の仕組み）で足した試験（データ品質 13件、風化の印、止めた位置の境界）の根拠は、この PR の CI と、マージ後の main の CI。

**EV-VERIFY**: 配備のたびに `deploy/cloudflare/verify.sh` を回し、api が 127.0.0.1 だけで待ち受けること、トークンのない要求が 401、公開 URL が Access のログインへ送られること、Tunnel と DNS を確かめる。2026-11-14 の `551dfb6` の配備で全項目 OK（記録は当時のセッションのみ）。2026-11-15 の `baff168` の配備の結果は 7章（出力の要約を記録）。

main への push の CI:

| commit | run | 結果 |
|---|---|---|
| `f162a3a`（#11） | 43610151722 | success |
| `8c05241`（#13） | 43612240762 | success |
| `644c280`（#12） | 43612512095 | success |
| `02360b5`（#14） | 43612775322 | success |
| `2320af4`（#15） | 43613496936 | success |
| `baff168`（#16） | 43615954600 | success |
| `2a83410`（#17、CI 定義。ユーザーの Y でマージ） | 43650428288 | success |
| `004c3ba`（#19） | 43651834464 | success |

PR ごとの CI と独立レビュー（pr-verifier）の判定は、各 PR の本文と `~/.claude/automerge/state/reviews/`（ローカル）にある。マージは `claude-automerge`（20項目のゲート、`--match-head-commit`）で行った。

## 4. バックアップと復元

| ID | 内容 | 結果 | 時点 |
|---|---|---|---|
| EV-BACKUP | 試用環境の DB（`mscb_preview`）を `pg_dump -Fc` で取得（`~/backups/mscb/`、0600、115,199 バイト、34 表のデータ） | 取得できた | 2026-11-15 00:53 JST |
| EV-RESTORE | 別の DB（`mscb_restore_check_20261115`）へ `pg_restore --exit-on-error` | 終了コード 0、0.69 秒。件数（灯の履歴 133・操作ログ 17・申請 133・人 10・Idempotency 1）、操作ログの連鎖（`audit_chain_broken() IS NULL`）、revision `0001` が元と一致 | 同上 |

- 復元は本番を上書きせず、別の DB で確かめた。復元を確かめた DB は残してある（消すかどうかは人が決める。NFR-10）。
- 定期実行（timer）は無い（O-15 の決定待ち）。NFR-07（失ってよい幅 24時間）は満たしていない。

## 5. AI の評価

| ID | 対象 | 方法 | 結果 |
|---|---|---|---|
| EV-EVAL-IC | 入力の検査（`ai_port/evals/input_check_v1.jsonl`、30件） | 規則（決定論）、CI で毎回 | 全件一致（見逃し 0。既知の過検出 6件は `known_over_detection`） |
| EV-EVAL-WO | AI-01 の出力の検査（`wish_output_check_v1.jsonl`、18件） | 規則（決定論）、CI で毎回 | 全件一致 |
| EV-LIVE | 実API の評価 | — | **BLOCKED**（提供元 `none` のみ。O-04・O-21 未決、鍵なし）。利用量・費用 0 |

## 6. リリースの判断（2026-11-15）

**NOT READY**（製品として）。理由（関門の未達）:
- G8: 人の受入 HA-01・HA-03・HA-04・HA-05 が未実施・判断待ち、HA-02 は一部。

未達ではないが、残りのリスクとして記録するもの:
- G6: 配備前のバックアップ（閾値）は満たしている（EV-BACKUP）。定期実行は `mscb-backup.timer` を入れた（EV-BACKUP-TIMER）。置き場所は同じサーバーだけで、オフサイトは未決。
- G7: 生成AIを本人に見せていない（提供元 `none`）ため禁止条件には当たらないが、実API の評価がなく、PoC 合格条件⑤は評価できない。

品質の仕組み（試験・評価セット・CI・文書）の整備と、見つけた不具合の修正は済んでいる。試用環境は、ユーザーの承認（2026-11-14）にもとづく試用の公開を続けており、この判断はその公開を止めるものではない。

## 7. 配備と配備後の確認（2026-11-15）

対象: main `baff168eed5833a587cac9785e969f12d65e6d2b`（#11〜#16 を含む）。環境: 試用環境（`MSCB_ENV=preview`、`skill-crystal.mirai-dx-platform.com`）。

| ID | 確認 | 結果 | 時点（JST） |
|---|---|---|---|
| EV-PRE-BACKUP | 配備の直前のバックアップ（`~/backups/mscb/mscb_preview_20261115T012927_predeploy.dump`、0600、34 表のデータ） | 取得できた。件数は 00:53 の取得と同じ（灯の履歴 133・操作ログ 17・申請 133・人 10）。**ただし PATH の `pg_dump` 17 で取ったため形式が 1.16 で、サーバーと同じ版の `pg_restore` 16 では読めない**（17 以上では読める。復元は確かめていない）。独立レビューの指摘で判明し、下の EV-POST-BACKUP で取り直した | 01:29 |
| EV-PREVIEW | Preview（ローカルの隔離環境: 試験用 DB を作り直し、同じ commit をビルドして起動）で `scripts/e2e_web.sh` | 8 passed。試験用 DB は revision 0002 まで上がる | 01:31 |
| EV-DEPLOY | `deploy/native/deploy.sh baff168…` | 終了コード 0、`alembic upgrade head` で 0001 → 0002。`current` は `baff168`、`previous` は `551dfb6` | 01:33 |
| EV-VERIFY | `deploy/cloudflare/verify.sh` | 終了コード 0（api のログでは 01:33:20〜01:33:24 の要求）。9項目すべて OK（api は 127.0.0.1 だけ、内側の生存、トークンなしは 401、Tunnel のユニットと接続、DNS が Tunnel を向く、公開 URL は Access のログインへ 302、公開 URL の API もログインなしでは届かない、チームの公開鍵） | 01:34 |
| EV-DB | 試用環境の DB | revision `0002`、`idempotency.request_hash` は NULL 可で追加。件数は配備前と同じ、操作ログの連鎖は正常（`audit_chain_broken() IS NULL`） | 01:34 |
| EV-HEALTH | 内側で `HEAD /`・`HEAD /healthz` | どちらも 200（修正前は 405）。`/healthz` は `{"status":"ok","board_version":2}` | 01:33 |
| EV-POST-BACKUP | 配備のあとの状態を、サーバーと同じ版の `/usr/lib/postgresql/16/bin/pg_dump` で取り直す（`mscb_preview_20261115T013906_postdeploy_pg16.dump`、形式 1.15、0600）。別の DB（`mscb_restore_check_20261115b`）へ `pg_restore` 16 で復元 | 終了コード 0、1.05 秒。件数（133・17・133・10・Idempotency 1）、revision `0002`、操作ログの連鎖が元と一致 | 01:39 |
| EV-RUNTIME | 配備後の api と worker のログ（01:33〜01:35） | api 8要求（200 が 6、401 が 2＝トークンなしの確認）、エラー 0。worker 3回とも `audit_chain_ok: true` | 01:35 |
| EV-BACKUP-TIMER | `scripts/backup_db.sh` を手で1回実行（ユーザーが置き場所・世代数を承認したあと） | 終了コード 0。`mscb_preview_daily_20261115T075416.dump`（115,250 バイト、34 表のデータ、PostgreSQL 16 の `pg_restore --list` で読める）。世代の整理は `tests/test_backup_rotate.py` | 07:54 |
| EV-CLEANUP | 復元を確かめた DB 2つ（`mscb_restore_check_20261115`、`…b`） | ユーザーの承認（2026-11-15）で削除。`mscb_preview` は変えていない | 07:50 頃 |

- 本番の状態: **Healthy（確認した範囲）**。ただし、ログインしたあとの主な流れ（戦い→申請→認定→点灯）は、試用環境では Agent が確かめていない（Access のワンタイム PIN は持ち主のメールに届き、Agent は人のアカウントを借りない）。同じ commit の流れは Preview の e2e と CI で確かめた。持ち主の画面での確認は人の受入 HA-02。
- 観測した時間は配備後の約3分で、継続的な健全性を保証するものではない。
- 戻し方: `deploy/native/deploy.sh --rollback`（`551dfb6` へ。DB の 0002 の列は残してよい）。

## 8. バックアップの定期実行の配備（2026-11-15）

対象: main `004c3ba6ee83a278b2c37e2387e97af50aced831`（#17〜#19 を含む）。置き場所・世代数・確認用 DB の削除・PR #17 のマージは、ユーザーが選択式の質問で承認（2026-11-15）。

| ID | 確認 | 結果 | 時点（JST） |
|---|---|---|---|
| EV-PRE-BACKUP-2 | 配備の直前に `scripts/backup_db.sh` | `mscb_preview_daily_20261115T081118.dump`、34 表のデータ | 08:11 |
| EV-DEPLOY-2 | `deploy/native/deploy.sh 004c3ba…` | 終了コード 0。`current` は `004c3ba`、`previous` は `baff168` | 08:11 |
| EV-TIMER | `systemctl --user list-timers mscb-backup.timer`、`is-enabled` | enabled。次回 2026-11-16 03:00:04（03:00 から最大5分ずらす設定で、今回は約4秒） | 08:11 |
| EV-UNIT | `systemctl --user start mscb-backup.service`（ユニットとして1回） | Result=success、終了コード 0、`mscb_preview_daily_20261115T081140.dump`（34 表）。daily は4世代（上限7） | 08:11 |
| EV-VERIFY-2 | `deploy/cloudflare/verify.sh` | 終了コード 0、9項目 OK。`HEAD /`・`HEAD /healthz` は 200 | 08:11 |
| EV-RUNTIME-2 | 配備後の api と worker のログ | api 6要求、5xx 0、エラー 0。worker `audit_chain_ok: true` | 08:12 |

- 定刻（03:00）の実行は、まだ観測していない（次回 2026-11-16 03:00:04）。失敗は `systemctl --user --failed` と `journalctl --user -u mscb-backup.service` で分かる。通知の仕組みはない。
- 復元を確かめた DB 2つは削除済み（EV-CLEANUP）。

## 9. 配備と配備後の確認（2026-11-17・#44 の画面仕上げ）

対象: `4e8d20c17b267c5048a5a3138ef6fcc9a9974af8`（#44 の画面仕上げと #45 の提案文書・データ品質の試験を含む。アプリの変更は #44 = `9e5f468` まで）。環境: 試用環境（`MSCB_ENV=preview`、`skill-crystal.mirai-dx-platform.com`）。配備の実施は、ユーザーが選択肢「1（配備まで進める）」を選んだことによる（2026-11-17）。PR #46（版表記の整合）は docs だけで、配備の対象ではない。

| ID | 確認 | 結果 | 時点（JST） |
|---|---|---|---|
| EV-PRE-BACKUP-3 | 配備の直前に `scripts/backup_db.sh`（PostgreSQL 16 の `pg_dump -Fc`） | `mscb_preview_daily_20261117T225130.dump`（0600、123,853 バイト、36 表のデータ）。daily の名前は7世代で消えるため、同じ内容を `mscb_preview_2026-11-17_2251_before_update.dump` に複製（0600）。下の復元は複製のほうで確かめた | 22:51 |
| EV-RESTORE-2 | 別の DB（`mscb_restore_check_20261117`）へ `/usr/lib/postgresql/16/bin/pg_restore --exit-on-error` | 終了コード 0、0.76 秒。件数は元と一致（人 12・操作ログ 44・灯の履歴 133・申請 133・版 3・結晶 74）、revision `0005`、35 表の所有者は `mscb_ops`、`audit_chain_broken()` は NULL。確認後に DB を削除 | 22:52 |
| EV-DEPLOY-3 | `deploy/native/deploy.sh 4e8d20c…` | 終了コード 0、10.5 秒。`current` は `4e8d20c`、`previous` は `0a53288`（戻し先） | 22:52 |
| EV-DB-2 | 試用環境の DB | revision `0005` のまま（#44・#45 は migration を足していない）、`audit_chain_broken()` は NULL | 22:53 |
| EV-VERIFY-3 | `deploy/cloudflare/verify.sh` | 9項目中 8 OK、1 NG（DNS の CNAME）。NG は Agent の shell に `MSCB_CF_API_TOKEN` が無く `dns_target.py` が鍵を読めないため。同じ内容を Cloudflare API で確認: `skill-crystal…` の CNAME は `11af1caf-0b34-4fb6-b0ba-46db1d862127.cfargotunnel.com`（proxied、2026-11-14 変更）で、動いている Tunnel `11af1caf…` と一致。公開 URL 302・公開 API 401 は OK | 22:53 |
| EV-HEALTH-2 | 内側の `GET /`・`GET /healthz` | どちらも 200。`/healthz` は `{"status":"ok","board_version":2}`。api は active（running）、NRestarts 0、起動 22:52:40 | 22:54 |
| EV-ASSET | 配信中の `index.html` と release の `web/dist/index.html` の sha256 | 一致（`77f5933c…`）。JS の束は `assets/index-pUM5VeAA.js`（配備前の `0a53288` は `assets/index-B0-c9_fk.js`）で、#44 の画面が配信されている | 22:53 |
| EV-RUNTIME-3 | 配備後の api と worker のログ（22:52:30〜22:54） | api 9要求（200 が 8、401 が 1＝トークンなしの確認）、5xx 0、エラー 0。worker は 22:53:56 に `{"sheets": 0, "sheet_timeouts": 0, "stale": 0, "audit_chain_ok": true}` で Result=success。`mscb-worker.timer`・`mscb-backup.timer` は active（バックアップの次回 03:02:26） | 22:54 |

- ログインしたあとの画面は、Agent が確かめていない（Access のワンタイム PIN は持ち主のメールに届き、Agent は人のアカウントを借りない）。人の確認が要る項目: 狭い画面の盤とパネル、見取り図の表の「—」（3名未満）、キーボードでの移動、iPhone の Safari・PC の Edge（HA-05 は #44 の版で受け直す）。
- 利用者への作業時間の案内（手順書 5.1）は、Agent からは送れない。人が行う。
- 観測したのは配備後の約2分で、継続的な健全性を保証するものではない。
- 戻し方: `deploy/native/deploy.sh --rollback`（`0a53288` へ。DB は `0005` のままで戻せる）。
- リリースの判断（6章）は **NOT READY** のまま。今回の配備は試用環境の更新であって、判定を変えるものではない。

## 10. 配備と段階の版の公開（2026-11-18・スフィア盤、視点の回転）

対象: main `5f25797`（#49 スフィア盤・共有技・点灯の前提ゲート・技術継承・スフィアシート）と `1dbf830`（#50 スフィアの視点の回転）。環境: 試用環境（`MSCB_ENV=preview`、`skill-crystal.mirai-dx-platform.com`）。配備は持ち主が `deploy/native/deploy.sh` を実行（2回）。

| ID | 確認 | 結果 | 時点（JST） |
|---|---|---|---|
| EV-DEPLOY-4 | `deploy/native/deploy.sh 5f25797` → `deploy/native/deploy.sh 1dbf830` | どちらも `deployed <sha>…`。`current` は `1dbf830`、`previous` は `5f25797`（戻し先） | 16:20 |
| EV-DB-3 | 試用環境の DB | migration `0006`（`crystal_section` と `person.career_horizon_years`。追加だけ）が、配備時の `alembic upgrade head` で適用 | 16:20 |
| EV-HEALTH-3 | 内側の `GET /healthz` | 200、`{"status":"ok","board_version":3}`（公開前は 2） | 16:29 |
| EV-UNIT-3 | `systemctl --user` | `mscb-api` active（起動 16:20:37、NRestarts 0）、`mscb-worker.timer`・`mscb-backup.timer` active | 16:29 |
| EV-ASSET-2 | 配信中の `index.html` と JS の束 | `assets/index-Bbi55pj0.js`（sha256 の先頭 `376b9929c2a3400b`）。束の中に「視点を戻す」「矢印キーでも回せます」「スフィアシート」「技術継承」「専門性の深まり」を含む | 16:29 |
| EV-PUBLISH-1 | 段階の版 3 の公開 | 持ち主の指示により、Access にログインした持ち主の画面を Agent が Playwright で操作。版 3 は draft → pending → approved → published、`board_version` が 3 に | 16:27〜16:28 |
| EV-UI-1 | 公開後の実画面（同じセッション） | Lv1「型枠の構成と部材名称」を選ぶと、Lv2「支保工の荷重の流れ」「せき板と締付け金物の選定」「型枠の組立と精度管理」が下の層に出る。Lv2 を選ぶと結晶の書に「前提の技」（Lv1 基本・灯 3 / 4・✓ 満たしている）が出る | 16:28 |

- **方針からの例外（記録）**: これまで「Agent は人のアカウントを借りない」としてきた。今回は持ち主が「Playwright で対応」と明示し、ワンタイム PIN を持ち主から受け取って、持ち主のアカウントの画面を Agent が操作した。**公開するという判断は持ち主のもの**で、操作だけを代行した。同じ扱いを既定にしない（次回も、持ち主の明示の指示と PIN の受け渡しを要する）。
- ログインは Cloudflare Access の One-time PIN。Agent は持ち主のメールを受け取れないため、PIN は持ち主から聞いた。セッションは Agent の Playwright の中だけにあり、持ち主のブラウザには残していない。
- 戻し方: 画面は `deploy/native/deploy.sh --rollback`（`5f25797` へ）。**版 3 の公開は DB の状態**なので配備の戻しでは戻らない。盤を前の版に戻すときは「管理」→「盤の版」→「版 2 に戻す」（新しい版として記録される）。
- 段階を持つのは 21 技（型枠・支保工 11＋コンクリート施工 10）。残り 48 技は Lv1 に置かれる（専門者確認待ち）。
- 観測したのは配備後の約9分で、継続的な健全性を保証するものではない。
