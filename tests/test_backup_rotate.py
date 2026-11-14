"""バックアップの世代の整理（scripts/backup_db.sh rotate）。DB を使わない。

消すのは mscb_preview_daily_*.dump の古いものだけで、手で取ったバックアップと、ほかのファイルは消さない。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "backup_db.sh"


def test_rotate_keeps_newest_daily_and_leaves_manual(tmp_path: Path) -> None:
    daily = [f"mscb_preview_daily_202611{d:02d}T030000.dump" for d in range(1, 11)]  # 10世代
    manual = ["mscb_preview_20261115T005358.dump", "mscb_preview_20261115T012927_predeploy.dump", "note.txt"]
    for n in daily + manual:
        (tmp_path / n).write_bytes(b"x")
    subprocess.run([str(SCRIPT), "rotate", str(tmp_path), "7"], check=True, capture_output=True)
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == sorted(daily[3:] + manual)  # 古い3つだけ消える


def test_rotate_rejects_bad_keep(tmp_path: Path) -> None:
    (tmp_path / "mscb_preview_daily_20261101T030000.dump").write_bytes(b"x")
    for bad in ("0", "-1", "abc", ""):
        r = subprocess.run([str(SCRIPT), "rotate", str(tmp_path), bad], capture_output=True)
        assert r.returncode != 0, bad
    assert len(list(tmp_path.iterdir())) == 1
