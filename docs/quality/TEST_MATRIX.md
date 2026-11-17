# 要求と試験の対応（TEST_MATRIX）

要求（要件定義書 MSCB-REQ-001 と 2026-11-17 の追補、AI機能詳細設計書 MSCB-AI-001）ごとに、リスク、試験、自動化、関門、最新の証拠を対応づける。
**計画だけの試験と、実装・実行済みの試験を分けて書く。** 状態の言葉: 実行済み（PASS）／未実施（NOT_RUN）／BLOCKED／対象外（NOT_APPLICABLE、理由つき）／計画。

- 段: U=単体、D=データ品質、I=結合（API と DB）、E=E2E、S=静的・依存・秘密、M=手動、AE=AI の評価（規則）、LA=実API の評価
- リスク: H/M/L（[TEST_STRATEGY](TEST_STRATEGY.md) 2章）。必須: R=リリースの必須条件、—=参考
- 証拠: [TEST_EVIDENCE](TEST_EVIDENCE.md) の ID。CI はすべて PR と main への push で毎回回る（Frequency=PR）

## 1. 機能（FR）

| 要求 | リスク / 起こりうる失敗 | 試験（ID・場所） | 段 | 状態 | 必須 | Gate | 証拠 |
|---|---|---|---|---|---|---|---|
| FR-BD-01 盤の表示 | M / 版の結晶が欠ける・座標がずれる | `test_board_v1_matches_sample`、`web/tests/layout.test.ts` | I・U | PASS | R | 2・4 | EV-CI |
| FR-BD-02〜04 灯・操作・演出 | M / 灯の明るさが実際の灯と違う | e2e ①（`aria-label` の灯の数）、e2e ⑤（幅390） | E | PASS | R | 4 | EV-CI |
| FR-BD-05 盤の版 | H / 版を戻すと灯の履歴が消える | `test_tc13_publish_next_version_and_roll_back` | I | PASS | R | 2 | EV-CI |
| FR-ER-01〜04 盤の更新 | H / 承認済みの版が公開できず止まる・不正な結晶が入る | `test_change_item_rules`、`test_add_item_is_checked_when_added`、`test_crossing_drafts_stop_with_a_clear_message` | I | PASS | R | 2・5 | EV-CI、EV-F3 |
| FR-BK-01・02 技師の書 | M / 経営・WG に個人の灯が見える | `test_role_limits_hide_functions`、e2e「役割にない機能は出さない」 | I・E | PASS | R | 5 | EV-CI |
| FR-WS-01〜04 導きの線 | M / 読み取れない入力に線を出す | `test_tc15_wish_rule_fallback_and_ai_switch`、`test_wish_masks_personal_info_before_ai` | I | PASS（規則） | R | 2・7 | EV-CI |
| FR-BT-01〜08 現場の戦い | H / 計算の誤り・灯0の技が使える・未確認の版で戦える | `test_tc09_damage_matches_table`（早見表）、`test_focus_bands`、`test_battle_rules_on_server`（止めた位置の境界を含む）、`test_flow_battle_request_certify_light`、e2e ①② | U・I・E | PASS | R | 2・4 | EV-CI、EV-STOP |
| FR-BT 集中の輪の設定 | L / 別タブで設定を変えると技が使えない | e2e「別のタブで集中の輪を入れても…（F-5）」 | E | PASS | — | 4 | EV-F5 |
| FR-MT-01・02 師匠を探す | M / 取り下げた人が検索に残る | `test_tc16_mentor_search_and_withdraw` | I | PASS | R | 5 | EV-CI |
| FR-MT-03、FR-SP、FR-AD-06、FR-ED | — | （MVP の機能。PoC の範囲外） | — | 対象外（PoC 範囲外） | — | — | poc-status.md |
| FR-RT-01〜05 認定の儀 | H / 担当でない人・本人・エージェントが灯をともす、二重にともる | `test_m4_only_assigned_people_can_certify`、`test_tc07_*`、`test_tc04_agent_forbidden_operations`、`test_practice_request_goes_to_supervisor`、`test_return_and_reapply`、Idempotency（`test_idempotency.py`）、e2e ① | I・E | PASS | R | 2・5 | EV-CI、EV-F6 |
| FR-RT 認定票の時間切れ | M / 認定票がないまま止まる | `test_sheet_timeout_moves_to_waiting_without_sheet`（10分） | I | PASS | R | 6 | EV-CI |
| FR-RT 確認待ちの風化の印 | L / 長く放置された申請に気づけない | `test_mark_stale_boundary`（14日の前後、操作ログ、付け直さない） | I | PASS | — | 6 | EV-CI |
| FR-MP-01〜03 見取り図 | H / 5名未満や少人数のセルで個人が分かる | `test_tc14_map_hides_individuals`、`test_agent_map_respects_min_people`、`test_map_matrix.py`（少人数のセルは人数を出さない） | I | PASS | R | 5 | EV-CI |
| FR-AD-01 役割の付与 | H / 役割の型違いで 500、権限のない人が付与できる | `test_admin_shapes_are_422`、`test_role_limits_hide_functions` | I | PASS | R | 5 | EV-F4 |
| FR-AD-02 同意 | H / 同意の前に盤が使える | `test_consent_required_before_board` | I | PASS | R | 5 | EV-CI |
| FR-AD-03 操作ログ | H / 拒否が記録に残らない・連鎖が切れる | `test_audit_chain_*`、`test_denied_is_logged_even_with_nan`、`test_denied_target_is_bounded` | I | PASS | R | 5・6 | EV-F1 |
| FR-AD-04 AI の停止 | M / 止めても AI が動く | `test_tc15_*`、`test_switch_off_uses_rule_and_logs`、`test_global_switch_off`、e2e ④ | I・U・E | PASS | R | 6・7 | EV-CI |
| FR-AD-05 誤りの報告 | L | `test_reports` | I | PASS | — | 4 | EV-CI |
| FR-BD-06 本部タブと領域の切替 | M / タブと盤の領域が食い違う・技のない本部で壊れる | `test_sections_payload`、e2e「本部タブを切り替えると、盤の領域も切り替わる」 | I・E | PASS | R | 4 | EV-CI |
| FR-BD-07 技術段階と前提の表示 | M / 段階と半径が食い違う・前提線が読めない | `web/tests/layout.test.ts`（段階の半径）、画面の目視 | U・M | PASS（配置）、見た目は NOT_RUN | R | 4 | EV-CI |
| FR-BD-08 技術段階と前提を版に持つ | H / 版ごとに段階・前提が残らない・版1と公開版が混ざる | `test_stage_pilot.py` | I | PASS | R | 2 | EV-CI |
| FR-BT-09 前提の灯による挑戦の制限 | H / 前提を飛ばして挑める・理由が出ない | `test_battle_prereq.py` | I | PASS | R | 2 | EV-CI |
| FR-BT-10 本部ごとの戦いの規則 | M / 別の本部の規則で認定する | `test_battle_profile.py` | I | PASS | R | 2 | EV-CI |
| FR-MP-04 本部×段階と所属本部×段階 | H / 個人が分かる・所属本部と技の本部を取り違える | `test_map_matrix.py`、`test_tc14_map_hides_individuals`（仮データ時は出さない） | I | PASS | R | 5 | EV-CI |
| FR-AD-07 人の所属本部 | M / 所属本部の設定が効かない・不正な本部を受け付ける | `test_ops_grant_access.py` | I | PASS | R | 5 | EV-CI |

