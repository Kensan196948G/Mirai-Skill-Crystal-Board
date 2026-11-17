"""本部×段階の見取り図と、人の所属本部。"""

from __future__ import annotations

import os
from typing import Any

from .conftest import ops


def test_person_section_and_map_matrix(as_: Any, consented_all: None) -> None:
    assert as_("learner").get("/api/v1/me").json()["section_id"] == "seko"
    assert as_("m1").get("/api/v1/me").json()["section_id"] == "gijutsu"

    # 段階を持つ版を公開する（試験用 DB の中だけ。人の承認・公開の代わりではない）
    ops("load-stage-pilot")
    ch = as_("m1").get("/api/v1/board/changes").json()
    no = next(c["no"] for c in ch if c["note"].startswith("段階と前提の辺のパイロット"))
    assert as_("m1").post(f"/api/v1/board/changes/{no}/submit").status_code == 200
    assert as_("exec").post(f"/api/v1/board/versions/{no}/approve").status_code == 200
    assert as_("m1").post(f"/api/v1/board/versions/{no}/publish").status_code == 200

    # 実データの人数を出す設定（既定は 5 名未満だと出さない）
    from mscb import config

    os.environ["MSCB_MAP_MIN_PEOPLE"] = "1"
    os.environ["MSCB_MAP_DUMMY_ENABLED"] = "false"
    config.get_settings.cache_clear()
    try:
        m = as_("exec").get("/api/v1/map").json()
        assert m["available"] is True and m["includes_dummy"] is False
        matrix = m["matrix"]
        assert matrix is not None
        assert [s["label"] for s in matrix["stages"]] == ["Lv1 基本", "Lv2 専門", "Lv3 高度", "Lv4 深層"]
        cells = {(c["section_id"], c["stage"]): c for c in matrix["cells"]}
        assert {c["section_id"] for c in matrix["cells"]} == {"seko"}  # 技術本部の技はまだ段階を持たない
        assert cells[("seko", 1)]["crystals"] >= 1
        # 同意した学習者は1名。少人数（3名未満）なので人数は出さない
        assert cells[("seko", 1)]["people"] is None and cells[("seko", 1)]["suppressed"] is True
        assert cells[("seko", 4)]["people"] == 0 and cells[("seko", 4)]["suppressed"] is False  # 深層はまだ灯がない
        assert "3名未満" in m["matrix_note"]
        # 個人は出さない（名前・IDは応答に無い）
        assert all(set(c) == {"section_id", "stage", "people", "crystals", "suppressed"} for c in matrix["cells"])

        # 所属本部（人の所属）× 段階。学習者は施工本部
        pm = m["person_matrix"]
        assert pm is not None
        pcells = {(c["section_id"], c["stage"]): c for c in pm["cells"]}
        assert pcells[("seko", 1)]["people"] is None and pcells[("seko", 1)]["suppressed"] is True
        assert pcells[("seko", 4)]["people"] == 0 and pcells[("seko", 4)]["suppressed"] is False
        assert pcells[("gijutsu", 1)]["people"] == 0 and pcells[("gijutsu", 1)]["suppressed"] is False
        assert "3名未満" in m["person_matrix_note"]
        assert all(set(c) == {"section_id", "stage", "people", "suppressed"} for c in pm["cells"])
    finally:
        os.environ.pop("MSCB_MAP_MIN_PEOPLE", None)
        os.environ.pop("MSCB_MAP_DUMMY_ENABLED", None)
        config.get_settings.cache_clear()
