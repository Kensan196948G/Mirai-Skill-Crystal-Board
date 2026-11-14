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


def test_rotate_newline_name_does_not_remove_manual(tmp_path: Path) -> None:
    # 改行を含む名前を置いても、手で取ったバックアップは消さない（レビュー指摘）
    manual = tmp_path / "mscb_preview_20261115T005358.dump"
    manual.write_bytes(b"x")
    (tmp_path / "mscb_preview_daily_20261100T000000\nmscb_preview_20261115T005358.dump").write_bytes(b"x")
    for d in range(1, 4):
        (tmp_path / f"mscb_preview_daily_202611{d:02d}T030000.dump").write_bytes(b"x")
    subprocess.run([str(SCRIPT), "rotate", str(tmp_path), "2"], check=True, capture_output=True)
    assert manual.exists()


def test_rotate_follows_symlinked_dir(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    for d in range(1, 5):
        (real / f"mscb_preview_daily_202611{d:02d}T030000.dump").write_bytes(b"x")
    link = tmp_path / "link"
    link.symlink_to(real)
    subprocess.run([str(SCRIPT), "rotate", str(link), "2"], check=True, capture_output=True)
    assert sorted(p.name for p in real.iterdir()) == [f"mscb_preview_daily_202611{d:02d}T030000.dump" for d in (3, 4)]


def _stub_bin(tmp_path: Path, dump_body: str) -> Path:
    b = tmp_path / "bin"
    b.mkdir()
    (b / "pg_dump").write_text("#!/usr/bin/env bash\n" + dump_body)
    (b / "pg_restore").write_text("#!/usr/bin/env bash\necho '1; 0 0 TABLE DATA mscb x'\n")
    for f in b.iterdir():
        f.chmod(0o755)
    return b


def _env(tmp_path: Path, dsn: str | None, b: Path) -> dict[str, str]:
    env_file = tmp_path / "preview.env"
    env_file.write_text(f"MSCB_DB_DSN_OPS={dsn}\n" if dsn is not None else "MSCB_ENV=preview\n")
    import os

    # pytest 全体では api/tests/conftest.py が試験用 DB の接続先を os.environ に読み込む。子に漏らさない
    base = {k: v for k, v in os.environ.items() if not k.startswith(("MSCB_", "PG"))}
    return base | {
        "MSCB_PGBIN": str(b),
        "MSCB_BACKUP_DIR": str(tmp_path / "out"),
        "MSCB_ENV_FILE": str(env_file),
    }


def test_missing_or_bad_dsn_stops_before_pg_dump(tmp_path: Path) -> None:
    # 接続先を読めないときは pg_dump を動かさずに失敗する（libpq の既定の接続先で取らない。レビュー指摘）
    marker = tmp_path / "called"
    b = _stub_bin(tmp_path, f"touch {marker}\n")
    for dsn in (None, "not-a-url", "postgresql+psycopg://mscb_ops@127.0.0.1:5432/"):
        r = subprocess.run([str(SCRIPT)], env=_env(tmp_path, dsn, b), capture_output=True, text=True)
        assert r.returncode != 0, dsn
        assert not marker.exists(), dsn


def test_failed_dump_leaves_no_partial(tmp_path: Path) -> None:
    # pg_dump が途中で失敗しても、.partial を残さない（レビュー指摘）
    b = _stub_bin(tmp_path, 'while [ $# -gt 0 ]; do [ "$1" = -f ] && echo half > "$2"; shift; done; exit 1\n')
    dsn = "postgresql+psycopg://mscb_ops:pw@127.0.0.1:5432/mscb_preview"
    r = subprocess.run([str(SCRIPT)], env=_env(tmp_path, dsn, b), capture_output=True, text=True)
    assert r.returncode != 0
    assert list((tmp_path / "out").iterdir()) == []


def test_rotate_fails_when_dir_is_missing(tmp_path: Path) -> None:
    r = subprocess.run([str(SCRIPT), "rotate", str(tmp_path / "missing"), "7"], capture_output=True)
    assert r.returncode != 0
