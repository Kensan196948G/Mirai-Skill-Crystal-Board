"""入力と出力の規則の検査（AI機能詳細設計書 4章 ②⑤）。生成AIを使わない。同じ入力には同じ結果を返す。"""

from __future__ import annotations

import re
import unicodedata

# 氏名は辞書なしでは確実に見つけられないため、PoC は「氏名らしき敬称つきの語」と、連絡先・番号を検出する
PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "phone": re.compile(r"(?<!\d)0\d{1,4}-?\d{1,4}-?\d{3,4}(?!\d)"),
    "employee_no": re.compile(r"(?:社員番号|社番|従業員番号)\s*[:：]?\s*[A-Za-z]?\d{4,}"),
    "honorific_name": re.compile(r"[一-龥]{1,4}\s?[一-龥ぁ-ん]{0,4}(?:さん|様|氏|部長|課長|所長)"),
}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def find_pii(text: str) -> list[str]:
    t = normalize(text)
    return sorted({k for k, p in PATTERNS.items() if p.search(t)})


def mask(text: str) -> str:
    t = normalize(text)
    for k, p in PATTERNS.items():
        t = p.sub(f"［{k}］", t)
    return t
