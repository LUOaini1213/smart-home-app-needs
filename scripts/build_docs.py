"""用 results/ 里的数填好说明、结果、产品需求和网页。文字里的每个数都从结果文件来，没填上就报错。"""
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shn import store  # noqa: E402

PART_NAME = {"choose": "挑选份", "blind": "盲标份", "explore": "摸底份"}
HOW_NAME = {"main": "事先定的权重", "equal": "三项一样重", "severity": "严重最重", "reach": "只看提的人多不多", "product": "三个分相乘"}
METHOD_NAME = {"rules": "关键词规则", "model": "本机大模型"}


def pct(x) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def signed(x) -> str:
    return f"{x:+.2f}".replace("-", "−")


def fill(text: str, facts: dict) -> str:
    """把 {{名字}} 换成数。没有这个名字就停下来，不许留空。"""
    def one(m):
        if m.group(1) not in facts:
            raise KeyError(f"说明里要的数没有算出来：{m.group(1)}")
        return str(facts[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", one, text)


def md_table(head: list, rows: list) -> str:
    return "\n".join("| " + " | ".join(str(x) for x in r) + " |" for r in [head, ["---"] * len(head), *rows])


def to_html(md: str) -> str:
    """只认本仓用到的几种写法：标题、段落、列表、表格、加粗、代码字、网页链接。"""
    def inline(s):
        s = html.escape(s, quote=False)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
        return re.sub(r"\[(.+?)\]\((https?://.+?)\)", r'<a href="\2">\1</a>', s)
    out, lines, i = [], md.strip().split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if m := re.match(r"(#+) (.+)", line):
            n = min(len(m.group(1)) + 1, 4)
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[2:])
            out.append('<div class="scroll"><table><tr>' + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + f"</tr>{body}</table></div>")
            continue
        elif re.match(r"(- |\d+\. )", line):
            tag, items = ("ul" if line.startswith("- ") else "ol"), []
            while i < len(lines) and re.match(r"(- |\d+\. )", lines[i]):
                items.append("<li>" + inline(re.sub(r"^(- |\d+\. )", "", lines[i])) + "</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
        i += 1
    return "\n".join(out)


def load() -> dict:
    R, C = ROOT / "results", ROOT / "config"
    d = {"cfg": store.load_yaml(C / "apps.yaml"), "cats": store.load_yaml(C / "categories.yaml")["categories"],
         "words": store.load_yaml(ROOT / "templates" / "words.yaml"), "choice": store.load_yaml(C / "choice.yaml"),
         "cells": store.read_json(ROOT / "data" / "cells.json"), "shares": store.read_json(R / "shares.json"),
         "priority": store.read_json(R / "priority.json")}
    for name in ("accuracy_choose", "accuracy_blind", "accuracy_explore", "priority_other_method", "model_health", "mutation"):
        d[name] = store.read_json(R / f"{name}.json") if (R / f"{name}.json").exists() else None
    return d


def accuracy_table(d: dict, part: str) -> str:
    a = d[f"accuracy_{part}"]
    row = lambda m: [METHOD_NAME[m], f"{a[m]['macro_f1']:.2f}（{a[m]['macro_ci'][0]:.2f} 到 {a[m]['macro_ci'][1]:.2f}）", f"{a[m]['micro_f1']:.2f}"]     # noqa: E731
    return md_table(["做法", "宏平均 F1（95% 区间）", "微平均 F1"], [row("rules"), row("model")])


def label_table(d: dict, part: str) -> str:
    a = d[f"accuracy_{part}"]
    rows = []
    for c, v in d["cats"].items():
        cell = [f"{pct(a[m]['per_label'][c]['recall'])} / {pct(a[m]['per_label'][c]['precision'])}" for m in ("rules", "model")]
        n = a["rules"]["per_label"][c]["n_gold"]
        rows.append([v["name"] + ("（太少）" if n < a["min_gold"] else ""), n, *cell])
    return md_table(["问题", "标准答案条数", "关键词规则：查全 / 查准", "本机大模型：查全 / 查准"], rows)


def share_table(d: dict, blocks: list) -> str:
    """blocks 是 [(名字, 占比块)]。不到 min_n 条的写「样本太少，不下结论」。"""
    rows = []
    for name, b in blocks:
        if b["enough"]:
            rows.append([name, b["n"], *[f"{pct(v['share'])}（{v['lo'] * 100:.0f}–{v['hi'] * 100:.0f}）" for v in b["cats"].values()]])
        else:
            rows.append([name, b["n"], "样本太少，不下结论", *[""] * (len(d["cats"]) - 1)])
    return md_table(["", "条数", *[v["name"] for v in d["cats"].values()]], rows)


def top_rows(d: dict) -> list[dict]:
    return [r for r in d["priority"]["table"] if r["ranked"]][:5]


def passed(d: dict) -> list[dict]:
    """过了检验的国家差别，从大到小。"""
    return sorted((t for t in d["shares"]["country_tests"] if t.get("differs")), key=lambda t: -abs(t["gap_fixed"]))


def points(x: float) -> str:
    """0.119 写成「多 12 个百分点」。"""
    return f"{'多' if x > 0 else '少'} {abs(x) * 100:.0f} 个百分点"


def country_words(d: dict) -> str:
    """哪些「某国更常或更少抱怨某事」过了检验，写成一两句话，给说明用。"""
    names, cats, by = d["cfg"]["countries"], d["cats"], {}
    for t in passed(d):
        by.setdefault(t["country"], []).append(f"{'更常' if t['gap'] > 0 else '更少'}提到「{cats[t['cat']]['name']}」")
    if not by:
        return "没有一处过得了检验，只能说看不出可靠的差别。"
    return (f"同一款应用里比，{len(d['shares']['country_tests'])} 次里有 {len(passed(d))} 处过了检验：" + "；".join(f"{names[c]}{'，'.join(v)}" for c, v in by.items()) + "。"
            + few_words(d, by))


def few_words(d: dict, countries) -> str:
    """条数不到 100 的国家，提醒一句。"""
    few = [f"{d['cfg']['countries'][c]}只有 {d['shares']['by_country'][c]['n']} 条" for c in countries if d["shares"]["by_country"][c]["n"] < 100]
    return "，".join(few) + "，当线索看。" if few else ""


def country_table(d: dict) -> str:
    """过了检验的几处，每处差多少、碰巧的机会多大、只看标准答案方向一不一样。"""
    if not passed(d):
        return ""
    return md_table(["国家", "问题", "和同一款应用在别国比", "碰巧出现这么大差距的机会", "只看标准答案"],
                    [[d["cfg"]["countries"][t["country"]], d["cats"][t["cat"]]["name"], points(t["gap_fixed"]), f"{t['p'] * 100:.2f}%", f"{points(t['gap_gold'])}（只有 {t['n_gold']} 条）"] for t in passed(d)])


def country_note(d: dict) -> str:
    """需求里讲各国差别的那一句，只说过了检验的。"""
    names, cats = d["cfg"]["countries"], d["cats"]
    t = [x for x in passed(d) if x["cat"] in ("broken", "update")]
    if not t:
        return "「闪退、功能失灵」和「更新以后变差」在各国之间看不出可靠的差别，先用同一套说法，不为某个国家单独改。"
    more = "、".join(names[x["country"]] for x in t if x["gap"] > 0)
    return ("和同一款应用在别国的评论比，" + "；".join(f"{names[x['country']]}{'更常' if x['gap'] > 0 else '更少'}提到「{cats[x['cat']]['name']}」" for x in t) + "。"
            + (f"所以{more}的更新说明要写得更细，分批放的时候单独看{more}的成功率。" if more else "") + "其余国家看不出可靠的差别，先用同一套说法。")


def gold_words(a: dict, cats: dict) -> str:
    """不靠程序分类，直接数标准答案里提到最多的三类。"""
    n = {c: v["n_gold"] for c, v in a["rules"]["per_label"].items()}
    return "、".join(f"「{cats[c]['name']}」（{pct(n[c] / a['n'])}）" for c in sorted(n, key=lambda c: -n[c])[:3])


def rank_words(d: dict) -> str:
    """换权重以后前几名变不变，照实说。"""
    o, cats = d["priority"]["orders"], d["cats"]
    first = o["main"][0]
    other = [f"「{HOW_NAME[h]}」时第一是「{cats[v[0]]['name']}」" for h, v in o.items() if v[0] != first]
    one = "换另外四套权重，第一名都不变" if not other else f"换权重以后第一名会变：{'，'.join(other)}；其余几套第一名不变"
    return f"{one}。{stable_words(d)}"


def stable_words(d: dict) -> str:
    """哪几类换了权重也在前五，第五名稳不稳。"""
    o, cats = d["priority"]["orders"], d["cats"]
    always = [c for c in o["main"][:5] if all(c in v[:5] for v in o.values())]
    two = "换权重，前五名都是同样五类" if len(always) == 5 else f"换权重也都进前五的有 {len(always)} 类：{''.join('「' + cats[c]['name'] + '」' for c in always)}"
    fifth = next((r for r in d["priority"].get("table", []) if r["cat"] == o["main"][4]), None)
    three = f"第五名「{cats[fifth['cat']]['name']}」不稳：重抽 1,000 次，只有 {pct(fifth['p_top5'])} 进前五。" if fifth and fifth["p_top5"] < 0.8 else ""
    return f"{two}。{three}"


def raw_words(d: dict) -> str:
    """不修正、直接用程序数出来的条数排，先后有什么不同。"""
    p, cats, a = d["priority"], d["cats"], d["shares"]["all"]["cats"]
    raw, main = p["raw_order"], p["orders"]["main"]
    if raw[0] == main[0]:
        return f"不修正、直接用程序数出来的条数排，第一名也是「{cats[main[0]]['name']}」。"
    x, y = raw[0], main[0]
    f = d["shares"]["factor"]
    return (f"不修正、直接用程序数出来的条数排，第一名是「{cats[x]['name']}」（{pct(a[x]['raw'])}，「{cats[y]['name']}」是 {pct(a[y]['raw'])}）。"
            f"程序数的不准：它每说 10 条，按标准答案「{cats[x]['name']}」该有 {f[x] * 10:.1f} 条，「{cats[y]['name']}」该有 {f[y] * 10:.1f} 条。")


TIE = 5      # 两类的先后分相差不到 5 分，当并列（跑完全部评论之前写在设计稿改动记录第 16 条）


def top_two(d: dict) -> tuple[str, str, float]:
    """第一、第二名是谁，差几分。"""
    p = d["priority"]
    t = {r["cat"]: r["score"] for r in p["table"]}
    x, y = p["orders"]["main"][:2]
    return x, y, t[x] - t[y]


def chosen(d: dict) -> str:
    """产品需求先写哪一类：分差够大就写第一名；并列时写打 1 星更多的那类，只看标准答案。"""
    x, y, gap = top_two(d)
    one = d["priority"]["hand_only"]["one_star"]
    return y if gap < TIE and one[y] > one[x] else x


def way_name(d: dict, how: str) -> str:
    kind, _, x = how.partition(":")
    if kind == "weights":
        return HOW_NAME[x] if x == "main" else "换权重：" + HOW_NAME[x]
    if kind == "without":
        return f"去掉{d['cfg']['countries'][x]}的 {d['shares']['by_country'][x]['n']} 条"
    other = METHOD_NAME["model" if d["priority"]["method"] == "rules" else "rules"]
    return {"raw": "不修正程序分错的部分", "no_agree": "去掉「各国一不一致」这一项", "big_only": "只看够 100 条的国家",
            "hand_only": f"不用程序，只拿 {d['priority'].get('hand_only', {}).get('n')} 条标准答案", "other_method": f"换成{other}来分类"}[kind]


def first_words(d: dict) -> str:
    """换各种排法，第一名是谁，各有几种。"""
    by, cats = d["priority"]["first_by"], d["cats"]
    n = Counter(by.values()).most_common()
    if len(n) == 1:
        return f"一共试了 {len(by)} 种排法，第一名都是「{cats[n[0][0]]['name']}」。"
    return (f"一共试了 {len(by)} 种排法（换权重、去掉一个国家、换分类办法、只用标准答案等），" + "，".join(f"{k} 种第一名是「{cats[c]['name']}」" for c, k in n)
            + ("，没有第三种结果。" if len(n) == 2 else "。"))


def check_words(d: dict) -> str:
    """第一名靠不靠得住：和第二名差几分，重抽几成排第一，换排法变不变。"""
    p, cats = d["priority"], d["cats"]
    x, y, gap = top_two(d)
    boot = next(r["p_first"] for r in p["table"] if r["cat"] == x)
    return (f"「{cats[x]['name']}」比「{cats[y]['name']}」" + (f"只高 {gap:.0f} 分，几乎并列" if gap < TIE else f"高 {gap:.0f} 分") + f"；重抽 1,000 次，有 {pct(boot)} 排第一。{first_words(d)}")


def check_brief(d: dict) -> str:
    """同一件事的短说法，给说明和产品需求用。"""
    x, y, gap = top_two(d)
    cats = d["cats"]
    return (f"「{cats[x]['name']}」和「{cats[y]['name']}」几乎并列，先后分只差 {gap:.0f} 分。" if gap < TIE else f"「{cats[x]['name']}」比第二名「{cats[y]['name']}」高 {gap:.0f} 分。") + first_words(d)


def tie_reason(d: dict) -> str:
    """并列的时候，凭什么先写这一类。只用标准答案里的数。"""
    x, y, gap = top_two(d)
    cats, one, c = d["cats"], d["priority"]["hand_only"]["one_star"], chosen(d)
    o = y if c == x else x
    if gap >= TIE or one[c] <= one[o]:
        return ""
    return f"需求先写「{cats[c]['name']}」，因为提到它的评论打 1 星的更多：标准答案里是 {pct(one[c])}，提到「{cats[o]['name']}」的是 {pct(one[o])}。"


def lead_words(d: dict) -> str:
    """说明开头第二句：先做哪件。"""
    x, y, gap = top_two(d)
    cats, a = d["cats"], d["shares"]["all"]["cats"]
    if gap >= TIE:
        return f"最该先做的是「{cats[x]['name']}」，{pct(a[x]['share'])} 的低分评论提到它。"
    return (f"最该先做的有两件，几乎并列：「{cats[x]['name']}」（{pct(a[x]['share'])} 的低分评论提到）和「{cats[y]['name']}」（{pct(a[y]['share'])}）；"
            f"需求先写「{cats[chosen(d)]['name']}」，因为它惹来的 1 星更多。")


def signed3(x) -> str:
    return f"{x:+.3f}".replace("-", "−")


def near_line(b: dict) -> bool:
    """盲标上的差距是不是刚好在事先定的线旁边。"""
    return abs(b["diff"] - 0.05) < 0.02 or abs(b["diff_ci"][0]) < 0.02


def blind_words(d: dict) -> str:
    """盲标的结果，写在 docs/results.md。差距离事先定的线很近的时候，要说出来。"""
    b, cats = d["accuracy_blind"], d["cats"]
    near = "离事先定的线（高出 0.05，区间不包含 0）很近，只能说大模型略好。" if near_line(b) else ""
    weak = "、".join(f"「{cats[c]['name']}」" for c in b[b["pick"]]["weak"]) or "没有"
    v = b["leaving"][b["pick"]]
    return (f"另外留了 {b['n']} 条开发时从没打开过的评论，由{b['labelled_by']}盲标：关键词规则 {b['rules']['macro_f1']:.2f}，本机大模型 {b['model']['macro_f1']:.2f}，"
            f"差 {signed3(b['diff'])}（95% 区间 {signed3(b['diff_ci'][0])} 到 {signed3(b['diff_ci'][1])}）。按事先写好的规则，该用{METHOD_NAME[b['pick']]}。{near}\n\n"
            + accuracy_table(d, "blind") + "\n\n" + label_table(d, "blind")
            + f"\n\n这 {b['n']} 条里，{METHOD_NAME[b['pick']]}查全或查准不到 60%、要先读原文再用的类：{weak}。「说要走」标准答案有 {v['n_gold']} 条，它说有 {v['n_pred']} 条，对上 {v['tp']} 条。")


def accuracy_brief(d: dict) -> str:
    """说明里只放一张小表，细节去 docs/results.md 看。"""
    a, b = d["accuracy_choose"], d["accuracy_blind"]
    parts = [(f"挑选用的 {a['n']} 条", a)] + ([(f"开发时没打开过的 {b['n']} 条", b)] if b else [])
    table = md_table(["做法", *[x for x, _ in parts]], [[METHOD_NAME[m], *[f"{y[m]['macro_f1']:.2f}" for _, y in parts]] for m in ("rules", "model")])
    last = parts[-1][1]
    size = "只好一点" if b and near_line(b) else "明显更好"
    return table + ("\n\n" + f"本机大模型{size}，按事先写好的规则用它。" if last["pick"] == "model" else "\n\n本机大模型没有好到该换的程度，按事先写好的规则用关键词。")


def facts(d: dict) -> dict:
    p, s, cats, cells, a = d["priority"], d["shares"], d["cats"], d["cells"], d["accuracy_choose"]
    method, top = p["method"], top_rows(d)
    names = {k: v["name"] for k, v in d["cfg"]["apps"].items()}
    first = top[0]
    req = next(r for r in p["table"] if r["cat"] == chosen(d))
    share = lambda c: s["all"]["cats"][c]       # noqa: E731
    by_share = sorted(cats, key=lambda c: -share(c)["share"])
    f = {
        "n": s["all"]["n"], "drawn": cells["sampled"], "fetched": f"{cells['fetched_total']:,}", "low": f"{cells['low_star']:,}", "newest": cells["newest"],
        "n_apps": len(names), "n_countries": len(d["cfg"]["countries"]), "apps": "、".join(names.values()),
        "countries": "、".join(d["cfg"]["countries"].values()), "n_cats": len(cats),
        "per_cell": d["cfg"]["per_cell"], "min_n": d["cfg"]["min_n"], "since": d["cfg"]["since"],
        "method": METHOD_NAME[method], "other_method": METHOD_NAME["model" if method == "rules" else "rules"],
        "first": cats[first["cat"]]["name"], "first_share": pct(first["share"]), "first_n": first["n"],
        "first_lo": pct(share(first["cat"])["lo"]), "first_hi": pct(share(first["cat"])["hi"]),
        "first_one": pct(first["one_star"]), "first_leave": pct(first["leaving"]), "all_leave": pct(p["all_leaving"]), "all_one": pct(p["all_one_star"]),
        "first_boot": pct(first["p_first"]), "second": cats[top[1]["cat"]]["name"], "third": cats[top[2]["cat"]]["name"],
        "share1": cats[by_share[0]]["name"], "share1_v": pct(share(by_share[0])["share"]),
        "share2": cats[by_share[1]]["name"], "share2_v": pct(share(by_share[1])["share"]),
        "share3": cats[by_share[2]]["name"], "share3_v": pct(share(by_share[2])["share"]),
        "rank_words": rank_words(d), "country_words": country_words(d), "country_table": country_table(d), "raw_words": raw_words(d), "check_words": check_words(d), "check_brief": check_brief(d), "first_words": first_words(d), "stable_words": stable_words(d), "tie_reason": tie_reason(d), "lead": lead_words(d),
        "req": cats[req["cat"]]["name"], "req_n": req["n"], "req_share": pct(req["share"]), "req_one": pct(req["one_star"]), "req_place": p["orders"]["main"].index(req["cat"]) + 1,
        "first_by": md_table(["排法", "第一名", "什么时候定的"], [[way_name(d, h), cats[c]["name"], "看评论之前" if h.startswith("weights:") else "看过结果以后"] for h, c in p["first_by"].items()]),
        "de_n": s["factor_by_language"]["n_de"], "de_factor": f"{s['factor_by_language']['de'][req['cat']]:.2f}", "other_factor": f"{s['factor_by_language']['other'][req['cat']]:.2f}",
        "fixed_n": sum(d[f"accuracy_{x}"]["n"] for x in s["fixed_on"]), "fixed_on": "加".join(PART_NAME[x] for x in s["fixed_on"]),
        "corrected": md_table(["问题", "程序数出来的占比", "修正数", "修正以后的占比（95% 范围）"],
                              [[v["name"], pct(share(c)["raw"]), f"{s['factor'][c]:.2f}", f"{pct(share(c)['share'])}（{pct(share(c)['lo'])} 到 {pct(share(c)['hi'])}）"] for c, v in cats.items()]),
        "judged": "、".join(d["cfg"]["countries"][c] for c in p["judged_countries"]), "n_judged": len(p["judged_countries"]),
        "n_tests": len(s["country_tests"]), "n_differs": sum(bool(t.get("differs")) for t in s["country_tests"]),
        "sg_n": s["by_country"]["sg"]["n"], "my_n": s["by_country"]["my"]["n"],
        "choose_n": a["n"], "rules_seen": f"{d['accuracy_explore']['rules']['macro_f1']:.2f}", "model_seen": f"{d['accuracy_explore']['model']['macro_f1']:.2f}", "rules_f1": f"{a['rules']['macro_f1']:.2f}", "model_f1": f"{a['model']['macro_f1']:.2f}",
        "diff": signed(a["diff"]), "diff_lo": signed(a["diff_ci"][0]), "diff_hi": signed(a["diff_ci"][1]),
        "leave_n": a["leaving"][method]["n_gold"],
        "leave_over": f"{a['leaving'][method]['n_pred']} 条，标准答案是 {a['leaving'][method]['n_gold']} 条", "leave_words": "，".join(f"{METHOD_NAME[m]}查全 {pct(a['leaving'][m]['recall'])}、查准 {pct(a['leaving'][m]['precision'])}" for m in ("rules", "model")),
        "gold_words": gold_words(a, cats),
        "weak": "、".join(f"「{cats[c]['name']}」" for c in a[method]["weak"]) or "没有",
        "accuracy_choose": accuracy_table(d, "choose"), "labels_choose": label_table(d, "choose"),
        "top5": md_table(["先后", "哪类问题", "先做什么", "低分评论里占", "这类里打 1 星的"],
                         [[i, cats[r["cat"]]["name"], d["words"][r["cat"]]["do"], pct(r["share"]), pct(r["one_star"])] for i, r in enumerate(top, 1)]),
        "ranking": md_table(["先后", "问题", "条数", "占比", "1 星的", "说要走的", "进前三的国家", "多不多", "严不严重", "一不一致", "先后分", "重抽时排第一", "重抽时进前五"],
                            [[i if r["ranked"] else "—", cats[r["cat"]]["name"], r["n"], pct(r["share"]), pct(r["one_star"]), pct(r["leaving"]),
                              f"{r['countries_top3']} / {len(p['judged_countries'])}", *[f"{r[k]:.2f}" for k in ("reach_score", "severity_score", "agree_score")],
                              f"{r['score']:.0f}" if r["ranked"] else "条数太少，不排", pct(r["p_first"]), pct(r["p_top5"])] for i, r in enumerate(p["table"], 1)]),
        "orders": md_table(["权重", "第 1", "第 2", "第 3", "第 4", "第 5"],
                           [[HOW_NAME[h], *[cats[c]["name"] for c in v[:5]]] for h, v in p["orders"].items()]),
        "by_app": share_table(d, [(names[k], b) for k, b in s["by_app"].items()]),
        "by_country": share_table(d, [("全部", s["all"]), *[(d["cfg"]["countries"][k], b) for k, b in s["by_country"].items()]]),
        "cells_table": md_table(["应用", *d["cfg"]["countries"].values()],
                                [[names[k], *[f"{s['by_cell'][k + '_' + x['country']]['n']} / {x['low_star']} / {x['in_window']}" for x in cells["cells"] if x["app"] == k]] for k in names]),
    }
    brk = store.read_json(ROOT / "data" / "first_problem_breakdown.json")
    core = sum(x["n"] for x in brk["kinds"] if x["id"] in ("A", "B", "C"))
    f |= {"before_n": len(brk["worked_before"]["keys"]), "long_n": len(brk["said_how_long"]["keys"]), "core_n": core, "core_share": pct(core / brk["read"]), "broken_read": brk["read"], "both_share": pct(p["with_update"][req["cat"]]), "update_share": pct(share("update")["share"]),
          "broken_table": md_table(["坏的是什么", "条数", "占这类"], [[x["name"], x["n"], pct(x["n"] / brk["read"])] for x in brk["kinds"]]),
          "country_note": country_note(d)}
    f["used_words"] = "全部用上了。" if s["all"]["n"] == cells["sampled"] else f"大模型跑得慢，按抽样时打乱的次序用了前 {s['all']['n']} 条。"
    n_big = sum(b["enough"] for b in s["by_cell"].values())
    f |= {"cells_enough": n_big, "cells_all": len(s["by_cell"])}
    m = d["mutation"]
    f |= {"planted": m["planted"] if m else 0, "caught": m["caught"] if m else 0}
    h = d["model_health"] or {}
    f |= {"quotes": h.get("quotes", 0), "quotes_bad": h.get("quotes_not_found", 0), "model_seconds": f"{h.get('median_seconds', 0):.1f}", "model_reviews": h.get("reviews", 0)}
    o = d["priority_other_method"]
    if o:
        c1 = o["orders"]["main"]
        same = len(set(c1[:5]) & set(p["orders"]["main"][:5]))
        f["other_words"] = (f"换成{f['other_method']}来分类再排一遍，第一名{'也是' if c1[0] == first['cat'] else '变成'}「{cats[c1[0]]['name']}」，前五名里有 {same} 类相同。")
    else:
        f["other_words"] = f"没有用{f['other_method']}把全部评论再跑一遍，所以不知道换了分类办法先后会不会变。"
    f["accuracy_brief"] = accuracy_brief(d)
    b = d["accuracy_blind"]
    if b:
        f["blind"] = blind_words(d)
        f["blind_short"] = f"开发时没打开过的 {b['n']} 条评论上，{METHOD_NAME[method]}的准确分（宏平均 F1，0 到 1，越高越准）是 {b[method]['macro_f1']:.2f}，标准答案由{b['labelled_by']}标。"
    else:
        f["blind"] = "另外留了 200 条开发时从没打开过的评论，等别人盲标。标完以前，不能说准确率是多少。"
        f["blind_short"] = "准确率还没有定论：另外留了 200 条从没打开过的评论，等别人盲标完再算。"
    return f


def page(d: dict, f: dict) -> str:
    cats, s, p = d["cats"], d["shares"], d["priority"]
    top = "".join(f'<li><span class="no">{i}</span><div><b>{html.escape(d["words"][r["cat"]]["do"])}</b>'
                  f'<span class="small">对应「{html.escape(cats[r["cat"]]["name"])}」：{pct(r["share"])} 的低分评论提到，其中 {pct(r["one_star"])} 打了 1 星。多半由{html.escape(d["words"][r["cat"]]["who"])}来定。</span></div></li>'
                  for i, r in enumerate(top_rows(d), 1))
    rows, order = [], sorted(cats, key=lambda c: -s["all"]["cats"][c]["share"])
    big = {k: b for k, b in s["by_country"].items()}
    mark = {(t["country"], t["cat"]): ("多" if t["gap"] > 0 else "少") for t in s["country_tests"] if t.get("differs")}
    for c in order:
        cells = "".join(f"<td>{pct(b['cats'][c]['share'])}{'（' + mark[k, c] + '）' if (k, c) in mark else ''}</td>" if b["enough"] else '<td class="few2">不下结论</td>' for k, b in big.items())
        rows.append(f"<tr><td>{html.escape(cats[c]['name'])}</td>{cells}</tr>")
    said = ("标了「多」「少」的，是和同一款应用在别的国家的评论比，差别大到不太像碰巧。没标的，只能说看不出差别。" + few_words(d, dict.fromkeys(k for k, _ in mark)) if mark else
            f"在同一款应用里比国家，一共比了 {len(s['country_tests'])} 次，没有一处差别大到不像碰巧。所以下表各国之间的高低只能参考，不能说哪国更常抱怨什么。")
    country = (f'<p>{said}</p><p class="small swipe">表格可以左右滑动。</p><div class="scroll"><table><tr><th>问题</th>'
               + "".join(f"<th>{d['cfg']['countries'][k]}<br>{b['n']} 条</th>" for k, b in big.items()) + "</tr>" + "".join(rows) + "</table></div>")
    text = {k: fill((ROOT / "templates" / f"page_{k}.md").read_text(encoding="utf-8"), f) for k in ("head", "formula", "limits")}
    data = {"apps": {k: v["name"] for k, v in d["cfg"]["apps"].items()}, "countries": d["cfg"]["countries"],
            "cats": {k: {"name": v["name"], "def": v["def"], "says": d["words"][k]["says"]} for k, v in cats.items()},
            "shares": {k: s[k] for k in ("min_n", "all", "by_app", "by_country", "by_cell")},
            "priority": {k: p[k] for k in ("table", "orders", "judged_countries")}}
    slim = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).replace("</", "<\\/")
    slim = re.sub(r"(\d\.\d{4})\d+", r"\1", slim)
    req = to_html(fill((ROOT / "templates" / "requirement.md").read_text(encoding="utf-8"), f).split("\n", 1)[1])
    return fill((ROOT / "templates" / "page.html").read_text(encoding="utf-8"),
                {"HEAD": to_html(text["head"]).replace("<p>", '<p class="lead">', 1), "TOP5": f'<ol class="top">{top}</ol>', "COUNTRY": country,
                 "FORMULA": to_html(text["formula"]), "LIMITS": to_html(text["limits"]), "REQUIREMENT": req, "DATA": slim})


def build() -> dict[str, str]:
    d = load()
    f = facts(d)
    out = {name: fill((ROOT / "templates" / t).read_text(encoding="utf-8"), f)
           for name, t in (("README.md", "readme.md"), ("docs/results.md", "results.md"), ("docs/requirement.md", "requirement.md"))}
    return {**out, "docs/index.html": page(d, f)}


def main():
    for name, text in build().items():
        store.write_text(ROOT / name, text if text.endswith("\n") else text + "\n")
        print("写好", name)


if __name__ == "__main__":
    main()