2026-11-17 の追補（FR-BD-06〜08、FR-BT-09・10、FR-MP-04、FR-AD-07）を追加した。要件定義書 V1.0 の追補に対応する。

## 2. セキュリティ（SEC）

| 要求 | リスク | 試験 | 段 | 状態 | 必須 | 証拠 |
|---|---|---|---|---|---|---|
| SEC-01 入口を通らない経路がない | H | api は 127.0.0.1 だけで待ち受ける（`verify.sh`）。トークンのない要求は 401 | M・I | PASS（配備のたび） | R | EV-VERIFY |
| SEC-02 トークンの検証 | H | `test_tc02_*`（期限切れ・別の AUD・改ざん・HS256 すり替え・alg=none） | I | PASS | R | EV-CI |
| SEC-03 役割のない人に見せない | H | `test_tc03_*`、`test_person_without_role_is_not_registered`、e2e「登録のない人」 | I・E | PASS | R | EV-CI |
| SEC-04 個人の灯は担当だけ | H | `test_role_limits_hide_functions`、`test_m4_*` | I | PASS | R | EV-CI |
| SEC-05 エージェントの禁止（API と DB） | H | `test_tc04_*`、`test_tc05_*`、`test_agent_cannot_write_human_tables`、`test_agent_with_widened_operations_still_cannot_certify` | I | PASS | R | EV-CI |
| SEC-06 追記のみ | H | `test_tc06_*`、`test_app_roles_cannot_delete` | I | PASS | R | EV-CI |
| SEC-07 人の文脈だけ | H | `policy.HUMAN_ONLY` の試験（`test_agent_with_widened_operations_still_cannot_certify`: アカウントの表に操作を足しても、認める操作は人の文脈だけ） | I | PASS | R | EV-CI |
| SEC-08 使い道の制限 | M | 見取り図・師匠検索に専攻・経験を出さない（`test_tc16_*`） | I | PASS（一部。画面の文言は人の確認） | R | EV-CI |
| SEC-09 秘密の置き場 | H | gitleaks（CI）、`.gitignore`、秘密は `~/.config/mscb/*.env`（0600） | S | PASS | R | EV-CI |
| SEC-10 兼務の確認 | M | `test_audit_view_and_dual_duty` | I | PASS | — | EV-CI |
| 入力の検査（全 API） | M / 形の違う本文で 500、状態が変わる | `test_input_validation.py`（16件）、`test_malformed_ids_are_422_not_500` | I | PASS | R | EV-F1〜F4 |
| CSRF・ヘッダー | M | `test_write_requires_csrf_header_and_origin`、`test_security_headers` | I | PASS | R | EV-CI |
| 依存の脆弱性 | H | `npm audit --audit-level=high`、`pip-audit` | S | PASS | R | EV-CI |

