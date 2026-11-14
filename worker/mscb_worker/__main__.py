"""worker: 時間のかかる仕事を順に実行する（詳細設計書 8.4）。エージェント用の接続（mscb_agent）だけを使う。

uv run python -m mscb_worker run-once     # systemd の timer から1分ごとに呼ぶ
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .tasks import run_once

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def main() -> None:
    ap = argparse.ArgumentParser(prog="mscb_worker")
    ap.add_argument("cmd", choices=["run-once"])
    ap.parse_args()
    result = run_once()
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result.get("audit_chain_ok", True) else 2)


if __name__ == "__main__":
    main()
