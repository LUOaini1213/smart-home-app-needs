"""统一文字写法：全角变半角、大写变小写、弯引号变直引号。规则匹配和核对原话都靠它。"""
from __future__ import annotations

import re
import unicodedata


def full_text(review: dict) -> str:
    """标题和正文合在一起，分类和核对都看这一整段。"""
    title, body = (review.get("title") or "").strip(), (review.get("text") or "").strip()
    return f"{title}\n{body}" if title else body


def normalise(s: str) -> str:
    """给关键词匹配用：同一个意思的不同写法变成同一串字。"""
    s = unicodedata.normalize("NFKC", s).lower()
    for a, b in (("’", "'"), ("‘", "'"), ("`", "'"), ("´", "'"), ("“", '"'), ("”", '"'), ("‑", "-"), ("–", "-")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


def squeeze(s: str) -> str:
    """给核对原话用：再去掉空格、标点和表情，只剩文字和数字。"""
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(c for c in s if unicodedata.category(c)[0] in "LN")
