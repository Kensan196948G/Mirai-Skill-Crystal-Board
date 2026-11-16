# 承認の記録: 利用者の追加（2026-11-16）

ユーザーの指示（原文の要旨）: 「以下のメールアドレスのアクセス追加登録をお願いします。役割は 本人、上司、専門者、経営・WG としてください。」（2名）

`Access の公開範囲`の変更にあたるため、この指示を承認として記録する（組織方針 §5）。

## 登録した人

| 名前 | メール | 部署（社内名簿） | 役割 |
|---|---|---|---|
| 小堀 諒士 | r-kobori@mirai-const.co.jp | 技術本部 技術部 | 本人・上司・専門者・経営・WG |
| 安部 裕貴 | hirokiabe@takamatsu-cg.co.jp | 管理本部 | 本人・上司・専門者・経営・WG |

- 安部さんのアドレスは、当初 `hi-abe@mirai-const.co.jp` で登録し、同じ日のうちに `hirokiabe@takamatsu-cg.co.jp` へ訂正した（下の「追記」）。
- 依頼文のメールアドレスは、こちらの環境で伏字になった。そこで社内名簿（DeskNet's NEO のユーザー一覧、2026-11-06 版）と、既存の Access 登録（accc-production）から特定した。氏名の一致は各1件（`MK0613` / `MK0611`）。
- 役割だけでは、認定の儀も上司の確認も画面に出ない（担当は認定者の表と上司の表から引く）。そこで担当も付けた（既存の持ち主と同じ扱い）。
  - 分野の認定者: `concrete` / `katawaku` / `kozo` / `kui` / `jiban` の5分野
  - 上司: デモ利用者「朝日 陽向」（`learner@mscb.example.invalid`）の上司として見る。2人の上司（実践経験を確かめる人）は持ち主（`kensan1969@gmail.com`）。

## 適用したこと

| 対象 | 変更 | 方法 |
|---|---|---|
| Cloudflare Access | アプリ「技晶盤 skill-crystal」の Allow ポリシー `mscb-skill-crystal-owner-only` の許可メールを 1件 → 3件（追加のみ。既存の1件は残す） | Cloudflare API（`PUT /accounts/{account}/access/policies/34784e29-3cff-4d0a-8a5a-03dcc7ffff7b`）。アプリに付くポリシーは1件のまま |
| 盤（`mscb_preview`） | person 2件、role_assignment 8件（各4役割）、certifier 10件（各5分野）、supervisor 4件 | 2026-11-16 10:39:44（操作ログの時刻）、`mscb_ops` の権限（`SET ROLE mscb_ops`）で1つのまとまりとして実行。操作ログに `admin.access` を2件追記（付けた人は `m1@mscb.example.invalid`） |

- 実行は psql から行ったが、内容は `scripts/mscb_ops.py grant-access` と同じ（役割・分野・上司の紐付け・操作ログ）。次回からは runbook の手順（`grant-access`）を使う。
- 適用前の控え: `~/backups/mscb/mscb_preview_20261116T103154_preaccess.dump`（pg_dump 16 で取得。`pg_restore --list` で読めることを確認）
- 適用後に `audit_chain_broken()` が NULL（操作ログの hash のつながりは切れていない）

## 確かめたこと

- Access: 公開 URL は 302 でチームのログインへ送られる。API はログインなしでは 302（本体に届かない）。アプリのポリシーは1件のまま、許可メールは3件。
- 盤: 2人の person が `active` で、役割は `exec, expert, learner, supervisor`。認定者5分野、上司の紐付け（2人 → 朝日 陽向、2人 → けんさん）を確認。
- api: `/healthz` は `{"status":"ok","board_version":2}`。`mscb-api.service` と `mscb-cloudflared.service` は active。
- 未確認: 2人の実際のログイン。One-time PIN は本人のメールに届くため、こちらでは受け取れない。PIN が届かないときは、Access の一覧のアドレスと、入力したアドレスが一致しているかを確かめる（既知の注意）。

## 戻し方

- 1人だけ止める: `uv run python deploy/cloudflare/access_emails.py remove <メール>`（残り0件になる外し方はしない）と、画面の管理（または `PUT /api/v1/admin/roles`）で役割を外す（`revoked_at` を立てる。行は消さない）。
- 全部戻す: 上記の控えから DB を戻す（別の DB に戻して中身を確かめてから切り替える。`docs/runbook/README.md`）。

## 追記: 安部さんのメールの訂正（2026-11-16 10:53）

- 登録の直後、ユーザーの選択（数字選択式の回答「2」）により、安部 裕貴 さんのアドレスを `hi-abe@mirai-const.co.jp` から `hirokiabe@takamatsu-cg.co.jp` に変えた。
- このアドレスは、既存の Access 登録（`accc-production`、`sf-prod`、`ai-helpdesk`）で使われているもの。
- 適用: `person` の `email` を1件だけ更新した。同じ person id（`68d53134-…`）のままなので、役割・認定者5分野・上司の紐付けは変わっていない。操作ログに `admin.access.email` を1件追記（対象は person の id だけ。アドレスは追記しない）。
- Access のポリシーの一覧は、`hi-abe@mirai-const.co.jp` を外して `hirokiabe@takamatsu-cg.co.jp` を入れ、3件のまま。
- 確かめたこと: 盤の3人の役割、認定者5分野、上司の紐付け（2人 → 朝日 陽向、2人 → けんさん）、`audit_chain_broken()` が NULL、公開 URL が 302 で Access のログインへ、`/healthz` が ok。
- 部署（管理本部）は社内名簿（みらい建設工業）の値のまま。別会社側の所属に合わせる場合は、`person.dept` を直す。
