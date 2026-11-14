"""入口で本文の値の型を確かめる（詳細設計書 7.1: 形の正しくない入力は 422）。

JSON は NaN・Infinity・1e999 や、数の代わりの true、配列の代わりの文字列も運べる。
業務の処理に渡す前にここで確かめ、500 にしない。
"""

from __future__ import annotations

import math
import re
from typing import Any

from .errors import invalid

_DIGITS = re.compile(r"[+-]?\d{1,12}")


def as_int(v: Any, lo: int, hi: int, message: str | None = None) -> int:
    """整数（または整数の文字列・整数の値の小数）だけを通す。真偽値・無限大・NaN・範囲外は 422。"""
    if isinstance(v, bool):
        raise invalid(message)
    if isinstance(v, int):
        x = v
    elif isinstance(v, float) and math.isfinite(v) and v.is_integer():
        x = int(v)
    elif isinstance(v, str) and _DIGITS.fullmatch(v.strip()):
        x = int(v.strip())
    else:
        raise invalid(message)
    if not lo <= x <= hi:
        raise invalid(message)
    return x


def as_dict(v: Any, message: str | None = None) -> dict[str, Any]:
    if not isinstance(v, dict):
        raise invalid(message)
    return v


def as_list(v: Any, message: str | None = None) -> list[Any]:
    if not isinstance(v, list):
        raise invalid(message)
    return v


def as_str_list(v: Any, message: str | None = None) -> list[str]:
    xs = as_list(v, message)
    if any(not isinstance(x, str) for x in xs):
        raise invalid(message)
    return xs
