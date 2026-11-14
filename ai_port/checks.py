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

# 「様」「さん」を含むが、人の名前ではない語。氏名の検査（honorific_name）の前にだけ、同じ長さの空白に置き換える。
# 増やすときは、評価セット（ai_port/evals/input_check_v*.jsonl）で、見つけるべき名前を見逃さないことを確かめる
NOT_NAMES = re.compile(r"仕様|多様|同様|異様|一様|模様|様子|様式|様態|様相|皆さん|皆様|みなさん|お客様|お客さん")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def _spans(kind: str, t: str) -> list[tuple[int, int]]:
    if kind == "honorific_name":
        t = NOT_NAMES.sub(lambda m: "　" * len(m.group(0)), t)  # 位置を変えないため、同じ長さで置き換える
    return [m.span() for m in PATTERNS[kind].finditer(t)]


def find_pii(text: str) -> list[str]:
    t = normalize(text)
    return sorted(k for k in PATTERNS if _spans(k, t))


def mask(text: str) -> str:
    t = normalize(text)
    for k in PATTERNS:
        for s, e in reversed(_spans(k, t)):
            t = t[:s] + f"［{k}］" + t[e:]
    return t
