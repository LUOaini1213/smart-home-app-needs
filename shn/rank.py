"""先做哪件事：每类三个 0 到 1 的分，按写明的权重合成一个先后分。"""
from __future__ import annotations

import numpy as np

# 名字：(提的人多不多, 有多严重, 各国一不一致)。main 是事先定的，其余用来看结论稳不稳。
WEIGHTS = {"main": (0.5, 0.3, 0.2), "equal": (1 / 3, 1 / 3, 1 / 3), "severity": (0.3, 0.5, 0.2), "reach": (1.0, 0.0, 0.0)}
NO_AGREE = (0.625, 0.375, 0.0)      # 去掉「各国一不一致」，其余两项按原来的比例放大
TOP_K = 3       # 「排进前三」


def parts(L: np.ndarray, stars: np.ndarray, leaving: np.ndarray, country: np.ndarray, judged: list, min_n: int, factor=1.0) -> dict:
    """L 是「评论 × 类别」的对错表。judged 是条数够、能下结论的国家。提到不足 min_n 条的类不参加排名。
    factor 是每一类的修正数：标准答案有几条 ÷ 程序说有几条。程序多报的类小于 1。"""
    n = L.sum(0)
    share = L.mean(0) * factor
    one = np.array([(stars[L[:, j]] == 1).mean() if n[j] else 0.0 for j in range(L.shape[1])])
    go = np.array([leaving[L[:, j]].mean() if n[j] else 0.0 for j in range(L.shape[1])])
    ranked = n >= min_n

    def scale(x):
        top = x[ranked].max() if ranked.any() else 0.0
        return x / top if top > 0 else np.zeros_like(x)

    in_top = np.zeros(L.shape[1])
    for c in judged:
        s = L[country == c].mean(0) * factor
        cut = np.sort(s)[-TOP_K]
        in_top += (s >= cut) & (s > 0)
    return {"n": n, "share": share, "one_star": one, "leaving": go, "countries_top3": in_top, "ranked": ranked,
            "reach": np.clip(scale(share), 0, 1), "severity": np.clip((scale(one) + scale(go)) / 2, 0, 1),
            "agree": in_top / max(len(judged), 1)}


def score(p: dict, how: str | tuple = "main") -> np.ndarray:
    """0 到 100 的先后分。how 是一套权重的名字，或者直接给三个权重。不参加排名的类记 -1。"""
    if how == "product":
        s = p["reach"] * p["severity"] * p["agree"]
    else:
        a, b, c = WEIGHTS[how] if isinstance(how, str) else how
        s = a * p["reach"] + b * p["severity"] + c * p["agree"]
    return np.where(p["ranked"], 100 * s, -1.0)


def order(s: np.ndarray) -> list[int]:
    """从高到低排，只留参加排名的。"""
    return [int(j) for j in np.argsort(-s, kind="stable") if s[j] >= 0]


def stability(L, stars, leaving, country, cell, judged, min_n, factors=None, reps: int = 1000, seed: int = 20261230) -> dict:
    """每个「应用加国家」的格子里重新抽评论，看每一类有多少次排第一、多少次进前五。factors 是修正数的重抽结果，每次用一行。"""
    rng = np.random.default_rng(seed)
    blocks = [np.flatnonzero(cell == c) for c in np.unique(cell)]
    first, top5 = np.zeros(L.shape[1]), np.zeros(L.shape[1])
    for r in range(reps):
        i = np.concatenate([b[rng.integers(0, len(b), len(b))] for b in blocks])
        o = order(score(parts(L[i], stars[i], leaving[i], country[i], judged, min_n, 1.0 if factors is None else factors[r])))
        if o:
            first[o[0]] += 1
        top5[o[:5]] += 1
    return {"first": first / reps, "top5": top5 / reps}
