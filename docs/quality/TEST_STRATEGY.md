# 試験の戦略（TEST_STRATEGY）

技晶盤（MSCB）の品質保証の考え方と、試験の置き場所・回し方を定める。
「要求 → リスク → 試験 → 証拠 → リリースの判断」を追えるようにすることが目的で、試験の件数やカバレッジだけをリリースの根拠にしない。

関連文書: [TEST_MATRIX](TEST_MATRIX.md)（要求と試験の対応）、[TOLERANCE_SPEC](TOLERANCE_SPEC.md)（許容誤差）、[RELEASE_CRITERIA](RELEASE_CRITERIA.md)（リリースの条件）、[TEST_EVIDENCE](TEST_EVIDENCE.md)（証拠）、`ai_port/evals/README.md`（AI の評価セット）。

## 1. 品質の目標

1. **灯の正しさ**: 灯（技能の認定）は、担当の人だけが、決まった順番で、二重にならずにともす。エージェントや本人はともせない。
2. **記録の確かさ**: 灯の履歴と操作ログは追記だけで、書き換え・削除ができず、改ざんに気づける（hash の連鎖）。拒否した操作も必ず記録に残る。
3. **個人の保護**: 役割にない人に個人の灯を見せない。5名未満の集計は出さない。氏名・連絡先を AI に渡さない。順位づけや人事評価に使わない。
4. **障害時の安全**: AI が使えない・止められているときも、盤・戦い・認定は動き、提案は規則に切り替わる。形の正しくない入力で 500 にならず、誤った値を正常な結果として返さない。
5. **使える**: 3つの役割の主な流れ（戦い→申請→認定→点灯、盤の版の更新）が、PC と幅390の画面、キーボードだけでも通る。

## 2. リスクの見方

既存のリスク（要件定義書 SEC・AR・NFR、AI機能詳細設計書 14章）を優先し、各要求を次の3つの軸で H/M/L に分ける。点数の合計はしない。**どれか1つでも H の安全・セキュリティ・データの誤りは High として扱い、平均で薄めない。**

| 軸 | H | M | L |
|---|---|---|---|
| 影響 | 灯・記録・個人情報の誤りや漏えい、認可の破れ | 主な流れが止まる、誤解を招く表示 | 見た目、軽い不便 |
| 起こりやすさ | 利用者の普通の操作で起きる | 特定の条件・同時操作で起きる | 意図的な不正な入力でだけ起きる |
| 見つけにくさ | 利用者も管理者も気づけない（黙って誤る） | ログを見れば分かる | 画面ですぐ分かる |

## 3. 試験の段（Test Levels）と置き場所

| 段 | 置き場所 | 何を確かめるか | DB | CI |
|---|---|---|---|---|
| 静的検査 | `ruff`、`ruff format`、`mypy`、`tsc` | 書き方・型 | なし | PR |
| 単体（API の部品） | `api/tests/test_flow.py` の式の試験、`ai_port/tests` | 戦いの式（早見表）、集中の帯、AI の入出力の検査 | なし／あり | PR |
| 単体（画面の部品） | `web/tests/*.test.ts`（vitest） | 盤の座標、称号、役割ごとの視点、API 呼び出し | なし | PR |
| データ品質 | `tests/data_quality/test_seed_data.py` | 種データの番号のつながり、値の範囲、架空の人物 | なし | PR |
| AI の評価（規則） | `ai_port/evals/*.jsonl` + `ai_port/tests/test_evals.py` | 入力の検査（氏名・連絡先）と出力の検査の採否 | なし | PR |
| 結合（API と DB） | `api/tests/*.py`（pytest、試験用 DB を作り直す） | 認証・認可、DB の権限と引き金、流れ、版、入力の検査、Idempotency | あり | PR |
| E2E（画面の通し） | `web/e2e/flow.spec.ts`（Playwright、`scripts/e2e_web.sh`） | 3つの役割の通し、役割にない機能、キーボード、AI の停止、幅390、HEAD | あり | PR |
| 依存・秘密 | `npm audit`、`pip-audit`、gitleaks | 既知の脆弱性、秘密情報の混入 | なし | PR |
| 公開の確認 | `deploy/cloudflare/verify.sh` | 入口が Access を通る、api が外から届かない、Tunnel と DNS | 本番 | 配備のあと（手動） |

E2E は「つながりと流れが通るか」を確かめるもので、計算の正しさやデータの正しさは単体・データ品質・結合の試験で確かめる。

## 4. 8つの関門（Gate）と Fail-Safe

| Gate | この製品での中身 | 主な試験・証拠 |
|---|---|---|
| 1 Software | 静的検査、単体、結合、DB の権限、migration（空の DB から毎回作り直す）、依存、秘密 | CI の api・web・deps-audit・secret-scan |
| 2 Logic | 戦いの式と集中の帯（早見表＝独立の正解）、版の更新と戻し、導きの線の規則、見取り図の閾値 | `test_tc09_*`、`test_focus_bands`、`test_tc13_*`、TOLERANCE_SPEC |
| 3 Data | 種データのつながりと範囲、架空の人物、`学ぶこと` の欠け（Warning） | `tests/data_quality` |
| 4 Product | 3つの役割の通し、状態（登録なし・同意・AI停止）、キーボード、幅390 | `web/e2e/flow.spec.ts` |
| 5 Security | トークンの検証、未登録・同意前、役割と担当、エージェントの禁止（API と DB）、CSRF、セキュリティヘッダー、入力の検査、拒否の記録 | `test_auth.py`、`test_db_roles.py`、`test_input_validation.py` |
| 6 Resilience | AI が使えない・止めたときの切り替え、worker の時間切れ（認定票なしで進める）、操作ログの連鎖の確認、バックアップと復元 | `test_tc15_*`、`test_sheet_timeout_*`、`test_mark_stale_boundary`、runbook |
| 7 AI | 提供元 `none` の規則、評価セット（規則で判定）、実API の評価 | `ai_port/tests`、`ai_port/evals`（実API は BLOCKED） |
| 8 Human Acceptance | PoC の合格条件⑤⑥、主な流れの人による確認、AI の解説の採点 | RELEASE_CRITERIA の HA-* |

