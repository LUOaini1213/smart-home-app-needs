"""从 data/labels.csv 算占比、国家差别和先后表，写进 results/。不需要评论原文，不需要大模型。"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from score import load_csv, matrix  # noqa: E402
from shn import rank, stats, store  # noqa: E402


def share_block(L, mask, cats, min_n) -> dict:
    n = int(mask.sum())
    cells = {}
    for j, c in enumerate(cats):
        k = int(L[mask, j].sum())
        lo, hi = stats.wilson(k, n)
        cells[c] = {"k": k, "share": k / n if n else None, "lo": lo, "hi": hi}
    return {"n": n, "enough": n >= min_n, "cats": cells}


def error_factor(cats, method) -> tuple[dict, str]:
    """标准答案有几条 ÷ 程序说有几条。程序多报的类小于 1，少报的类大于 1。有盲标结果就用盲标的，没有就用挑选份的。"""
    for part in ("blind", "choose"):
        f = ROOT / "results" / f"accuracy_{part}.json"
        if f.exists():
            per = store.read_json(f)[method]["per_label"]
            return {c: per[c]["n_gold"] / per[c]["n_pred"] if per[c]["n_pred"] else 1.0 for c in cats}, part
    return dict.fromkeys(cats, 1.0), ""


def analyze(rows, cats, cfg, method, factor=None, factor_from="") -> tuple[dict, dict]:
    L = matrix([r[method] for r in rows], cats)
    app, country = np.array([r["app"] for r in rows]), np.array([r["country"] for r in rows])
    stars, leaving = np.array([int(r["stars"]) for r in rows]), np.array([r[f"leaving_{method}"] == "1" for r in rows])
    apps, countries, min_n = list(cfg["apps"]), list(cfg["countries"]), cfg["min_n"]
    shares = {"method": method, "min_n": min_n, "all": share_block(L, np.ones(len(rows), bool), cats, min_n),
              "by_app": {a: share_block(L, app == a, cats, min_n) for a in apps},
              "by_country": {c: share_block(L, country == c, cats, min_n) for c in countries},
              "sea": share_block(L, np.isin(country, ["sg", "my"]), cats, min_n),
              "by_cell": {f"{a}_{c}": share_block(L, (app == a) & (country == c), cats, min_n) for a in apps for c in countries}}
    judged = [c for c in countries if shares["by_country"][c]["enough"]]
    tests = [{"country": c, "cat": cats[j], **stats.shuffle_test(L[:, j], country == c, app)} for c in judged for j in range(len(cats))]
    usable = [t for t in tests if t["p"] is not None]
    for t, ok in zip(usable, stats.benjamini_hochberg([t["p"] for t in usable]), strict=True):
        t["differs"] = ok
    shares["judged_countries"], shares["country_tests"] = judged, tests

    p = rank.parts(L, stars, leaving, country, judged, min_n)
    keep = rank.stability(L, stars, leaving, country, np.array([f"{a}_{c}" for a, c in zip(app, country, strict=True)]), judged, min_n)
    orders = {how: [cats[j] for j in rank.order(rank.score(p, how))] for how in [*rank.WEIGHTS, "product"]}
    s = rank.score(p)
    fac = np.array([(factor or {}).get(c, 1.0) for c in cats])
    fixed = p["share"] * fac
    q = {**p, "reach": np.clip(fixed / fixed[p["ranked"]].max(), 0, 1) if p["ranked"].any() else p["reach"]}
    corrected = {"from": factor_from, "order": [cats[j] for j in rank.order(rank.score(q))],
                 "share": {c: float(fixed[j]) for j, c in enumerate(cats)}}
    pri = {"method": method, "weights": rank.WEIGHTS, "judged_countries": judged, "orders": orders, "corrected": corrected,
           "top1_same": len({o[0] for o in orders.values()}) == 1,
           "top5_same": len({frozenset(o[:5]) for o in orders.values()}) == 1,
           "table": [{"cat": c, "n": int(p["n"][j]), "share": float(p["share"][j]), "one_star": float(p["one_star"][j]),
                      "leaving": float(p["leaving"][j]), "countries_top3": int(p["countries_top3"][j]), "ranked": bool(p["ranked"][j]),
                      "reach_score": float(p["reach"][j]), "severity_score": float(p["severity"][j]), "agree_score": float(p["agree"][j]),
                      "score": float(s[j]), "p_first": float(keep["first"][j]), "p_top5": float(keep["top5"][j])}
                     for j, c in enumerate(cats)]}
    first, up = orders["main"][0], cats.index("update")
    pri["first_with_update"] = float(L[L[:, cats.index(first)], up].mean())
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
            out[m] = analyze(rows, cats, cfg, m, *error_factor(cats, m))
    store.write_json(ROOT / "results" / "shares.json", out[method][0])
    store.write_json(ROOT / "results" / "priority.json", out[method][1])
    other = {"rules": "model", "model": "rules"}[method]
    if other in out:        # 另一种做法算出来的先后，用来看结论靠不靠分类办法
        store.write_json(ROOT / "results" / "priority_other_method.json", out[other][1])
    print("占比和先后表算好了，用的是", method)


if __name__ == "__main__":
    main()
