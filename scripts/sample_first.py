"""从排第一那类评论里随机抽 80 条来细读（不碰盲标份），看问题具体是什么。只把编号写进仓库，原文只打印在本机。

    python scripts/sample_first.py broken
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import store  # noqa: E402

N, SEED = 80, 20261230


def pick(rows, by_model, cat) -> list[dict]:
    """抽样时已经随机打乱，这里从摸底份和挑选份里，大模型判为这一类的评论中再随机抽。"""
    pool = sorted((r for r in rows if r["part"] in ("explore", "choose") and cat in by_model.get(r["key"], {"final": []})["final"]), key=lambda r: r["key"])
    return random.Random(SEED).sample(pool, min(N, len(pool)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cat = sys.argv[1]
    prompt = store.load_yaml(ROOT / "config" / "choice.yaml")["prompt"]
    by_model = {r["key"]: r for r in store.read_jsonl(ROOT / "local" / "llm" / f"{prompt}.jsonl")}
    got = pick(store.read_jsonl(ROOT / "local" / "sample.jsonl"), by_model, cat)
    store.write_text(ROOT / "local" / "first_keys.txt", "\n".join(r["key"] for r in got) + "\n")
    for i, r in enumerate(got):
        q = [x["quote"] for x in by_model[r["key"]]["quotes"] if x["label"] == cat]
        print(f"[{i}] {r['app']}/{r['country']} {r['stars']}* {r['title']} || {' '.join(r['text'].split())[:400]} || 模型抄的：{q}")


if __name__ == "__main__":
    main()
