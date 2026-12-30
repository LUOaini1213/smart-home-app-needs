"""请人再标一遍，看 AI 助手的标准答案靠不靠得住。

    python scripts/second_look.py make [--n 40] [--out 表格.csv]            # 从盲标份随机挑几条，做成能用表格软件打开的文件，需要本机的评论原文
    python scripts/second_look.py compare --labels 表格.csv --by "谁标的"    # 填好以后，和 AI 助手的标签比

表格里没有 AI 助手的标签，也没有程序的预测。做出来的表格有评论原文，只放本机，不进仓库。
"""
import argparse
import csv
import io
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from score import load_csv  # noqa: E402
from shn import stats, store  # noqa: E402

DONE, LEAVE, NO = "看完了填1", "说自己要走", {"", "0", "否", "无", "不是"}


def pick(rows: list[dict], n: int, seed: int = 20261230) -> list[dict]:
    """从盲标份里随机挑 n 条。先按编号排好再抽，结果不跟着文件里的先后变。"""
    return random.Random(seed).sample(sorted((r for r in rows if r["part"] == "blind"), key=lambda r: r["key"]), n)


def sheet(rows: list[dict], cats: dict, cfg: dict) -> list[dict]:
    """一行一条评论，每类问题一栏空着等人填。"""
    return [{"编号": r["key"], "应用": cfg["apps"][r["app"]]["name"], "国家": cfg["countries"][r["country"]], "星级": r["stars"], "标题": r["title"], "正文": r["text"],
             **{v["name"]: "" for v in cats.values()}, LEAVE: "", DONE: ""} for r in rows]


def read_sheet(path) -> list[dict]:
    """表格软件另存成 csv 时，可能是 UTF-8，也可能是中文系统的老编码，两种都认。"""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030")
    return list(csv.DictReader(io.StringIO(text, newline="")))


def compare(filled: list[dict], gold: dict[str, dict], cats: dict) -> dict:
    """只算写了「看完了」的行。空着、0、否都算没有这类问题。"""
    yes = lambda x: (x or "").strip() not in NO     # noqa: E731
    rows = [r for r in filled if yes(r[DONE])]
    if not rows:
        raise ValueError(f"没有一行填了「{DONE}」")
    if bad := [r["编号"] for r in rows if r["编号"] not in gold]:
        raise ValueError(f"这些编号不在盲标份里：{bad[:3]}")
    person = [{c for c, v in cats.items() if yes(r[v["name"]])} for r in rows]
    ai = [set(gold[r["编号"]]["labels"].split()) for r in rows]
    both = sum(len(p & a) for p, a in zip(person, ai, strict=True))
    total = sum(map(len, person)) + sum(map(len, ai))
    return {"n": len(rows), "not_done": len(filled) - len(rows), "same_set": sum(p == a for p, a in zip(person, ai, strict=True)),
            "overlap": 2 * both / total if total else 1.0,
            "per_label": {c: {"person": sum(c in p for p in person), "ai": sum(c in a for a in ai), "both": sum(c in p and c in a for p, a in zip(person, ai, strict=True))} for c in cats},
            "leaving": stats.prf([yes(r[LEAVE]) for r in rows], [gold[r["编号"]]["leaving"] == "1" for r in rows])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["make", "compare"])
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--out", default=str(ROOT / "local" / "second_look.csv"))
    ap.add_argument("--labels")
    ap.add_argument("--by", default="")
    a = ap.parse_args()
    cats = store.load_yaml(ROOT / "config" / "categories.yaml")["categories"]
    if a.what == "make":
        rows = sheet(pick(store.read_jsonl(ROOT / "local" / "sample.jsonl"), a.n), cats, store.load_yaml(ROOT / "config" / "apps.yaml"))
        with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print("写好", len(rows), "条：", a.out)
        return
    if not a.labels or not a.by:
        sys.exit("要写 --labels 和 --by")
    res = {"labelled_by": a.by, **compare(read_sheet(a.labels), {g["key"]: g for g in load_csv(ROOT / "data" / "gold" / "blind.csv")}, cats)}
    store.write_json(ROOT / "results" / "second_look.json", res)
    print(f"{res['n']} 条里，{res['same_set']} 条和 AI 助手选得完全一样，标签重合 {res['overlap']:.0%}。还有 {res['not_done']} 条没填完。")
    for c, v in res["per_label"].items():
        print(f"  {cats[c]['name']}：你说 {v['person']} 条，AI 助手说 {v['ai']} 条，都说有的 {v['both']} 条")


if __name__ == "__main__":
    main()
