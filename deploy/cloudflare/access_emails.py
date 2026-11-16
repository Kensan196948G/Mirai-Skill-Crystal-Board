"""技晶盤の入口（Cloudflare Access）で許可するメールの一覧を、見る・足す・外す（人が実行する）。

    uv run python deploy/cloudflare/access_emails.py list
    uv run python deploy/cloudflare/access_emails.py add someone@example.com
    uv run python deploy/cloudflare/access_emails.py remove someone@example.com

決めたこと（2026-11-16）:
- 許可するメールは、アプリ「技晶盤 skill-crystal」の Allow ポリシー1つに並べる。
  ポリシーの名前は、最初の公開時の `mscb-skill-crystal-owner-only` のままにする（名前を変えると二重に作られる）。
- 足すときは、いまの一覧に足す（置き換えない）。気づかないうちに、ほかの人を締め出さないため。
- 外すときは、残りが0件になるなら止める。ポリシーが0件の Access アプリは、全員を拒否する。
- 秘密の値（API トークン）は画面に出さない。

必要な環境変数: MSCB_CF_API_TOKEN（または CLOUDFLARE_MCP_API_TOKEN）と CLOUDFLARE_ACCOUNT_ID。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HOST = "skill-crystal.mirai-dx-platform.com"
POLICY_NAME = "mscb-skill-crystal-owner-only"
BASE = os.environ.get("MSCB_CF_API_BASE", "https://api.cloudflare.com/client/v4")


def normalize(emails: list[str]) -> list[str]:
    """小文字にそろえ、空を落とし、順番を保ったまま重複を除く。"""
    return list(dict.fromkeys(e.strip().lower() for e in emails if e and e.strip()))


def merge(existing: list[str], add: list[str]) -> list[str]:
    """足す。既にあるものは増やさない。"""
    return normalize([*existing, *add])


def remove(existing: list[str], drop: list[str]) -> list[str]:
    """外す。残りが0件になるなら止める（全員拒否のアプリは、公開を止めたのと同じ）。"""
    gone = set(normalize(drop))
    left = normalize([e for e in existing if e not in gone])
    if not left:
        raise ValueError("許可するメールが0件になります。公開をやめるなら、Access アプリを消してください。")
    return left


def build_include(emails: list[str]) -> list[dict[str, dict[str, str]]]:
    """Access ポリシーの include（メールで許可する形）にする。"""
    return [{"email": {"email": e}} for e in normalize(emails)]


def include_emails(policy: dict) -> list[str]:
    """ポリシーの include から、メールだけ取り出す（メール以外の条件は数えない）。"""
    return normalize([i["email"]["email"] for i in policy.get("include", []) if "email" in i])


def _cf(method: str, path: str, body: dict | None = None) -> dict:
    token = os.environ.get("MSCB_CF_API_TOKEN") or os.environ.get("CLOUDFLARE_MCP_API_TOKEN")
    if not token:
        raise SystemExit("Cloudflare の API トークンがありません（MSCB_CF_API_TOKEN）")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(  # noqa: S310 - 宛先は MSCB_CF_API_BASE か、固定の https
        BASE + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
            d = json.load(r)
    except urllib.error.HTTPError as e:  # 応答の中身に理由が入る
        raise SystemExit(f"Cloudflare が拒否しました（{e.code}）: {e.read().decode('utf-8', 'replace')[:500]}") from e
    if not d.get("success"):
        raise SystemExit(f"Cloudflare が失敗を返しました: {json.dumps(d.get('errors'), ensure_ascii=False)}")
    return d["result"]


def account_id() -> str:
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not acct:
        raise SystemExit("CLOUDFLARE_ACCOUNT_ID がありません")
    return acct


def find_app() -> dict:
    apps = _cf("GET", f"/accounts/{account_id()}/access/apps?per_page=200")
    app = next((a for a in apps if a.get("domain") == HOST), None)
    if app is None:
        raise SystemExit(f"Access アプリが見つかりません: {HOST}")
    return app


def find_policy(app: dict) -> dict:
    """Allow で、メールで許可しているポリシー。1つだけのはず（複数あると、どれを直すか決められない）。"""
    found = [p for p in app.get("policies", []) if p.get("decision") == "allow" and include_emails(p)]
    if len(found) != 1:
        raise SystemExit(f"許可メールを持つ Allow ポリシーが1つではありません（{len(found)}件）。画面で確かめてください。")
    return found[0]


def put_policy(policy: dict, emails: list[str]) -> dict:
    body = {
        "name": policy.get("name") or POLICY_NAME,
        "decision": "allow",
        "include": build_include(emails),
        "require": policy.get("require") or [],
    }
    return _cf("PUT", f"/accounts/{account_id()}/access/policies/{policy['id']}", body)


def current() -> tuple[dict, dict, list[str]]:
    app = find_app()
    policy = find_policy(app)
    return app, policy, include_emails(policy)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Access で許可するメールの一覧")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("add", "remove"):
        p = sub.add_parser(name)
        p.add_argument("emails", nargs="+")
    a = ap.parse_args(argv)

    _, policy, emails = current()
    if a.cmd == "list":
        for e in emails:
            print(e)
        return 0
    if a.cmd == "add":
        after = merge(emails, a.emails)
    else:
        try:
            after = remove(emails, a.emails)
        except ValueError as e:
            raise SystemExit(str(e)) from e
    if after == emails:
        print("変更はありません")
        return 0
    put_policy(policy, after)
    print(f"許可するメール: {len(emails)}件 → {len(after)}件")
    for e in after:
        print(f"  {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
