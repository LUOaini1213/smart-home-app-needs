"""用本机大模型给评论挑类别，每条立刻存盘，断了接着跑。先运行 scripts/split.py。

    python scripts/run_llm.py --part explore [--minutes 9] [--limit 5] [--prompt v1]
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import llm, store  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, help="explore、choose、blind、rest，或 all")
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--minutes", type=float, default=9)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--gpu-layers", type=int, default=34, help="先把模型的多少层放进显卡；显存不够就改小")
    a = ap.parse_args()
    cats = store.load_yaml(ROOT / "config" / "categories.yaml")["categories"]
    system = llm.system_prompt((ROOT / "prompts" / f"{a.prompt}.md").read_text(encoding="utf-8").strip(), cats)
    out = ROOT / "local" / "llm" / f"{a.prompt}.jsonl"
    done = {r["key"] for r in store.read_jsonl(out)}
    src = ROOT / "local" / ("explore.jsonl" if a.part == "explore" else "sample.jsonl")
    todo = [r for r in store.read_jsonl(src) if a.part in ("all", r["part"]) and r["key"] not in done]
    todo = todo[:a.limit] if a.limit else todo
    if todo:
        llm.preload(a.gpu_layers)
    end, n, t0 = time.time() + a.minutes * 60, 0, time.time()
    for r in todo:
        if time.time() > end:
            break
        store.append_jsonl(out, {**llm.classify(r, system, cats), "prompt": a.prompt})
        n += 1
    print(f"做了 {n} 条，还差 {len(todo) - n} 条，平均每条 {(time.time() - t0) / max(n, 1):.1f} 秒")


if __name__ == "__main__":
    main()
