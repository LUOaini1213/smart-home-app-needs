"""故意改坏关键代码，看测试抓不抓得到。结果写进 results/mutation.json。

    python scripts/mutation_check.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import store  # noqa: E402

BUGS = [
    ("shn/fetch.py", '"stars": stars, "version"', '"author": entry.get("author"), "stars": stars, "version"', "把昵称也存下来"),
    ("shn/fetch.py", "MAX_PAGES) and not skip(x)]", "MAX_PAGES)]", "不该取的旧页也一直在取"),
    ("shn/fetch.py", "variant = VARIANTS[r % len(VARIANTS)]", "variant = VARIANTS[0]", "取不到时不换网址写法"),
    ("scripts/split.py", 'max(cfg["per_cell"] - len(used), 0)', 'cfg["per_cell"]', "每格上限没算摸底份"),
    ("scripts/split.py", 'r["key"] not in known]', "True]", "摸底份又被抽进盲标份"),
    ("scripts/split.py", 'for r in sorted(reviews, key=lambda r: r["key"]):\n        if', "for r in reviews:\n        if", "抽样结果跟着下载先后变"),
    ("scripts/split.py", 'if r["date"] >= cfg["since"] and r["stars"] <= cfg["max_stars"]:', 'if r["date"] >= cfg["since"]:', "四、五星评论混进来"),
    ("shn/text.py", 'return f"{title}\\n{body}" if title else body', "return body", "没有看标题"),
    ("shn/rules.py", 't = s.sub(" ", t)', "pass", "「看着像、其实不是」的说法没有挖掉"),
    ("shn/rules.py", "(?<![a-zäöüß])(?:{x})(?![a-zäöüß])", "(?:{x})", "词夹在别的词中间也算"),
    ("shn/evidence.py", "if squeeze(q) in squeeze(source):", "if squeeze(q)[:3] in squeeze(source):", "只对上三个字母也算原话"),
    ("shn/llm.py", 'if x["check"] != "made_up"})', "})", "编出来的原话没有丢掉"),
    ("shn/llm.py", "isinstance(leaving, bool) and all(", "isinstance(leaving, bool) or all(", "清单里没有的类别也收"),
    ("shn/stats.py", "mid = (p + z2 / (2 * n)) / (1 + z2 / n)", "mid = p", "误差范围的中心算错"),
    ("shn/stats.py", "real = within_app_gap(hit, here, app)", "real = gap(hit, here)", "比国家时没有排除应用不同"),
    ("shn/stats.py", "more += abs(within_app_gap(hit, h, app)) >= abs(real) - 1e-12", "more += abs(within_app_gap(hit, h, app)) > abs(real) + 1e-12", "打平的不算进碰巧"),
    ("shn/stats.py", "if ps[j] <= q * i / m:", "if ps[j] <= q:", "一次比很多个，没有收紧门槛"),
    ("shn/stats.py", "G, P = G[:, cols], P[:, cols]", "pass", "条数太少的类也参加平均"),
    ("shn/rank.py", "ranked = n >= min_n", "ranked = n >= 0", "只有几条的类也参加排名"),
    ("shn/rank.py", "for c in judged:", "for c in np.unique(country):", "条数不够的国家也拿来判断一不一致"),
    ("shn/rank.py", '"main": (0.5, 0.3, 0.2)', '"main": (0.4, 0.4, 0.2)', "权重和设计稿不一样"),
    ("shn/rank.py", "one = np.array([(stars[L[:, j]] == 1)", "one = np.array([(stars == 1)", "严重程度没有按类别算"),
    ("scripts/score.py", "if diff >= MARGIN and lo > 0 and not", "if diff >= 0 and not", "差一点点也换成大模型"),
    ("scripts/score.py", 'and not out["model_missing"] else', "else", "大模型没跑完也能赢"),
    ("scripts/score.py", "if missing := want - seen:", "if missing := seen - want:", "没标完也收下"),
    ("scripts/analyze.py", '"enough": n >= min_n', '"enough": True', "样本太少的格子也下结论"),
    ("scripts/make_labels.py", '"model": "-" if m is None else', '"model": "" if m is None else', "没跑过的写成没有问题"),
    ("scripts/analyze.py", 'r[f"leaving_{method}"]', 'r["leaving_rules"]', "选了大模型，「说要走」却还用关键词的"),
    ("shn/rank.py", "share = L.mean(0) * factor", "share = L.mean(0)", "排先后时没有修正分错的比例"),
    ("scripts/analyze.py", "G.sum(0) / np.maximum(P.sum(0), 1)", "P.sum(0) / np.maximum(G.sum(0), 1)", "修正数上下颠倒"),
    ("scripts/analyze.py", 'for part in ("choose", "blind"):', 'for part in ("explore", "choose", "blind"):', "拿调过提示词的评论来修正"),
    ("scripts/analyze.py", "* facs[:, j], 1)", "* 1.0, 1)", "误差范围没有算进分错"),
    ("scripts/build_docs.py", 'key=lambda c: -share(c)["share"])', 'key=lambda c: share(c)["share"])', "说「提到最多」的，其实是最少的"),
    ("scripts/build_docs.py", 'if not other else', 'if True else', "换权重以后第一名变了也不说"),
    ("scripts/analyze.py", "m = country != c", "m = country == country", "说去掉一个国家，其实没去掉它的评论"),
    ("scripts/analyze.py", 'L, country = matrix([g["labels"] for g in gold], cats)', 'L, country = matrix([info[g["key"]]["model"] for g in gold], cats)', "说只用标准答案，其实用了程序的结果"),
    ("scripts/analyze.py", "country, big, min_n, fac)", "country, judged, min_n, fac)", "说只看大国，其实小国也算了"),
    ("scripts/analyze.py", "rank.score(p, rank.NO_AGREE)", "rank.score(p)", "说去掉「各国一不一致」，其实没去掉"),
    ("scripts/analyze.py", 'land[k] == "de" for k in gold', 'land[k] != "de" for k in gold', "德语和其余的修正数写反了"),
    ("scripts/analyze.py", 'G, app = matrix([g["labels"] for g in gold], cats)', 'G, app = matrix([info[g["key"]]["model"] for g in gold], cats)', "说只用标准答案比国家，其实用了程序的结果"),
    ("scripts/build_docs.py", 'if t.get("differs")), key=lambda t: -abs', 'if t["gap"]), key=lambda t: -abs', "没过检验的国家差别也说出来"),
    ("scripts/build_docs.py", '["by_country"][c]["n"] < 100]', '["by_country"][c]["n"] < 0]', "条数少的国家不提醒"),
    ("scripts/build_docs.py", 'points(t["gap_fixed"])', 'points(t["gap"])', "国家差距没有按分错的比例修正"),
    ("scripts/build_docs.py", "if len(n) == 1:", "if True:", "换了排法第一名会变，也不说"),
    ("scripts/build_docs.py", "return y if gap < TIE and one[y] > one[x] else x", "return x", "并列时没有按事先说好的办法挑先写哪一类"),
    ("scripts/build_docs.py", '分，几乎并列" if gap < TIE else', '分，几乎并列" if False else', "前两名几乎并列，也不说"),
    ("scripts/build_docs.py", '很近，只能说大模型略好。" if near_line(b) else', '很近，只能说大模型略好。" if False else', "差距刚过线，也不说"),
    ("scripts/second_look.py", 'if r["part"] == "blind")', "if True)", "请人核对的评论不是从盲标份挑的"),
    ("scripts/second_look.py", 'text = raw.decode("gb18030")', 'text = raw.decode("utf-8", "replace")', "老编码的表格读成乱码"),
    ("scripts/second_look.py", "rows = [r for r in filled if yes(r[DONE])]", "rows = filled", "没看完的也拿来比"),
    ("scripts/second_look.py", '{"", "0", "否", "无", "不是"}', '{""}', "填了 0 和否，也当成有这类问题"),
    ("scripts/build_docs.py", 'raise KeyError(f"说明里要的数没有算出来：{m.group(1)}")', 'return ""', "说明里有没填上的数也照样写出去"),
]


def run(folder: Path) -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-x"], cwd=folder, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
    fails = [x for x in p.stdout.splitlines() if x.startswith(("FAILED", "ERROR"))]
    return p.returncode == 0, (fails[0].split(" - ")[0][:110].replace("\\", "/") if fails else "")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rows = []
    with tempfile.TemporaryDirectory(prefix="shn_mut_") as tmp:
        box = Path(tmp) / "repo"
        shutil.copytree(ROOT, box, ignore=shutil.ignore_patterns("local", ".git", "__pycache__", "img"))
        ok, why = run(box)
        if not ok:
            raise SystemExit("没改之前测试就不过：" + why)
        for path, old, new, what in BUGS:
            f = box / path
            src = f.read_text(encoding="utf-8")
            if src.count(old) < 1:
                raise SystemExit(f"找不到要改的地方：{path} {what}")
            f.write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            passed, first = run(box)
            f.write_text(src, encoding="utf-8", newline="\n")
            rows.append({"file": path, "bug": what, "caught": not passed, "by": first})
            print("抓到" if not passed else "漏掉", path, what, first, flush=True)
    out = {"planted": len(rows), "caught": sum(r["caught"] for r in rows), "rows": rows}
    store.write_json(ROOT / "results" / "mutation.json", out)
    print(f"改坏 {out['planted']} 处，抓到 {out['caught']} 处")
    raise SystemExit(0 if out["planted"] == out["caught"] else 1)


if __name__ == "__main__":
    main()
