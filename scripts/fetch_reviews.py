"""取评论，存到本机的 local/raw/（不进仓库）。可以反复运行，没取到的页下次接着取。

    python scripts/fetch_reviews.py [--minutes 10]
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import fetch, store  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    data = ROOT / "local"
    state_file = data / "pages_done.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {"done": [], "last": {}, "rounds": 0}
    done = {tuple(x) for x in state["done"]}
    todo = [(ap_, c, p) for p in range(1, fetch.MAX_PAGES + 1) for ap_ in cfg["apps"] for c in cfg["countries"]
            if (ap_, c, p) not in done and p <= state["last"].get(f"{ap_}_{c}", fetch.MAX_PAGES)]

    def on_page(item, rows):
        path = data / "raw" / f"{item[0]}_{item[1]}.jsonl"
        store.write_jsonl(path, fetch.dedupe(store.read_jsonl(path) + rows))
        state["done"].append(list(item))
        if min(x["date"] for x in rows) < cfg["since"]:     # 已经翻到要分析的日期之前，更旧的页不用取
            k = f"{item[0]}_{item[1]}"
            state["last"][k] = min(item[2], state["last"].get(k, fetch.MAX_PAGES))
        store.write_text(state_file, json.dumps(state))

    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    res = fetch.sweep(todo, cfg["apps"], on_page=on_page, workers=a.workers, start=state["rounds"],
                      skip=lambda x: x[2] > state["last"].get(f"{x[0]}_{x[1]}", fetch.MAX_PAGES),
                      deadline=time.time() + a.minutes * 60)
    for k, v in res["last"].items():
        state["last"][f"{k[0]}_{k[1]}"] = min(v, state["last"].get(f"{k[0]}_{k[1]}", fetch.MAX_PAGES))
    state["rounds"] = res["rounds"]
    store.write_text(state_file, json.dumps(state))
    store.append_jsonl(data / "pull_log.jsonl", {"started": started, "requests": res["requests"],
                                                 "pages_with_data": res["pages_with_data"], "left": len(res["left"])})
    print(res["requests"], "次请求，", res["pages_with_data"], "次有内容，还差", len(res["left"]), "页")


if __name__ == "__main__":
    main()
