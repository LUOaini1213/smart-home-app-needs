"""从取到的评论里抽样，并切成盲标、摸底、挑选、其余四份。种子固定。

    python scripts/split.py --explore-only          # 先抽摸底份
    python scripts/split.py [--blind-out 路径]      # 取完以后再抽其余三份
"""
import argparse
import collections
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import store  # noqa: E402

PARTS = (("blind", 200), ("choose", 150))
EXPLORE = ROOT / "data" / "explore_keys.txt"


def draw_explore(reviews: list[dict], cfg: dict, n: int = 100) -> list[str]:
    """摸底份先抽：评论还在陆续取的时候就要读，所以单独定下来，存成编号清单。每格最多 8 条，照顾到各应用各国家。"""
    rng = random.Random(cfg["seed"])
    rows = [r for r in sorted(reviews, key=lambda r: r["key"]) if r["date"] >= cfg["since"] and r["stars"] <= cfg["max_stars"]]
    rng.shuffle(rows)
    seen, out = collections.Counter(), []
    for r in rows:
        cell = (r["app"], r["country"])
        if len(out) < n and seen[cell] < 8:
            seen[cell] += 1
            out.append(r["key"])
    return out


def split(reviews: list[dict], cfg: dict, explore: list[str]) -> list[dict]:
    """每格最多抽 per_cell 条（摸底份已经占掉的算在内），其余整体打乱切开。输入先按编号排好，和取的先后无关。"""
    rng = random.Random(cfg["seed"])
    cells = collections.defaultdict(list)
    for r in sorted(reviews, key=lambda r: r["key"]):
        if r["date"] >= cfg["since"] and r["stars"] <= cfg["max_stars"]:
            cells[(r["app"], r["country"])].append(r)
    picked, known, out = [], set(explore), []
    for cell in sorted(cells):
        used = [r for r in cells[cell] if r["key"] in known]
        rows = [r for r in cells[cell] if r["key"] not in known]
        out += [{**r, "part": "explore"} for r in used]
        picked += rng.sample(rows, min(len(rows), max(cfg["per_cell"] - len(used), 0)))
    rng.shuffle(picked)
    i = 0
    for name, n in PARTS:
        out += [{**r, "part": name} for r in picked[i:i + n]]
        i += n
    return out + [{**r, "part": "rest"} for r in picked[i:]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind-out", default=str(ROOT / "local" / "blind.jsonl"))
    ap.add_argument("--explore-only", action="store_true", help="只抽摸底份")
    a = ap.parse_args()
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    every = [r for p in sorted((ROOT / "local" / "raw").glob("*.jsonl")) for r in store.read_jsonl(p)]
    if a.explore_only:
        if EXPLORE.exists():
            sys.exit("摸底份已经抽过了")
        store.write_text(EXPLORE, "\n".join(draw_explore(every, cfg)) + "\n")
        return
    rows = split(every, cfg, EXPLORE.read_text(encoding="utf-8").split())
    store.write_jsonl(ROOT / "local" / "sample.jsonl", rows)
    names = {k: v["name"] for k, v in cfg["apps"].items()}
    store.write_jsonl(a.blind_out, [{"id": r["key"], "stars": r["stars"], "title": r["title"], "text": r["text"],
                                     "country": cfg["countries"][r["country"]], "app": names[r["app"]]}
                                    for r in rows if r["part"] == "blind"])
    # 每格取到多少、低分多少、抽了多少，写进仓库
    count = collections.Counter
    window = [r for r in every if r["date"] >= cfg["since"]]
    got, low = count((r["app"], r["country"]) for r in window), count((r["app"], r["country"]) for r in window if r["stars"] <= cfg["max_stars"])
    took = count((r["app"], r["country"]) for r in rows)
    oldest = {(a_, c): min((r["date"] for r in window if (r["app"], r["country"]) == (a_, c)), default=None)
              for a_ in cfg["apps"] for c in cfg["countries"]}
    store.write_json(ROOT / "data" / "cells.json", {
        "fetched_total": len(every), "in_window": len(window), "low_star": sum(low.values()), "sampled": len(rows),
        "newest": max(r["date"] for r in every), "parts": count(r["part"] for r in rows),
        "cells": [{"app": a_, "country": c, "in_window": got[a_, c], "low_star": low[a_, c], "sampled": took[a_, c], "oldest": oldest[a_, c]}
                  for a_ in cfg["apps"] for c in cfg["countries"]]})
    print("抽了", len(rows), "条：", dict(count(r["part"] for r in rows)))


if __name__ == "__main__":
    main()