## 3. AI（AR・AI-01〜10）と登録の照合

製品の AI はすべて ai-port（`ai_port/__init__.py`）を通る。登録（呼び出し元）は `api/mscb/wish.py` の `ai_port.run(feature="wish")` の1か所だけ。

| ID | 機能 | 実装と登録 | 提供元 | 試験（Mock・規則） | 実API | 状態 |
|---|---|---|---|---|---|---|
| AI-01 | 導きの線 | 実装（ai-port 経由、規則に切り替え） | none | `test_tc15_*`、`ai_port/tests`、評価セット `input_check_v1`（30件）・`wish_output_check_v1`（18件） | **BLOCKED**（O-04・O-21、鍵なし） | 規則部分 PASS／実API BLOCKED |
| AI-02 | 助言と解説 | 未実装（PoC の設計にあるが、提供元が決まるまで作らない） | — | — | BLOCKED | 未実装（PoC 合格条件⑤は判断待ち） |
| AI-03 | 言葉の取り出し | 未実装（MVP） | — | — | — | 対象外（MVP） |
| AI-04 | 認定票 | 規則で実装（worker、生成AIを使わない） | 規則 | `test_flow_battle_request_certify_light`（推奨「妥当」）、`test_sheet_timeout_*` | 対象外（生成AIを使わない設計） | PASS |
| AI-05 | 種の汲み上げ | 未実装（MVP） | — | — | — | 対象外（MVP） |
| AI-06 | 戦いの下書き | エージェントの下書きの受け口だけ（`/agent/battle-defs`）。生成AIは未接続 | — | `test_agent_drafts_battle_and_expert_confirms`、`test_agent_sheet_and_battle_shapes_are_422` | BLOCKED | 受け口 PASS／生成 未実装 |
| AI-07 | 盤の更新案 | エージェントの下書きの受け口だけ（`/agent/board/changes`） | — | `test_change_item_rules` ほか | BLOCKED | 受け口 PASS／生成 未実装 |
| AI-08 | 判定基準の下書き | 未実装 | — | — | BLOCKED | 未実装 |
| AI-09・10 | 所見・取り込み | 未実装（MVP） | — | — | — | 対象外（MVP） |
| AR-01〜02 | エージェントは専用アカウント、禁止操作 | 実装 | — | SEC-05 と同じ | — | PASS |
| AR-03 | 個人情報を AI に入れない | 実装（入力の検査とマスク） | — | `test_wish_masks_personal_info_before_ai`、評価セット | — | PASS（規則） |
| AR-09 | AI が使えなくても動く | 実装 | — | `test_tc15_*`、`test_unavailable_provider_falls_back` | — | PASS |
| AR-10 | 合格した版だけを見せる | 評価セットの仕組みは用意。実API の評価は未実施 | — | `test_evals.py` | BLOCKED | PENDING |

