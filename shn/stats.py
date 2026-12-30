"""用到的统计：占比的误差范围、准确率、重抽样、打乱国家标签的检验。都能手算小例子。"""
from __future__ import annotations

import math

import numpy as np

Z95 = 1.959964


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """占比 k/n 的 95% 区间（Wilson 区间）。条数少、占比接近 0 时也不会跑到 0 以下。"""
    if n == 0:
        return (0.0, 1.0)
    p, z2 = k / n, z * z
    mid = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return (0.0 if k == 0 else max(0.0, mid - half), 1.0 if k == n else min(1.0, mid + half))


def prf(gold, pred) -> dict:
    """一类的查准率、查全率、F1。没有可算的写 None，不写 0。"""
    g, p = np.asarray(gold, bool), np.asarray(pred, bool)
    tp, fp, fn = int((g & p).sum()), int((~g & p).sum()), int((g & ~p).sum())
    return {"n_gold": tp + fn, "n_pred": tp + fp, "tp": tp,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None}


def macro_f1(G: np.ndarray, P: np.ndarray, cols=None) -> float:
    """每一类先算 F1 再平均，大类小类一样重。cols 指定哪几类参加；标准答案和预测里都没有的类不参加。"""
    if cols is not None:
        G, P = G[:, cols], P[:, cols]
    tp, fp, fn = (G & P).sum(0), (~G & P).sum(0), (G & ~P).sum(0)
    den = 2 * tp + fp + fn
    ok = den > 0
    return float((2 * tp[ok] / den[ok]).mean()) if ok.any() else 0.0


def micro_f1(G: np.ndarray, P: np.ndarray) -> float:
    """所有类的对错放在一起算 F1，大类占的份量大。"""
    tp, fp, fn = (G & P).sum(), (~G & P).sum(), (G & ~P).sum()
    return float(2 * tp / (2 * tp + fp + fn)) if tp + fp + fn else 0.0


def boot(fn, n: int, reps: int = 2000, seed: int = 20261230) -> tuple[float, float]:
    """按评论重抽样，给 fn(抽中的下标) 的 95% 区间。"""
    rng = np.random.default_rng(seed)
    vals = [fn(rng.integers(0, n, n)) for _ in range(reps)]
    return tuple(float(x) for x in np.percentile(vals, [2.5, 97.5]))


def gap(hit: np.ndarray, here: np.ndarray) -> float:
    """这个国家的占比减去其余国家的占比。"""
    return float(hit[here].mean() - hit[~here].mean())


def within_app_gap(hit: np.ndarray, here: np.ndarray, app: np.ndarray) -> float:
    """同一款应用里，这个国家和别国的占比差多少；几款应用按「能比的条数」加权平均。

    权重用 n1×n0÷(n1+n0)：两边条数都多的应用说话更算数。只在一边有评论的应用没法比，不参加。
    """
    top = low = 0.0
    for a in np.unique(app):
        m = app == a
        n1, n0 = int((m & here).sum()), int((m & ~here).sum())
        if n1 and n0:
            w = n1 * n0 / (n1 + n0)
            top += w * (hit[m & here].mean() - hit[m & ~here].mean())
            low += w
    return float(top / low) if low else float("nan")


def shuffle_test(hit, here, app, reps: int = 2000, seed: int = 20261230) -> dict:
    """在每款应用内部把国家标签打乱，看这么大的差距碰巧出现的机会。两个方向都算。"""
    hit, here, app = np.asarray(hit, float), np.asarray(here, bool), np.asarray(app)
    real = within_app_gap(hit, here, app)
    if math.isnan(real):
        return {"gap": None, "p": None}
    rng, blocks, more = np.random.default_rng(seed), [np.flatnonzero(app == a) for a in np.unique(app)], 0
    for _ in range(reps):
        h = here.copy()
        for b in blocks:
            h[b] = here[b][rng.permutation(len(b))]
        more += abs(within_app_gap(hit, h, app)) >= abs(real) - 1e-12
    return {"gap": real, "p": (more + 1) / (reps + 1)}


def benjamini_hochberg(ps: list[float], q: float = 0.05) -> list[bool]:
    """一次比很多个时，控制「说有差别、其实没有」的比例。把机会从小到大排，第 i 个要小于 q×i÷总数。"""
    order, m, last = np.argsort(ps), len(ps), -1
    for i, j in enumerate(order, 1):
        if ps[j] <= q * i / m:
            last = i
    ok = [False] * m
    for j in order[:max(last, 0)]:
        ok[j] = True
    return ok
