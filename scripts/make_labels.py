"""把关键词和大模型的结果合成一张不带原文的表 data/labels.csv，另存一份盲标份的预测。需要本机的评论原文。"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import store  # noqa: E402
from shn.rules import KeywordRules  # noqa: E402

FIELDS = ["key", "app", "country", "date", "stars", "part", "rules", "model", "leaving_rules", "leaving_model"]


def used(rows: list[dict], n_rest: int) -> list[dict]:
    """「其余」份只用前 n_rest 条。这一份在抽样时已经随机打乱，所以少用几条不会偏向哪一边。"""
    rest = [r for r in rows if r["part"] == "rest"]
    return [r for r in rows if r["part"] != "rest"] + rest[:n_rest]


def table(rows, rules, by_model) -> list[dict]:
    """model 一栏写「-」表示大模型还没有跑到这一条；空着表示跑过了，没有选任何类别。"""
    out = []
    for r in rows:
        m = by_model.get(r["key"])
        out.append({"key": r["key"], "app": r["app"], "country": r["country"], "date": r["date"], "stars": r["stars"], "part": r["part"],
                    "rules": " ".join(sorted(rules.classify(r))), "model": "-" if m is None else " ".join(m["final"]),
                    "leaving_rules": int(rules.leaving(r)), "leaving_model": "-" if m is None else int(m["leaving"])})
    return sorted(out, key=lambda x: x["key"])


def write_csv(path, rows, fields):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    choice = store.load_yaml(ROOT / "config" / "choice.yaml")
    by_model = {r["key"]: r for r in store.read_jsonl(ROOT / "local" / "llm" / f"{choice['prompt']}.jsonl")}
    rows = table(used(store.read_jsonl(ROOT / "local" / "sample.jsonl"), choice["rest_used"]), KeywordRules(ROOT / "config" / "keywords.yaml"), by_model)
    write_csv(ROOT / "data" / "labels.csv", rows, FIELDS)
    (ROOT / "results").mkdir(exist_ok=True)
    write_csv(ROOT / "results" / "blind_predictions.csv", [r for r in rows if r["part"] == "blind"], ["key", "rules", "model", "leaving_rules", "leaving_model"])
    q = [x for r in rows if r["key"] in by_model for x in by_model[r["key"]]["quotes"]]
    runs = [by_model[r["key"]] for r in rows if r["key"] in by_model]
    if runs:
        store.write_json(ROOT / "results" / "model_health.json", {
            "reviews": len(runs), "no_result": sum(x["status"] != "ok" for x in runs), "bad_format": sum(x["bad_format"] for x in runs),
            "quotes": len(q), "quotes_not_found": sum(x["check"] == "made_up" for x in q), "cut": sum(x["cut"] for x in runs),
            "median_seconds": sorted(x["seconds"] for x in runs)[len(runs) // 2]})
    print(len(rows), "条，大模型做过", len(runs), "条")


if __name__ == "__main__":
    main()
