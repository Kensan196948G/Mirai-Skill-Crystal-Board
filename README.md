<p align="center">
  <img src="docs/readme/hero.svg" width="100%" alt="技晶盤 — みらい建設スキルツリー。星空の盤に結晶が並び、灯がともっていく">
</p>

<p align="center">
  <b>技を結晶に見立てた盤に、学んだ技を「灯」としてともしていく。</b><br>
  若手は何を学べばよいかが分かり、ベテランの経験は会社に残り、会社は技の偏りを見渡せる。
</p>

<p align="center">
  <a href="https://skill-crystal.mirai-dx-platform.com/explainer/index.html">🎧 かんたん解説（音声つき）</a> ·
  <a href="https://skill-crystal.mirai-dx-platform.com">🔮 技晶盤をひらく（Cloudflare Access）</a> ·
  <a href="docs/sample/">🕯️ オフラインサンプル V2.0</a><br>
  <a href="docs/design/">📜 設計書</a> ·
  <a href="docs/guide/">📖 アルティマニア V2.0</a> ·
  <a href="docs/runbook/">🛠️ 運用・管理手順書</a>
</p>

<p align="center"><img src="docs/readme/divider.svg" width="100%" alt=""></p>

## 🧭 あなたはどれ？（読者別の入口）

<table>
<tr><th></th><th>あなた</th><th>ここから読む</th><th>分かること</th></tr>
<tr><td align="center">🏗️</td><td><b>現場管理者・代理人・所長</b></td><td><a href="#-盤のなかの機能">現場の戦い／認定の儀</a></td><td>若手の技を現場で育て、<b>認める側</b>として灯をともす</td></tr>
<tr><td align="center">🔬</td><td><b>技術者・研究者</b></td><td><a href="#-盤のなかの機能">スフィア盤／こうなりたい</a>・<a href="docs/design/">設計書</a></td><td>技の前提のつながり、規則による認定票、AI の使い方</td></tr>
<tr><td align="center">📈</td><td><b>経営層</b></td><td><a href="#-盤のなかの機能">技術の見取り図／技術継承</a></td><td>技の偏りと、<b>あと何年で途絶えるか</b>を人数で見る</td></tr>
<tr><td align="center">💻</td><td><b>IT・DX推進担当者</b></td><td><a href="#-盤の約束">盤の約束</a>・<a href="deploy/cloudflare/">公開の手順</a>・<a href="docs/runbook/">運用手順書</a></td><td>認証、権限、改ざん検出、運用と復旧の手順</td></tr>
<tr><td align="center">🏢</td><td><b>本社・支店の内勤管理者</b></td><td><a href="#-盤のなかの機能">管理／盤の版</a>・<a href="docs/runbook/">運用手順書</a></td><td>役割と認定者、盤の更新、AI の停止スイッチ</td></tr>
</table>

