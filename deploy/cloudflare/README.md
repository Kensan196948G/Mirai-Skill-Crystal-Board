# Cloudflare での公開（試用環境）

| 項目 | 値 | 決めた日・根拠 |
|---|---|---|
| ホスト | `skill-crystal.mirai-dx-platform.com`（1ラベルなので Universal SSL がそのまま効く） | 2026-11-14 ユーザーが選択 |
| 入口 | Cloudflare Access。One-time PIN。許可するのはメール1件だけ（あとで広げる予定） | 2026-11-14 ユーザーが選択 |
| 経路 | ローカル管理の Tunnel `mscb-skill-crystal`。このサーバーから外へ向かう接続だけで、口は開けない。接続先は `http://127.0.0.1:8770` | ADR-0001 |
| 中身 | `preview` 環境（`mscb_preview`）。架空の試用データに、持ち主の役割（上司・専門者・経営・WG・管理者）を加える | 2026-11-14 ユーザーが選択 |
| チーム | `winter-lake-f4c9.cloudflareaccess.com`。api はこのチームの公開鍵で JWT を検証する | 既存の Access 組織 |

## 承認の境界
公開 DNS、Access の公開範囲、production route を変える作業は、組織方針 §5 の Approval にあたる。
`publish.sh` は、次の2つがそろってから、人の指示で実行する。

- Approval PR がマージされていること
- 公開してよいという判定が Y であること

`publish.sh` は、main にマージ済みの commit でなければ止まる（§4）。

## 手順
```bash
deploy/cloudflare/publish.sh --sha <main の commit> --email <許可するメール> --name "<表示名>"
deploy/cloudflare/verify.sh      # 何度でも実行してよい（読み取りだけ）
```
`publish.sh` は次の順に進める。この順番なら、途中で止まっても公開の穴ができない。api はどの段階でも JWT を検証するので、入口を通らない要求は 401 になる。

1. 反映
2. 試用データと持ち主の役割
3. Access のポリシーとアプリ（ポリシーが1件以上あることを確かめる）。AUD を `preview.env` に入れる
4. Tunnel
5. DNS

## 止める・戻す
- すぐに止める: `systemctl --user stop mscb-cloudflared.service`（外からの経路が切れる）
- 公開をやめる: DNS の CNAME `skill-crystal` を消す → Tunnel `mscb-skill-crystal` を消す → Access アプリを消す。いずれも人が行う
- アプリだけを戻す: `deploy/native/deploy.sh --rollback`

## 既知の注意
- Access 配下で 200 が返っても、それはログイン画面であって、アプリ本体に届いたとは限らない。本体はブラウザでログインして確かめる。
- ポリシーが0件の Access アプリは、全員を拒否する。`publish.sh` と `verify.sh` で確かめている。
- 許可するメールは `kensan1969@gmail.com`。最初は指示どおり `gamil.com` で公開したが、ログインで PIN が届かなかった。Cloudflare は、ポリシーにないアドレスへは PIN を送らない（それでも画面には「emailed」と出る）。そこで 2026-11-14 にユーザーの承認を得て、`gmail.com` に直した。直したのは、Access のポリシーと、盤の持ち主の登録の2か所。
- PIN が届かないときは、まず Access のポリシーのメールと、入力したアドレスが一致しているかを確かめる。
