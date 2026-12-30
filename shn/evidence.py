"""防编造：模型说「评论里有这句话」，程序去原文里找。找不到就不算数。"""
from __future__ import annotations

from .text import squeeze

MIN_CHARS = 3       # 太短的说明不了什么，不算依据


def check(quote: str, source: str) -> str:
    """返回 exact（一字不差）、loose（只差空格标点大小写）、made_up（原文里没有）。"""
    q = (quote or "").strip()
    if len(squeeze(q)) < MIN_CHARS:
        return "made_up"
    if q in source:
        return "exact"
    if squeeze(q) in squeeze(source):
        return "loose"
    return "made_up"