> 🎧 **[かんたん解説](https://skill-crystal.mirai-dx-platform.com/explainer/index.html)** は、左のメニューで項目と読者（上の5つ）を選ぶと、右に絵・表・動く図が固定表示されます（スクロールなし）。最初にタイトルと短い概要を読み上げ、話に合わせて右の画面が切り替わります。収録した女性の声（七海）で読み上げ、声の進みに合わせてポインタが対象を指します。どのブラウザーでも同じ声で鳴り、速さは変えられます。クリックすると Cloudflare Access のログイン（One-time PIN）のあと、そのまま開きます。画面の上の「🎧 解説」ボタンからも開けます。ソースは [web/public/explainer/](web/public/explainer/) です（GitHub 上でファイルを開いても、ソースが見えるだけで動きません）。

## 🕯️ 灯がともるまで

<p align="center"><img src="docs/readme/flow.svg" width="100%" alt="戦う、申請する、専門者が認める、灯がともる"></p>

1. 若手技師が、盤の **現場の戦い** で魔物（現場の不具合）に挑みます。構えに合った技を選び、集中の輪で力を乗せます。
2. 勝った記録を添えて **認定を申請** します。勝っただけでは、灯はともりません。
3. worker が規則で **認定票** をまとめます（推奨は判断の材料です）。担当の **専門者・上司が認めた** ときだけ、灯の履歴に追記されます。
4. 本人の盤で **結晶が光り、音が鳴ります**。

<p align="center"><img src="docs/readme/lights.svg" width="100%" alt="4つの灯: 知識、実践経験、技能、指導能力"></p>

## 🤝 だれが何をするか

```mermaid
flowchart LR
  Y["🎓 若手技師"] -- "戦う・申請する" --> B(("🔮 盤"))
  W["⚙️ worker"] -- "認定票をまとめる（規則）" --> E["🧑‍🏫 専門者・上司"]
  E -- "認めたときだけ、灯が履歴に追記" --> B
  AI["🤖 AI"] -. "推奨するだけ（灯はともせない）" .-> E
  B -- "人数の集計だけ" --> X["📈 経営・WG"]
  A["🛠️ 管理者"] -- "役割・盤の版・AI の停止" --> B
```

| | 役割 | できること | できないこと |
|:-:|---|---|---|
| 🎓 | 若手技師 | 戦う、申請する、自分の盤を見る | 自分の申請を自分で認める |
| 🧑‍🏫 | 専門者・上司 | 確かめて認める／理由を添えて差し戻す | 前提の灯が足りない申請を通す |
| 📈 | 経営・WG | 人数の集計を見る | 個人の盤・順位・比較を見る |
| 🛠️ | 管理者 | 役割、認定者、盤の版、AI の停止スイッチ | 灯の履歴を書き換える |
| 🤖 | AI | 推奨を出す | 灯の確定、役割・同意・公開設定の変更、削除 |

## ✨ 盤のなかの機能

| | 機能 | ひとことで | 主な読者 |
|:-:|---|---|:-:|
| <img src="docs/readme/icons/board.svg" width="40" alt=""> | **スフィア盤／平面の盤** | 技を結晶で並べ、前提の線でつなぐ。回して見られる | 🔬 🏗️ |
| <img src="docs/readme/icons/book.svg" width="40" alt=""> | **技師の書・スフィアシート** | 自分の灯、称号、次の一手（本人だけに見える） | 🔬 🏢 |
| <img src="docs/readme/icons/wish.svg" width="40" alt=""> | **こうなりたい** | なりたい姿から、取る技と順番を示す | 🔬 |
| <img src="docs/readme/icons/battle.svg" width="40" alt=""> | **現場の戦い** | 現場の不具合を魔物に見立てた練習 | 🏗️ |
| <img src="docs/readme/icons/mentor.svg" width="40" alt=""> | **師匠を探す** | 技の言葉から、相談先を最大3名 | 🏗️ |
| <img src="docs/readme/icons/rite.svg" width="40" alt=""> | **認定の儀** | 申請を確かめて、認める／差し戻す | 🏗️ |
| <img src="docs/readme/icons/map.svg" width="40" alt=""> | **技術の見取り図・技術継承** | 技ごとの人数、不足、1名依存、あと何年で途絶えるか | 📈 🏢 |
| <img src="docs/readme/icons/version.svg" width="40" alt=""> | **盤の版** | 更新案 → 承認 → 公開。戻しても灯の履歴は消えない | 🏢 💻 |
| <img src="docs/readme/icons/admin.svg" width="40" alt=""> | **管理** | 役割、認定者、AI の停止、操作ログ、兼務の確認 | 🏢 💻 |

<details>
<summary>📋 機能の詳細（くわしい説明）</summary>

| | 機能 | できること |
|:-:|---|---|
| <img src="docs/readme/icons/board.svg" width="44" alt=""> | **スフィア盤** | 部門を角度、深さを下の層にした3D風の盤。**4つの部門**（管理・営業・施工・技術）の扇形に技が並ぶ。技を選ぶと、前提の枝が **Lv2 → Lv3 → Lv4** と下の層に開き、金の線でつながる。同じ技が複数の部門に出てよい（共有の印）。**前提の灯が足りない技は灰色**。右下に「専門性の深まり」。**ドラッグ（または矢印キー）で上下左右に回せて**、傾きと向きを変えて見られる（「視点を戻す」で元に戻る）。HUD の「スフィア / 平面」で切り替え（既定はスフィア） |
| <img src="docs/readme/icons/board.svg" width="44" alt=""> | **平面の盤** | 領域を角度、層を半径とした星空の盤。**本部のタブ**と外周の色帯。中心から外へ **Lv1 基本〜Lv4 深層**。**前提の線**はいつも淡く、選んだ結晶の前後1段を濃く。灯の明るさ、認定待ちの印、風化中、眠っている種。移動・拡大縮小・ピンチ |
| <img src="docs/readme/icons/book.svg" width="44" alt=""> | **技師の書** | 灯った結晶、灯の合計、称号、歩んできた分野、次の戦い（自分だけに見える） |
| <img src="docs/readme/icons/book.svg" width="44" alt=""> | **スフィアシート** | 個人のノウハウブック（スキル管理台帳）。本部ごとに、灯・段階・**前提の充足**・次に取る灯・灯の履歴・**自分だけが持っている技**。あと何年この仕事を続ける見込みかを本人が申告できる（継承の集計にだけ使う。本人以外は見られない） |
| <img src="docs/readme/icons/wish.svg" width="44" alt=""> | **こうなりたい** | なりたい姿から、取る技と順番を、盤の上の金色の線で示す（AIが使えないときは、決められた規則で提案） |
| <img src="docs/readme/icons/battle.svg" width="44" alt=""> | **現場の戦い** | 魔物は構えを変えて攻めてくる。基準書・助太刀・集中の輪。計算はすべてサーバーで行う。本部ごとの戦いの規則（`battle_profile`）を選ぶ。前提の灯が足りない技は挑めない |
| <img src="docs/readme/icons/mentor.svg" width="44" alt=""> | **師匠を探す** | 技の言葉から、公開を承諾した相談先を最大3名 |
| <img src="docs/readme/icons/rite.svg" width="44" alt=""> | **認定の儀** | 自分が確かめる申請と認定票。妥当と認める／理由を添えて差し戻す。前提の灯が足りない申請は受け付けない（API も 409 で止める） |
| <img src="docs/readme/icons/map.svg" width="44" alt=""> | **技術の見取り図** | 技ごとの人数。不足・特定の1名に依存・継承が進行中・保有（個人は出さない）。本部×段階と所属本部×段階の人数（仮データを含むあいだは出さない） |
| <img src="docs/readme/icons/map.svg" width="44" alt=""> | **技術継承** | 技ごとに、保有・一人でできる人・教えられる人・後継・**あと何年で途絶えるか**。すでに途絶／特定の1名に依存／教えられる人がいない／5年以内に途絶／保有 で絞り込む。年数は本人の申告から出し、未入力なら出さない（推測で埋めない）。人数だけを返す |
| <img src="docs/readme/icons/version.svg" width="44" alt=""> | **盤の版** | 更新案 → 承認 → 公開。前の版に戻しても、灯の履歴は消えない |
| <img src="docs/readme/icons/admin.svg" width="44" alt=""> | **管理** | 役割と認定者、AIの停止スイッチ、操作ログ（hash の連鎖）、兼務の確認 |


</details>

HUD の **「反映」** は公開版を取り直します（画面を開いたまま30秒ごとに版だけを見て、変わっていれば知らせます）。

<details>
<summary>🖼️ 実際の画面（試験用の架空データ）</summary>

| 灯がともった盤と技師の書 | 現場の戦い |
|---|---|
| <img src="docs/readme/screens/lit.png" alt="灯がともった盤と技師の書"> | <img src="docs/readme/screens/battle.png" alt="現場の戦い"> |
| **認定の儀と認定票** | **技術の見取り図** |
| <img src="docs/readme/screens/rite.png" alt="認定の儀"> | <img src="docs/readme/screens/map.png" alt="技術の見取り図"> |

<p align="center"><img src="docs/readme/screens/mobile.png" width="300" alt="iPhone（幅390）。書は画面の下半分に重なる"></p>
</details>

<p align="center"><img src="docs/readme/divider.svg" width="100%" alt=""></p>

## 🛡️ 盤の約束

| | 約束 | どう守っているか |
|:-:|---|---|
| <img src="docs/readme/icons/human.svg" width="44" alt=""> | **灯をともせるのは人だけ** | 戦いに勝っても、AIが推奨しても、灯は自動ではともらない。認めるのは担当の専門者・上司だけ。自分の申請は自分で認められない（API と DB の制約の両方） |
| <img src="docs/readme/icons/norank.svg" width="44" alt=""> | **順位づけや人事評価に使わない** | 他人の盤・比較・順位は表示しない。経営・WG には人数の集計だけ。少人数の実データは出さない。**スフィアシートは本人だけ**が見られ、**技術継承は人数だけ**を返す（個人の年数から作るが、個人名・個人の灯は出さない） |
| <img src="docs/readme/icons/guard.svg" width="44" alt=""> | **AIエージェントは、人に残す操作をできない** | 灯の確定、役割・同意・公開設定の変更、削除を、API の権限表と DB の権限の両方で止める |
| <img src="docs/readme/icons/chain.svg" width="44" alt=""> | **記録は書き換えられない** | 灯の履歴と操作ログは追記だけ。持ち主でも UPDATE・DELETE・TRUNCATE を引き金が拒否する。操作ログは hash の連鎖で改ざんを検出する |

## 🚦 いまの状況

| 項目 | 状態 |
|---|---|
| 稼働 | `skill-crystal.mirai-dx-platform.com`（`MSCB_ENV=preview`）の1つ。ログインは Cloudflare Access の One-time PIN |
| 表記 | 2026-11-17 に「PoC」から「本番リリース」へ（持ち主の指示） |
| リリース判断の記録 | [RELEASE_CRITERIA](docs/quality/RELEASE_CRITERIA.md) は 2026-11-15 の **NOT READY** のまま。人の受入 HA-01〜05 が残っている（READY・条件付きの受け入れは人が記録） |
| 評価への利用 | **しない**と決定（2026-11-18）。本人の成長と人数の集計まで |

<details>
<summary>🗓️ 変更の経緯（2026-11-17〜18）</summary>

> **状態（2026-11-17）本番リリース** 表記を「PoC」から「本番リリース」に改めました（持ち主の指示）。稼働しているのは `skill-crystal.mirai-dx-platform.com`（`MSCB_ENV=preview`）の1つで、ログインは Cloudflare Access の One-time PIN、許可するメールは一覧で管理します。
> 2026-11-17 の main（`d5a4368`）で、**本部のタブ、Lv1〜Lv4 の段階、前提の線、人の所属本部、見取り図の本部×段階**を加えました（DB の版 0003〜0005、すべて追加だけ）。その後 `b030b7a`〜`bfbec3b` で、**前提の灯による挑戦の制限、所属本部×段階、本部タブごとの領域の切替**、管理・営業の内容提案（専門者確認待ち）を加えました。稼働環境への反映の手順は [運用・管理手順書](docs/runbook/) の5章にあります。
> リリースの判断の記録（[RELEASE_CRITERIA](docs/quality/RELEASE_CRITERIA.md)）は 2026-11-15 の **NOT READY** のままです。人の受入 HA-01〜05 が残っており、READY・条件付きの受け入れは人が記録します。
> 承認の記録は [docs/approvals/](docs/approvals/)、要件ごとの状況は [docs/poc-status.md](docs/poc-status.md)、本部と段階の設計と申し送りは [docs/proposals/2026-11-17-section-depth-design.md](docs/proposals/2026-11-17-section-depth-design.md) に、管理・営業の戦いと認定者・上司の提案は [docs/proposals/2026-11-17-kanri-eigyo-battles.md](docs/proposals/2026-11-17-kanri-eigyo-battles.md) にあります。
> 2026-11-18 に、**スフィア盤（部門＝角度・深さ＝下の層）、技の複数部門への共有、前提の灯による点灯の制限、技術継承（あと何年で途絶えるか）、スフィアシート（個人のスキル管理台帳）、「反映」**を加えました（DB の版 0006、追加だけ）。設計と未決は [docs/proposals/2026-11-18-sphere-and-succession.md](docs/proposals/2026-11-18-sphere-and-succession.md) にあります。**評価への利用はしないと決定**（2026-11-18、§5.1）。本人の成長と人数の集計までで、上司・経営が個人のシートを見る機能はありません。
</details>

<p align="center"><img src="docs/readme/divider.svg" width="100%" alt=""></p>

## 📜 設計書（正）

設計書は [docs/design/](docs/design/) にあります。相互リンクがあるため、同じフォルダーに置いたまま開いてください。

| 文書 | 番号 |
|---|---|
| 要件定義書 V1.0 | MSCB-REQ-001 |
| 詳細仕様書 V1.0 | MSCB-SPC-001 |
| 詳細設計書 V1.0 | MSCB-DD-001 |
| AI機能詳細設計書 V1.0 | MSCB-AI-001 |
| WebUI機能詳細設計書 V1.0 | MSCB-UI-001 |
| 企画構想案 V2.1 | — |
| 運用・管理手順書 V1.0（最新版、2026-11-17） | MSCB-OPS-001 |

- 2026-11-17 の追補: 上の設計書5冊（要件・仕様・設計・AI・WebUI）の V1.0 に、**面（本部）と技術段階**の追補を加えた（[ADR-0006](docs/adr/0006-sections-and-person-section.md)・[ADR-0007](docs/adr/0007-stage-and-prerequisite.md)）。

- 画面の正: [docs/sample/](docs/sample/)（オフラインサンプル V2.0）。WebUI の設計案は [Claude Design](https://claude.ai/artifact/Gm1Lr9q8YQtUn1bsqCnpph)（2026-11-14 承認）
- 使い方: [docs/guide/](docs/guide/) の **アルティマニア（クリスタルの啓示書）V2.0**（2026-11-17。本番と同じ版の画面を、架空のデータで操作した動画12本入り）。V1.0 と利用手順書 V1.0 は、オフラインサンプル V2.0 の使い方
- 決めたことの記録: [docs/adr/](docs/adr/)
- 運用の手順: [docs/runbook/](docs/runbook/)（Runbook と、それを読みやすく組み直した運用・管理手順書 V1.0）、公開の手順: [deploy/cloudflare/](deploy/cloudflare/)

<details>
<summary>🏗️ 構成</summary>

```
api/mscb/        FastAPI。トークン検証（auth/）、権限の表（policy.py）、盤と版、戦い、認定、導きの線、師匠、見取り図、技術継承、スフィアシート、管理
api/migrations/  Alembic 0001〜0006（SQL は api/migrations/sql/）。接続の役 mscb_ops / mscb_person / mscb_agent / mscb_audit
worker/          認定票の作成（規則）、確認待ちの見回り、操作ログの確認。エージェント用の接続だけを使う
ai_port/         生成AIへの唯一の接続口。入力の検査とマスキング、停止スイッチ、規則への切り替え、記録
web/             画面（TypeScript・Vite・素の SVG/DOM）。board/ は平面盤（layout・view・edges）とスフィア盤（sphere・sphere-view）、sphere-sheet.ts はスフィアシートと技術継承。書、戦い、認定の儀、見取り図、版、管理、同意。e2e/ は Playwright
data/            盤・戦い・規則・同意文面・試験用データ（JSON）。サンプル V2.0 から scripts/ で生成
                 board/sections.json（本部と分野の所属）、board/shared_skills.json（技を別の本部にも共有する指定）、board/stages_pilot.json（段階と前提の試行 21 件）
deploy/native/   systemd ユーザーユニットと preview への反映スクリプト（Docker は使わない）
deploy/cloudflare/ Access・Tunnel・DNS の公開キット（publish.sh / verify.sh）
docs/readme/     この README の絵（動く SVG。「視差効果を減らす」設定では止まる）
web/public/explainer/  音声つきの解説ページ（収録した七海の音声 63 件）。画面と同じ入口から /explainer/index.html で配信。再生成は docs/readme/explainer-tools/
```

- 認証: すべての要求に Cloudflare Access の署名つきトークン（`Cf-Access-Jwt-Assertion`）が必要です。api は署名・`aud`・`iss`・`exp` を確かめ、1つでも合わなければ 401 を返します。
- 認可: 人は役割表で照合します。エージェントは、アカウント表での照合に加え、`/api/v1/agent/` 以下しか使えません。
- DB: ローカルの PostgreSQL を使います（開発では PG16、`127.0.0.1:5432`）。DB 名は `mscb_dev`・`mscb_test`・`mscb_preview` です。
</details>

<details>
<summary>🧪 手元で動かす</summary>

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
uv run python scripts/mscb_ops.py load-sections    # 本部（seed-demo より先に）
uv run python scripts/mscb_ops.py load-shared-skills # 任意。技を別の本部にも共有する（crystal_section）
uv run python scripts/mscb_ops.py seed-demo        # dev/test/preview だけ
uv run python scripts/mscb_ops.py load-stage-pilot # 任意。段階の試行を下書きの版にする（公開は画面で人が行う）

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
</details>

<details>
<summary>✅ 試験</summary>

| 種類 | コマンド | 内容 |
|---|---|---|
| api・DB・データ・AI の評価 | `uv run pytest -q` | 233件。トークン（TC-02）、未登録（TC-03）、エージェントの禁止操作（TC-04）、DB の権限と引き金（TC-05〜08）、手ごたえの式（TC-09）、戦い→申請→認定→点灯（TC-10・11）、版を進めて戻す（TC-13）、見取り図（TC-14）、AIの停止（TC-15）、師匠の取り下げ（TC-16）、入力の検査（形の正しくない本文は 422、拒否は必ず記録）、Idempotency-Key、種データの品質（`tests/data_quality`）、AI の評価セット（`ai_port/evals`、規則で判定） |
| 画面の部品 | `cd web && npm test` | 170件。TC-12（66個の結晶の座標がサンプルと小数第1位まで一致）、称号、役割ごとの視点、api の呼び出し、スフィアの部門・階層・視点の回転（46件）、スフィアシートと技術継承の文面（22件） |
| 画面の通し | `scripts/e2e_web.sh` | Playwright 18件。試験用 DB を作り直して確かめる項目は次のとおり。3つの役割での 戦い→申請→認定→点灯、役割にない機能を出さないこと、キーボードだけでの戦い、登録なし、AIの停止、幅390、HEAD の問い合わせ、別のタブで変えた集中の輪の設定、HUD の整列、狭い画面の領域名、本部タブごとの領域切替、スフィア盤の4部門と共有の技、段階の版を公開して Lv1→Lv2 の枝が開くこと、「反映」、スフィアをドラッグ・矢印キーで回して視点を戻せること |
| 書き方 | `uv run ruff check …`、`uv run ruff format --check …`、`uv run mypy …`、`npm run typecheck` | |
| 依存と秘密 | CI の `deps-audit`（pip-audit）、`npm audit`、`secret-scan`（gitleaks） | |

CI（`.github/workflows/ci.yml`）では、runner に同梱された PostgreSQL を使い、試験用の役と DB をその場で作ります。

品質保証の考え方・要求と試験の対応・許容誤差・リリースの条件・証拠は [`docs/quality/`](docs/quality/TEST_STRATEGY.md) にあります。試験用 DB（`mscb_test`）は1つを共有するため、DB を使う試験（pytest・e2e）は同時に流さないでください。
</details>

<details>
<summary>🌐 配置と公開</summary>

- **preview**: `deploy/native/deploy.sh <commit>` で反映します。このスクリプトは、commit を固定して取り出し、`alembic upgrade` を実行し、画面をビルドし、systemd ユーザーユニットを入れ替えます。ユニットは `mscb-api`（127.0.0.1:8770）、`mscb-worker.timer`（1分ごと）、`mscb-backup.timer`（毎日 03:00、7世代）です。`--rollback` で直前の commit に戻せます（DB の版は戻しません）。手順は [docs/runbook/](docs/runbook/) にあります。
- **公開（試用環境）**: `deploy/cloudflare/publish.sh` が、Access → Tunnel → DNS の順に作ります。順番を固定しているので、途中で止まっても公開の穴ができません。2026-11-14 に main の 4b5281f で公開し、`verify.sh` の全項目が OK でした。確かめたのは次の点です。
  - api は 127.0.0.1 だけで待ち受ける
  - トークンのない要求は 401
  - 公開 URL はどのパスも Access のログインへ 302 で送られる
- **秘密の値**: DB の合言葉、Access の Client Secret、生成AIの鍵は、レポジトリに入れません。手元の値は `~/.config/mscb/` に置きます。変数の名前は [.env.example](.env.example) にあります。
</details>

<p align="center"><img src="docs/readme/divider.svg" width="100%" alt=""></p>

<p align="center"><sub>サンプルに含まれるデータ、人物、資料名はすべて架空です。世界観と絵は、この構想のために作ったオリジナルです。</sub></p>
