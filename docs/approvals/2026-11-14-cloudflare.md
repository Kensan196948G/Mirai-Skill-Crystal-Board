# 承認の記録: Cloudflare での公開（2026-11-14）

ユーザーの指示（貼り付け）: Cloudflare を使う。取得済みのドメインは mirai-dx-platform.com。サブドメインは候補を数点挙げ、自由記述も出す。アプリケーション制御は kensan1969@gamil.com だけに限る（あとで広げる予定）。

選択画面での回答:

| 問い | 回答 |
|---|---|
| サブドメイン | skill-crystal.mirai-dx-platform.com |
| 許可するメール（gmail と gamil の違いを確認） | kensan1969@gamil.com（指示どおり） |
| 公開する盤のデータ | 架空の試用データ＋持ち主に全役割 |
| ログイン方式 | One-time PIN |

公開 DNS と Access の変更は Approval の対象。

## 追記: 許可メールの訂正（2026-11-14）
- 公開後、kensan1969@gmail.com でログインしようとしても PIN が届かなかった。原因は、ポリシーが gamil.com だけを許可していたこと。
- ユーザーの選択: 「1. gmail.com に替える」。許可するのは引き続き1件だけ。
- 適用したこと: Access の再利用ポリシー `mscb-skill-crystal-owner-only` を `kensan1969@gmail.com` に変えた。盤の持ち主の登録（person.email）も、同じアドレスに直した。直したことは操作ログに記録した（`trial.owner.email`）。

適用（`deploy/cloudflare/publish.sh`）は、Approval PR のマージと、公開の判定 Y の後に行う。
