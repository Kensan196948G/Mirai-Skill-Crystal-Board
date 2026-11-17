"""本部（面）。分野は複数の本部に属してよく、主たる本部を 1 つ持つ（決定 2026-11-17）。"""

from __future__ import annotations

from typing import Any


def test_sections_payload(as_: Any, consented_all: None) -> None:
    b = as_("learner").get("/api/v1/board").json()
    assert [(s["id"], s["name"]) for s in b["sections"]] == [
        ("kanri", "管理本部"),
        ("eigyo", "営業本部"),
        ("seko", "施工本部"),
        ("gijutsu", "技術本部"),
    ]
    fields = {f["id"]: f for f in b["fields"]}
    assert fields["concrete"]["section_ids"] == ["seko"]
    assert fields["concrete"]["primary_section_id"] == "seko"
    assert fields["kozo"]["section_ids"] == ["gijutsu"]
    assert fields["kozo"]["primary_section_id"] == "gijutsu"
    # 管理・営業の本部は、まだ技（分野）を持たない
    assert not [f for f in b["fields"] if "kanri" in f["section_ids"] or "eigyo" in f["section_ids"]]