- Agent 間の連携: 製品内のエージェントは worker（`mscb-worker`、規則のプログラム）1つで、生成AIの Agent どうしの連携や Orchestration はない → **対象外（根拠: `worker/mscb_worker/tasks.py`、AI機能詳細設計書 3章の PoC の範囲）**。
- 登録済みの AI Skill: 製品に Skill の登録の仕組みはない → **対象外**。
- 件数の照合: 設計書の AI 機能 10件 = 実装（規則で動く）2件（AI-01・AI-04）＋受け口だけ 2件（AI-06・AI-07）＋未実装 2件（AI-02・AI-08）＋MVP で対象外 4件（AI-03・05・09・10）。実API の評価は 0件実施（BLOCKED）。

## 4. 非機能（NFR）

| 要求 | 試験 | 状態 | 必須 | メモ |
|---|---|---|---|---|
| NFR-01 盤の表示 3秒（iPhone） | TC-17（実機） | NOT_RUN | R | 実機と社内の回線が必要（人の確認） |
| NFR-02 毎秒30コマ | — | NOT_RUN | — | 実機の計測が必要 |
| NFR-03 API の応答 | — | NOT_RUN | — | 計測の方法は未整備。PoC は 3名 |
| NFR-04 AI の応答 10秒 | 時間切れで規則に切り替える仕組み（ai_timeout_s） | 実API が無いため NOT_RUN | — | |
| NFR-05 使える時間 | — | NOT_RUN | — | 監視は verify.sh を手で回すだけ |
| NFR-07 バックアップ 24時間 | `mscb-backup.timer`（毎日 03:00、`scripts/backup_db.sh`、7世代）、`tests/test_backup_rotate.py`（世代の整理） | 仕組みは PASS（手動で1回実行し、読めることを確認）。timer の定刻の実行は配備後の観測待ち | R | 置き場所・世代数は 2026-11-15 にユーザーが承認。オフサイトは未決（EV-BACKUP-TIMER） |
| NFR-08 復旧 1営業日 | 別 DB への復元の手順 | 手順の確認のみ | R | RTO は未計測 |
| NFR-09 ブラウザ | Chromium の e2e | Safari・Edge は NOT_RUN | R | |
| NFR-11 データの登録だけで変更 | 種データの検査（データ品質） | PASS | — | |

## 5. データ品質

| 対象 | 試験 | 状態 | 備考 |
|---|---|---|---|
| 盤・戦い・規則・導きの線の対応表・試験用の人物 | `tests/data_quality/test_seed_data.py`（13件） | PASS | 番号のつながり、値の範囲、架空の人物（`.example.invalid`） |
| 「学ぶこと」の欠け | `test_empty_learn_does_not_grow` | PASS（Warning 33件） | 元のサンプルに文がない。AI-08 の下書き→専門者の承認で埋める予定 |
| 見取り図の仮データ | `test_demo_lights_and_map_reference_board` | PASS | 盤にない結晶はサンプル由来で、取り込みで読み飛ばす |
| 管理・営業の技の内容（提案） | `tests/data_quality/test_proposal_content.py` | PASS | 提案。まだ盤・DB に入れない。番号・段階・前提を検査 |
| 全69件の段階と前提（提案） | `tests/data_quality/test_all_stages_proposal.py` | PASS | 21件のパイロットと48件の提案を合わせて69件。専門者確認待ち |
| 管理・営業の戦いと認定者・上司（提案） | `tests/data_quality/test_proposal_battles.py`（7件） | PASS | 提案。技6・構え3・4分野の認定者を検査。まだ盤・DB に入れない |

## 6. 高リスクで未検証のもの（見える化）

| 項目 | 理由 | 次の一手 |
|---|---|---|
| 実API の AI の評価（AI-01・02・06・08） | 使う生成AIが未決（O-04・O-21）、鍵なし | 決まったら ai-port に提供元を入れ、評価セットを実API で回す |
| PoC 合格条件⑤（AI の解説の採点）・⑥（判断シートの合格ライン） | 人の判断（O-01） | AX WG の回答 |
| バックアップのオフサイトへの写し | 置き場所が同じサーバー（USB HDD）だけ | 置き場所の判断（未決） |
| NFR-01・09（iPhone の Safari、Edge） | 実機が必要 | 人の受入で確かめる |
| 公開サイトでの持ち主の 戦い→申請 | 利用者の操作が必要（Agent は人のアカウントを借りない） | 人の受入 HA-02 |
