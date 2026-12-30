"""关键词规则：词表在 config/keywords.yaml，这里只负责匹配。"""
from __future__ import annotations

import re

from . import store
from .text import full_text, normalise


class KeywordRules:
    """每一类有几组词，en 是英语、de 是德语，都是正则，前后不能紧挨着别的字母。
    skip 是「看着像、其实不是」的说法，先从原文里挖掉。leaving 是「说要走」的说法：退货、退款、换牌子、卸载、扔掉。"""

    def __init__(self, path):
        raw = store.load_yaml(path)
        self.labels = {k: {"find": self._compile(v.get("en", []) + v.get("de", [])), "skip": self._compile(v.get("skip", []))}
                       for k, v in raw["labels"].items()}
        self.leave = self._compile(raw["leaving"])

    @staticmethod
    def _compile(items):
        return [re.compile(rf"(?<![a-zäöüß])(?:{x})(?![a-zäöüß])") for x in items]

    def classify(self, review: dict) -> dict[str, str]:
        """返回 {类别: 命中的词}。"""
        text, out = normalise(full_text(review)), {}
        for name, spec in self.labels.items():
            t = text
            for s in spec["skip"]:
                t = s.sub(" ", t)
            hit = next((m.group(0) for m in (p.search(t) for p in spec["find"]) if m), None)
            if hit:
                out[name] = hit
        return out

    def leaving(self, review: dict) -> bool:
        text = normalise(full_text(review))
        return any(p.search(text) for p in self.leave)
