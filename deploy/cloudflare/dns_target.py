"""公開ホストの CNAME の向き先を出す（読み取りだけ）。verify.sh が、動いている Tunnel と一致するかを確かめる。"""

import json
import os
import sys
import urllib.request

host = sys.argv[1]
zone_name = ".".join(host.split(".")[-2:])
token = os.environ.get("MSCB_CF_API_TOKEN") or os.environ["CLOUDFLARE_MCP_API_TOKEN"]


def get(path: str) -> dict:
    req = urllib.request.Request("https://api.cloudflare.com/client/v4" + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - 固定の https の宛先
        return json.load(r)


zone = get(f"/zones?name={zone_name}")["result"][0]["id"]
recs = get(f"/zones/{zone}/dns_records?type=CNAME&name={host}")["result"]
print(recs[0]["content"] if recs else "")
