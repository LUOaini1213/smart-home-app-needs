"""从 data/labels.csv 算占比、国家差别和先后表，写进 results/。不需要评论原文，不需要大模型。"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from score import load_csv, matrix  # noqa: E402
from shn import rank, stats, store  # noqa: E402


REPS = 1000
BIG = 100       # 只看够这么多条的国家，再排一遍


def checked(rows, cats, method) -> tuple[np.ndarray, np.ndarray, list]:
    """有标准答案、又没有用来调规则和提示词的评论：挑选份，加上盲标份（标好以后）。返回标准答案、程序的结果、用了哪几份。"""
    gold, parts = [], []
    for part in ("choose", "blind"):
        f = ROOT / "data" / "gold" / f"{part}.csv"
        if f.exists():
            gold += load_csv(f)
            parts.append(part)
    pred = {r["key"]: r[method] for r in rows}
    return matrix([g["labels"] for g in gold], cats), matrix([pred[g["key"]] for g in gold], cats), parts


def factors(G, P, reps: int = REPS, seed: int = 20261230) -> tuple[np.ndarray, np.ndarray]:
    """修正数 = 标准答案有几条 ÷ 程序说有几条。第二个返回值是把这些评论重抽 reps 次得到的修正数，用来算误差范围。"""
    one = np.where(P.sum(0) > 0, G.sum(0) / np.maximum(P.sum(0), 1), 1.0)
    rng, many = np.random.default_rng(seed), []
    for _ in range(reps):
        i = rng.integers(0, len(G), len(G))
        many.append((G[i].sum(0) + 0.5) / (P[i].sum(0) + 0.5))
    return one, np.array(many)


def share_block(L, mask, cats, min_n, fac, facs, seed: int = 20261230) -> dict:
    """占比 = 程序数出来的占比 × 修正数。误差范围把「碰巧抽到哪些评论」和「修正数本身不准」都算进去。"""
    n = int(mask.sum())
    rng, cells = np.random.default_rng(seed), {}
    for j, c in enumerate(cats):
        k = int(L[mask, j].sum())
        draws = np.minimum(rng.beta(k + 0.5, n - k + 0.5, len(facs)) * facs[:, j], 1)
        lo, hi = np.percentile(draws, [2.5, 97.5])
        share = min(k / n * fac[j], 1.0) if n else None
        cells[c] = {"k": k, "raw": k / n if n else None, "share": share, "lo": float(min(lo, share or 0)), "hi": float(max(hi, share or 0))}
    return {"n": n, "enough": n >= min_n, "cats": cells}


def hand_only(rows, cats, cfg, parts=("choose", "blind")) -> dict | None:
    """不用程序，只拿标准答案排一遍：先后会不会只是程序分错造成的。标准答案里不足 min_n 条的类不排。"""
    gold = [g for part in parts if (f := ROOT / "data" / "gold" / f"{part}.csv").exists() for g in load_csv(f)]
    info = {r["key"]: r for r in rows}
    L, country = matrix([g["labels"] for g in gold], cats), np.array([info[g["key"]]["country"] for g in gold])
    stars, leaving = np.array([int(info[g["key"]]["stars"]) for g in gold]), np.array([g["leaving"] == "1" for g in gold])
    judged = [c for c in cfg["countries"] if (country == c).sum() >= cfg["min_n"]]
    p = rank.parts(L, stars, leaving, country, judged, cfg["min_n"])
    return {"n": len(gold), "judged_countries": judged, "orders": {h: [cats[j] for j in rank.order(rank.score(p, h))] for h in [*rank.WEIGHTS, "product"]},
            "count": dict(zip(cats, p["n"].tolist(), strict=True)), "one_star": dict(zip(cats, p["one_star"].tolist(), strict=True))}


def gold_gaps(rows, cats, tests, parts=("choose", "blind")) -> None:
    """过了检验的那几处，只用标准答案再比一次，看方向一不一样。条数很少，不做检验。"""
    gold = [g for part in parts if (f := ROOT / "data" / "gold" / f"{part}.csv").exists() for g in load_csv(f)]
    info = {r["key"]: r for r in rows}
    G, app = matrix([g["labels"] for g in gold], cats).astype(float), np.array([info[g["key"]]["app"] for g in gold])
    country = np.array([info[g["key"]]["country"] for g in gold])
    for t in tests:
        if t.get("differs"):
            t["gap_gold"], t["n_gold"] = stats.within_app_gap(G[:, cats.index(t["cat"])], country == t["country"], app), int((country == t["country"]).sum())


def without_each_country(L, stars, leaving, country, judged, min_n, fac) -> dict[str, int]:
    """把一个国家的评论整个拿掉再排，第一名是哪一类。返回 {国家: 类别的序号}。"""
    out = {}
    for c in judged if len(judged) > 1 else []:
        m = country != c
        out[c] = rank.order(rank.score(rank.parts(L[m], stars[m], leaving[m], country[m], [x for x in judged if x != c], min_n, fac)))[0]
    return out


def first_by(L, stars, leaving, country, judged, min_n, fac) -> dict[str, int]:
    """换各种排法，第一名是哪一类。返回 {排法: 类别的序号}。除了换权重，都是看过盲标结果以后加的。"""
    p = rank.parts(L, stars, leaving, country, judged, min_n, fac)
    out = {f"weights:{h}": rank.order(rank.score(p, h))[0] for h in [*rank.WEIGHTS, "product"]}
    out |= {f"without:{c}": j for c, j in without_each_country(L, stars, leaving, country, judged, min_n, fac).items()}
    out["raw"] = rank.order(rank.score(rank.parts(L, stars, leaving, country, judged, min_n)))[0]
    out["no_agree"] = rank.order(rank.score(p, rank.NO_AGREE))[0]
    big = [c for c in judged if (country == c).sum() >= BIG]
    if big and big != judged:
        out["big_only"] = rank.order(rank.score(rank.parts(L, stars, leaving, country, big, min_n, fac)))[0]
    return out


def german_factors(rows, G, P, cats) -> dict:
    """德语和其余评论分开算修正数，看程序在两边错得是不是差不多。只拿来看，不拿来修正。"""
    gold = [g["key"] for part in ("choose", "blind") if (f := ROOT / "data" / "gold" / f"{part}.csv").exists() for g in load_csv(f)]
    land = {r["key"]: r["country"] for r in rows}
    de = np.array([land[k] == "de" for k in gold])
    return {"n_de": int(de.sum()), "n_other": int((~de).sum()),
            "de": dict(zip(cats, factors(G[de], P[de], 1)[0].tolist(), strict=True)), "other": dict(zip(cats, factors(G[~de], P[~de], 1)[0].tolist(), strict=True))}


def analyze(rows, cats, cfg, method, fac=None, facs=None, fixed_on=()) -> tuple[dict, dict]:
    L = matrix([r[method] for r in rows], cats)
    fac = np.ones(len(cats)) if fac is None else np.asarray(fac)
    facs = np.ones((REPS, len(cats))) if facs is None else facs
    app, country = np.array([r["app"] for r in rows]), np.array([r["country"] for r in rows])
    stars, leaving = np.array([int(r["stars"]) for r in rows]), np.array([r[f"leaving_{method}"] == "1" for r in rows])
    apps, countries, min_n = list(cfg["apps"]), list(cfg["countries"]), cfg["min_n"]

    def block(mask):
        return share_block(L, mask, cats, min_n, fac, facs)

    shares = {"method": method, "min_n": min_n, "fixed_on": list(fixed_on), "factor": dict(zip(cats, fac.tolist(), strict=True)),
              "all": block(np.ones(len(rows), bool)), "by_app": {a: block(app == a) for a in apps},
              "by_country": {c: block(country == c) for c in countries}, "sea": block(np.isin(country, ["sg", "my"])),
              "by_cell": {f"{a}_{c}": block((app == a) & (country == c)) for a in apps for c in countries}}
    judged = [c for c in countries if shares["by_country"][c]["enough"]]
    tests = [{"country": c, "cat": cats[j], **stats.shuffle_test(L[:, j], country == c, app)} for c in judged for j in range(len(cats))]
    usable = [t for t in tests if t["p"] is not None]
    for t, ok in zip(usable, stats.benjamini_hochberg([t["p"] for t in usable]), strict=True):
        t["differs"] = ok
        t["gap_fixed"] = t["gap"] * float(fac[cats.index(t["cat"])])      # 和占比一样，按分错的比例修正
    shares["judged_countries"], shares["country_tests"] = judged, tests

    p = rank.parts(L, stars, leaving, country, judged, min_n, fac)
    cell = np.array([f"{a}_{c}" for a, c in zip(app, country, strict=True)])
    keep = rank.stability(L, stars, leaving, country, cell, judged, min_n, facs, REPS)
    orders = {how: [cats[j] for j in rank.order(rank.score(p, how))] for how in [*rank.WEIGHTS, "product"]}
    raw = [cats[j] for j in rank.order(rank.score(rank.parts(L, stars, leaving, country, judged, min_n)))]
    s = rank.score(p)
    pri = {"method": method, "weights": rank.WEIGHTS, "judged_countries": judged, "orders": orders, "raw_order": raw,
           "top1_same": len({o[0] for o in orders.values()}) == 1,
           "top5_same": len({frozenset(o[:5]) for o in orders.values()}) == 1,
           "table": [{"cat": c, "n": int(p["n"][j]), "share": float(p["share"][j]), "one_star": float(p["one_star"][j]),
                      "leaving": float(p["leaving"][j]), "countries_top3": int(p["countries_top3"][j]), "ranked": bool(p["ranked"][j]),
                      "reach_score": float(p["reach"][j]), "severity_score": float(p["severity"][j]), "agree_score": float(p["agree"][j]),
                      "score": float(s[j]), "p_first": float(keep["first"][j]), "p_top5": float(keep["top5"][j])}
                     for j, c in enumerate(cats)]}
    pri["first_by"] = {how: cats[j] for how, j in first_by(L, stars, leaving, country, judged, min_n, fac).items()}
    up = cats.index("update")
    pri["with_update"] = {c: float(L[L[:, j], up].mean()) if L[:, j].any() else None for j, c in enumerate(cats)}
    pri["table"].sort(key=lambda r: -r["score"])
    pri["all_leaving"], pri["all_one_star"] = float(leaving.mean()), float((stars == 1).mean())
    return shares, pri


def main():
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    cats = list(store.load_yaml(ROOT / "config" / "categories.yaml")["categories"])
    rows = load_csv(ROOT / "data" / "labels.csv")
    method = store.load_yaml(ROOT / "config" / "choice.yaml")["method"]
    out = {}
    for m in ("rules", "model"):
        have = [r for r in rows if r[m] != "-"]
        if m == method and len(have) != len(rows):
            sys.exit(f"选的是 {m}，但还有 {len(rows) - len(have)} 条没有结果")
        if len(have) == len(rows):
            G, P, parts = checked(rows, cats, m)
            out[m] = analyze(rows, cats, cfg, m, *factors(G, P), parts)
            out[m][0]["factor_by_language"] = german_factors(rows, G, P, cats)
            gold_gaps(rows, cats, out[m][0]["country_tests"])
    other = {"rules": "model", "model": "rules"}[method]
    pri = out[method][1]
    pri["hand_only"] = hand_only(rows, cats, cfg)
    pri["first_by"]["hand_only"] = pri["hand_only"]["orders"]["main"][0]
    if other in out:
        pri["first_by"]["other_method"] = out[other][1]["orders"]["main"][0]
    store.write_json(ROOT / "results" / "shares.json", out[method][0])
    store.write_json(ROOT / "results" / "priority.json", pri)
    if other in out:        # 另一种做法算出来的先后，用来看结论靠不靠分类办法
        store.write_json(ROOT / "results" / "priority_other_method.json", out[other][1])
    print("占比和先后表算好了，用的是", method)


if __name__ == "__main__":
    main()
