"""拿标准答案给两种做法打分，并按事先写好的规则判断用哪种。

    python scripts/score.py choose                                   # 挑选份，标准答案在 data/gold/choose.csv
    python scripts/score.py blind --labels 别人标好的文件.jsonl --by "谁标的"
                                                                    # 盲标份，每行 {"id":…, "labels":[…], "leaving":true/false}
    python scripts/score.py blind                                    # 已经导入过，从 data/gold/blind.csv 重算
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import stats, store  # noqa: E402

MARGIN, MIN_GOLD, USABLE, PASS = 0.05, 5, 0.6, 0.6     # 事先写在设计稿里的四条线


def load_csv(path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_labels(path, cats: list[str], want: set) -> list[dict]:
    """读别人标好的文件并检查：编号要一一对上，类别要在清单里，不许重复。"""
    rows, seen = [], set()
    for i, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        x = json.loads(line)
        labels = x["labels"].split() if isinstance(x["labels"], str) else list(x["labels"])
        if x["id"] not in want:
            raise ValueError(f"第 {i} 行的编号不在这一份里：{x['id']}")
        if x["id"] in seen:
            raise ValueError(f"第 {i} 行的编号重复了：{x['id']}")
        if bad := [c for c in labels if c not in cats]:
            raise ValueError(f"第 {i} 行有清单里没有的类别：{bad}")
        seen.add(x["id"])
        rows.append({"key": x["id"], "labels": " ".join(sorted(set(labels))), "leaving": int(bool(x.get("leaving", False)))})
    if missing := want - seen:
        raise ValueError(f"还有 {len(missing)} 条没有标")
    return rows


def matrix(cells: list[str], cats: list[str]) -> np.ndarray:
    return np.array([[c in s.split() for c in cats] for s in cells], dtype=bool).reshape(len(cells), len(cats))


def compare(gold: list[dict], pred: dict[str, dict], cats: list[str]) -> dict:
    """两种做法的总分、差距和每一类的分，加上按规则该用哪种。"""
    keys = [g["key"] for g in gold]
    G = matrix([g["labels"] for g in gold], cats)
    P = {m: matrix([pred[k][m].replace("-", "") for k in keys], cats) for m in ("rules", "model")}
    cols = np.flatnonzero(G.sum(0) >= MIN_GOLD)
    out = {"n": len(keys), "min_gold": MIN_GOLD, "macro_over": [cats[j] for j in cols], "model_missing": sum(pred[k]["model"] == "-" for k in keys)}
    for m in ("rules", "model"):
        per = {c: stats.prf(G[:, j], P[m][:, j]) for j, c in enumerate(cats)}
        none = ~G.any(1)
        out[m] = {"macro_f1": stats.macro_f1(G, P[m], cols), "macro_ci": stats.boot(lambda i, m=m: stats.macro_f1(G[i], P[m][i], cols), len(keys)),
                  "micro_f1": stats.micro_f1(G, P[m]), "false_on_empty": float(P[m][none].any(1).mean()) if none.any() else None,
                  "n_empty": int(none.sum()), "per_label": per,
                  "weak": [c for c, x in per.items() if x["n_gold"] >= MIN_GOLD and min(x["precision"] or 0, x["recall"] or 0) < USABLE]}
    diff = out["model"]["macro_f1"] - out["rules"]["macro_f1"]
    lo, hi = stats.boot(lambda i: stats.macro_f1(G[i], P["model"][i], cols) - stats.macro_f1(G[i], P["rules"][i], cols), len(keys))
    pick = "model" if diff >= MARGIN and lo > 0 and not out["model_missing"] else "rules"
    leave = {m: stats.prf([int(g["leaving"]) for g in gold], [pred[k][f"leaving_{m}"] in ("1", 1) for k in keys]) for m in ("rules", "model")}
    return {**out, "diff": diff, "diff_ci": [lo, hi], "pick": pick, "good_enough": bool(out[pick]["macro_f1"] >= PASS), "leaving": leave}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=["explore", "choose", "blind"])
    ap.add_argument("--labels")
    ap.add_argument("--by", default="")
    a = ap.parse_args()
    cats = list(store.load_yaml(ROOT / "config" / "categories.yaml")["categories"])
    pred = {r["key"]: r for r in load_csv(ROOT / "data" / "labels.csv") if r["part"] == a.part}
    if a.part == "blind":       # 用冻结下来的那份预测算分，不用后来可能改过的
        pred = {r["key"]: r for r in load_csv(ROOT / "results" / "blind_predictions.csv")}
    gold_file = ROOT / "data" / "gold" / f"{a.part}.csv"
    by_file = ROOT / "data" / "gold" / "blind_by.txt"
    if a.labels:
        if a.part != "blind" or not a.by:
            sys.exit("导入标签要写 blind，并用 --by 说明是谁标的")
        rows = read_labels(a.labels, cats, set(pred))
        with open(gold_file, "w", encoding="utf-8", newline="\n") as f:
            w = csv.DictWriter(f, ["key", "labels", "leaving"], lineterminator="\n")
            w.writeheader()
            w.writerows(sorted(rows, key=lambda r: r["key"]))
        store.write_text(by_file, a.by + "\n")
    if not gold_file.exists():
        sys.exit(f"还没有标准答案：{gold_file.name}")
    res = compare(load_csv(gold_file), pred, cats)
    if a.part == "blind":
        res["labelled_by"] = by_file.read_text(encoding="utf-8").strip()
    store.write_json(ROOT / "results" / f"accuracy_{a.part}.json", res)
    now = store.load_yaml(ROOT / "config" / "choice.yaml")["method"]
    print(f"{res['n']} 条。关键词 {res['rules']['macro_f1']:.2f}，大模型 {res['model']['macro_f1']:.2f}，差 {res['diff']:+.2f}"
          f"（{res['diff_ci'][0]:+.2f} 到 {res['diff_ci'][1]:+.2f}）。按规则该用 {res['pick']}，现在用的是 {now}。")
    if a.part == "blind" and res["pick"] != now:
        print("结论和现在用的不一样：请把 config/choice.yaml 的 method 改过来，再运行 python scripts/reproduce.py")


if __name__ == "__main__":
    main()
