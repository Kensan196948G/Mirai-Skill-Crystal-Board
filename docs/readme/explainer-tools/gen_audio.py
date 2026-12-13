"""解説ページの読み上げ文を、七海（ja-JP-NanamiNeural）の mp3 にして audio/ に置く。

使い方（edge-tts はレポジトリの依存に入れない。使い捨ての仮想環境で実行する）:
    uv venv /tmp/ttsenv && uv pip install --python /tmp/ttsenv/bin/python edge-tts
    /tmp/ttsenv/bin/python docs/readme/explainer-tools/gen_audio.py

入力: docs/readme/explainer-tools/script.json（ページのコンソールで copy(dumpScript()) した、読み上げ文の一覧）
出力: web/public/explainer/audio/<sha1先頭12桁>.mp3 と、文→ファイルの対応表 manifest.js
注意: 文は Microsoft の読み上げサービスへ送られる。個人情報や秘密を台本に書かない。
文面を変えたら script.json を作り直して再実行する（既にある同じ文のファイルは作り直さない）。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path

import edge_tts

VOICE = "ja-JP-NanamiNeural"
TOOLS = Path(__file__).resolve().parent
AUDIO = TOOLS.parent.parent.parent / "web" / "public" / "explainer" / "audio"


def name_of(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12] + ".mp3"


async def main() -> int:
    texts: list[str] = json.loads((TOOLS / "script.json").read_text(encoding="utf-8"))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(texts)
    manifest: dict[str, str] = {}
    for text in texts[:limit]:
        out = AUDIO / name_of(text)
        if not out.exists():
            await edge_tts.Communicate(text, VOICE).save(str(out))
            print("作成", out.name, len(text), "字")
        manifest[text] = out.name
    # 台本に無くなった文の mp3 は、取り除く（対応表に無いファイルだけ。audio/ の中の .mp3 に限る）
    if limit >= len(texts):
        for f in AUDIO.glob("*.mp3"):
            if f.name not in manifest.values():
                f.unlink()
                print("削除", f.name)
    body = json.dumps(manifest, ensure_ascii=False, indent=1)
    (AUDIO / "manifest.js").write_text(
        "// tools/gen_audio.py が作る。手で直さない。\nwindow.MSCB_AUDIO = " + body + ";\n", encoding="utf-8"
    )
    print(len(manifest), "件の対応表を書きました")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