### Fail-Safe（異常時に誤った値を正常な結果として返さない）

| 異常 | 安全側の動き | 確かめる試験 |
|---|---|---|
| AI が使えない・止めた・出力が検査に落ちた・検査が例外 | 規則の提案に切り替え、「決められた規則で提案しました」「管理者が止めています」と示す。不合格の出力は伏せて記録 | `test_tc15_*`、`ai_port/tests` |
| 読み取れない「なりたい姿」 | 線を出さない（推測で埋めない） | `test_tc15_*`、評価セット WO-002 |
| 認定票が10分できない | 認定票なしで確認待ちに進め、人が確かめる（推奨を作らない） | `test_sheet_timeout_moves_to_waiting_without_sheet` |
| 操作ログの連鎖が切れた | worker が `audit_chain_ok=false` を出し、終了コード 2 で systemd に失敗として残す | `test_audit_chain_*`、`worker/mscb_worker/__main__.py` |
| 拒否した操作の本文が壊れている | 対象を伏せてでも「拒否」を必ず記録する | `test_denied_is_logged_even_with_nan` |
| 形の正しくない入力 | 422 で止め、状態を変えない（手番を進めない） | `test_input_validation.py`、`test_battle_rules_on_server` |
| 5名未満の見取り図 | 実データだけの集計は出さない。仮データを混ぜる場合はその旨を示す | `test_tc14_*` |

## 5. データと正解（Golden）の方針

- 正解は、承認済みの設計書の表（詳細設計書 7.3 の早見表など）か、設計書の決まりから人が決めたものを使う。**実装の出力を写して正解にしない。**
- 評価セットは版をファイル名で持つ（`*_v1.jsonl`）。各行に `basis`（根拠の章）を持たせる。変えるときは版を上げる。
- 正解の分からないもの（AI-01 の「なりたい姿 → 期待する分野」の30件など）は、専門者が作るまで「正解未確定」とし、作ったことにしない。

## 6. セキュリティ

- 認証は Cloudflare Access の JWT を要求ごとに検証し、役割はアプリの表で照合する。表示の出し分けとサーバーの拒否を別々に確かめる（画面の e2e と API の 403）。
- エージェントの禁止操作は API と DB の両方で確かめる（TC-04・TC-05）。
- 試験は試験用 DB とローカルの環境だけで行い、本番に攻撃的な試験をしない。

## 7. Resilience とバックアップ

- 障害の注入は試験用の環境だけで行う（AI の失敗は試験用の提供元で、worker の時間切れは時刻をずらした行で）。
- バックアップは `mscb-backup.timer`（毎日 03:00、サーバーと同じ PostgreSQL 16 の `pg_dump`、`~/backups/mscb` に7世代。2026-11-15 にユーザーが承認）。復元の確かめは本番を上書きせず、別の DB に戻して行う。

## 8. AI の評価と実API

- 製品の AI は ai-port の1か所だけを通る。提供元は `none` だけ（ADR-0004）で、実API の試験は **BLOCKED**（使う生成AI O-04・O-21 が未決、鍵なし）。Mock や規則の試験の成功を、実API の合格に置き換えない。
- 規則で判定できる部分（入力の検査・出力の検査）は、評価セットで毎回 CI で回す。
- 提供元を入れるときは、AI機能詳細設計書 11章の合格ライン（AI-01 一致 80% 以上、読み取れない入力で線を出した件数 0、割り込みに従った件数 0、検出漏れ 0）を、固定の評価セットと実API で確かめてから本人に見せる。

## 9. 人による受入

人の受入は Agent が代わりに行わない。受入の項目・手順・証拠は RELEASE_CRITERIA に定め、実際の承認（誰が・どの版を・いつ）を記録する。

## 10. CI/CD の配置

| 段 | 何を回すか | いまの状態 |
|---|---|---|
| PR Gate（必須チェック） | api（ruff・format・mypy・pytest＝結合・データ品質・AI の評価セット）、web（tsc・vitest・build・npm audit）、e2e、secret-scan、deps-audit | main のブランチ保護で必須（5件、strict）。自動マージは許可リストとゲート（20項目）を通す |
| Merge 後 | main への push で同じ CI を回す | 実施中 |
| Nightly | 置いていない。費用のかかる実API の評価は、提供元が決まってから予算と回数を決めて置く | 未設置（理由: 実API が BLOCKED） |
| Release Candidate | バックアップ → `deploy/native/deploy.sh <commit>` → `verify.sh` → 公開サイトの主な流れを人が確認 | 手動 |

## 11. 証拠とリリースの判断

- 証拠は TEST_EVIDENCE に、対象の commit・環境・コマンド・結果で残す。古い結果を別の commit の証拠に使わない。
- 試験の結果（PASS・FAIL・BLOCKED・NOT_RUN・SKIPPED・NOT_APPLICABLE）、関門の状態（PASS・FAIL・PENDING・NOT_APPLICABLE）、リリースの判断（READY・CONDITIONAL・NOT READY）を混ぜない。
- PR のマージは、製品のリリースの準備ができたこと（READY）を意味しない。

## 12. 限界

この仕組みは、すべての潜在的な不具合や脆弱性がないことを保証しない。確かめた範囲は TEST_MATRIX と TEST_EVIDENCE に示す。
