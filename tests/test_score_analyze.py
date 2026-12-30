"""算分脚本：编号要对上、规则按事先写好的判。占比表：样本少的格子不下结论。"""
import json

import analyze
import numpy as np
import pytest
import score

CATS = ["connection", "ads", "cost"]


def gold_pred(n=60, model_right=60, rules_right=60):
    gold, pred = [], {}
    for i in range(n):
        lab = CATS[i % 3]
        wrong = CATS[(i + 1) % 3]
        gold.append({"key": str(i), "labels": lab, "leaving": "0"})
        pred[str(i)] = {"rules": lab if i < rules_right else wrong, "model": lab if i < model_right else wrong, "leaving_rules": "0", "leaving_model": "0"}
    return gold, pred


def test_model_is_picked_only_when_clearly_better():
    assert score.compare(*gold_pred(rules_right=30), CATS)["pick"] == "model"
    assert score.compare(*gold_pred(rules_right=59), CATS)["pick"] == "rules"        # 差得太少
    assert score.compare(*gold_pred(model_right=30), CATS)["pick"] == "rules"
    g, p = gold_pred(9, 9, 7)
    r = score.compare(g, p, CATS)
    assert r["diff"] == 0 and r["pick"] == "rules"       # 每类只有 3 条，都不够 5 条，不能拿来判


def test_unfinished_model_cannot_win():
    g, p = gold_pred(rules_right=30)
    p["0"]["model"] = "-"
    r = score.compare(g, p, CATS)
    assert r["model_missing"] == 1 and r["pick"] == "rules"


def test_weak_and_pass_lines():
    r = score.compare(*gold_pred(model_right=30, rules_right=33), CATS)
    assert not r["good_enough"] and set(r["rules"]["weak"]) == set(CATS)
    assert (score.MARGIN, score.MIN_GOLD, score.USABLE, score.PASS) == (0.05, 5, 0.6, 0.6)


def test_empty_reviews_wrongly_tagged_are_counted():
    g = [{"key": str(i), "labels": "", "leaving": "1"} for i in range(4)]
    p = {str(i): {"rules": "ads" if i == 0 else "", "model": "", "leaving_rules": "1", "leaving_model": "0"} for i in range(4)}
    r = score.compare(g, p, CATS)
    assert r["rules"]["false_on_empty"] == 0.25 and r["model"]["false_on_empty"] == 0 and r["leaving"]["rules"]["tp"] == 4 and r["leaving"]["model"]["tp"] == 0


@pytest.mark.parametrize(("lines", "why"), [
    ([{"id": "a", "labels": []}], "还有 1 条"),
    ([{"id": "a", "labels": []}, {"id": "a", "labels": []}], "重复"),
    ([{"id": "a", "labels": []}, {"id": "z", "labels": []}], "不在这一份"),
    ([{"id": "a", "labels": ["oops"]}, {"id": "b", "labels": []}], "没有的类别"),
])
def test_label_file_is_checked(tmp_path, lines, why):
    f = tmp_path / "x.jsonl"
    f.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    with pytest.raises(ValueError, match=why):
        score.read_labels(f, CATS, {"a", "b"})


def test_label_file_accepts_lists_and_strings(tmp_path):
    f = tmp_path / "x.jsonl"
    f.write_text('{"id":"a","labels":["cost","ads"],"leaving":true}\n{"id":"b","labels":"ads"}\n', encoding="utf-8")
    assert score.read_labels(f, CATS, {"a", "b"}) == [{"key": "a", "labels": "ads cost", "leaving": 1}, {"key": "b", "labels": "ads", "leaving": 0}]


def test_small_cells_are_not_judged():
    cfg = {"apps": {"x": 0, "y": 0}, "countries": {"us": 0, "my": 0}, "min_n": 30}
    rows = [{"rules": "ads" if i % 2 else "cost", "app": "x" if i % 3 else "y", "country": "us" if i < 80 else "my", "stars": "1",
             "leaving_rules": "0"} for i in range(100)]
    s, p = analyze.analyze(rows, [*CATS, "update"], cfg, "rules")
    assert s["judged_countries"] == ["us"] and not s["by_country"]["my"]["enough"] and s["by_country"]["us"]["enough"]
    assert s["all"]["cats"]["ads"]["k"] == 50 and s["all"]["cats"]["ads"]["share"] == 0.5
    assert {t["country"] for t in s["country_tests"]} == {"us"} and {p["table"][-1]["cat"], p["table"][-2]["cat"]} == {"connection", "update"} and not p["table"][-1]["ranked"]
    assert sum(v["n"] for v in s["by_cell"].values()) == 100 and np.isclose(p["all_one_star"], 1)


def test_label_table_tells_not_run_from_no_problem():
    import make_labels
    from conftest import ROOT, review
    from shn.rules import KeywordRules
    rows = [review("always offline", part="rest") | {"key": k} for k in "ba"]
    t = make_labels.table(rows, KeywordRules(ROOT / "config" / "keywords.yaml"), {"a": {"final": [], "leaving": True}})
    assert [(r["key"], r["rules"], r["model"], r["leaving_model"]) for r in t] == [("a", "connection", "", 1), ("b", "connection", "-", "-")]
    assert not any("text" in r or "title" in r for r in t)


def test_using_fewer_rest_reviews_keeps_the_shuffled_order():
    import make_labels
    rows = [{"part": p, "key": i} for i, p in enumerate(["explore", "blind", "rest", "rest", "rest"])]
    assert [r["key"] for r in make_labels.used(rows, 2)] == [0, 1, 2, 3]


def test_leaving_follows_the_chosen_method():
    cfg = {"apps": {"x": 0}, "countries": {"us": 0}, "min_n": 1}
    rows = [{"rules": "ads", "model": "ads", "app": "x", "country": "us", "stars": "1", "leaving_rules": "0", "leaving_model": "1"}] * 5
    cats = ["ads", "update", "cost"]
    assert analyze.analyze(rows, cats, cfg, "model")[1]["all_leaving"] == 1 and analyze.analyze(rows, cats, cfg, "rules")[1]["all_leaving"] == 0


def test_known_errors_are_taken_out_of_the_ranking():
    cfg = {"apps": {"x": 0}, "countries": {"us": 0}, "min_n": 1}
    rows = [{"model": "ads" if i < 6 else "cost", "app": "x", "country": "us", "stars": "1", "leaving_model": "0"} for i in range(10)]
    s, p = analyze.analyze(rows, ["ads", "cost", "update"], cfg, "model", [0.5, 1.5, 1.0])
    assert p["raw_order"][0] == "ads" and p["orders"]["main"][0] == "cost"
    a = s["all"]["cats"]
    assert a["ads"]["raw"] == 0.6 and a["ads"]["share"] == pytest.approx(0.3) and a["cost"]["share"] == pytest.approx(0.6)
    assert all(v["lo"] <= v["share"] <= v["hi"] <= 1 for v in a.values())


def test_correction_factor_hand_check():
    """标准答案 4 条、程序说 8 条，修正数是 0.5；程序一条没说的类不修正。"""
    G, P = np.zeros((20, 3), bool), np.zeros((20, 3), bool)
    G[:4, 0], P[:8, 0], G[:6, 1], P[:3, 1] = True, True, True, True
    one, many = analyze.factors(G, P, reps=300)
    assert one.tolist() == [0.5, 2.0, 1.0] and many.shape == (300, 3)
    lo, hi = np.percentile(many[:, 0], [2.5, 97.5])
    assert lo < 0.5 < hi and hi < 1.2


def test_ranges_get_wider_when_the_correction_is_uncertain():
    L, mask = np.array([[1]] * 30 + [[0]] * 70, bool), np.ones(100, bool)
    sure, unsure = np.ones((2000, 1)), np.random.default_rng(1).choice([0.5, 1.5], (2000, 1))
    a, b = (analyze.share_block(L, mask, ["x"], 30, [1.0], f)["cats"]["x"] for f in (sure, unsure))
    assert a["share"] == b["share"] == 0.3 and b["hi"] - b["lo"] > 1.5 * (a["hi"] - a["lo"]) and 0.2 < a["lo"] < 0.25 and 0.36 < a["hi"] < 0.41


def test_only_untouched_labelled_reviews_are_used_for_correction():
    from conftest import ROOT
    rows = score.load_csv(ROOT / "data" / "labels.csv")
    cats = list(analyze.store.load_yaml(ROOT / "config" / "categories.yaml")["categories"])
    G, P, parts = analyze.checked(rows, cats, "rules")
    assert "explore" not in parts and len(G) == len(P) == 150 + 200 * ("blind" in parts)


def words_case(gap=2.0, one_a=0.7, one_b=0.5):
    """甲、乙两类争第一的小例子。gap 是先后分差几分。"""
    import build_docs
    cats = {c: {"name": c} for c in "abcdef"}
    table = [{"cat": c, "score": s, "p_first": 0.6 if c == "a" else 0.1, "p_top5": 0.9} for c, s in zip("abcdef", (80, 80 - gap, 60, 50, 40, 30), strict=True)]
    pri = {"method": "model", "orders": {h: list("abcde") for h in build_docs.HOW_NAME}, "raw_order": list("abcde"), "table": table,
           "first_by": {"weights:main": "a", "without:sg": "a", "hand_only": "a"}, "hand_only": {"n": 350, "one_star": {"a": one_a, "b": one_b}}}
    shares = {"all": {"cats": {c: {"share": 0.2} for c in cats}}, "by_country": {"sg": {"n": 69}}}
    return build_docs, {"cats": cats, "cfg": {"countries": {"us": "美国", "sg": "新加坡"}}, "priority": pri, "shares": shares}


def test_words_say_when_the_first_place_changes():
    docs, d = words_case()
    assert "3 种排法，第一名都是「a」" in docs.first_words(d)
    d["priority"]["first_by"]["without:sg"] = "b"
    assert "2 种第一名是「a」，1 种第一名是「b」" in docs.first_words(d) and "没有第三种" in docs.first_words(d)
    d["priority"]["first_by"]["raw"] = "c"
    assert "没有第三种" not in docs.first_words(d) and docs.way_name(d, "without:sg") == "去掉新加坡的 69 条"
    assert "第一名都不变" in docs.rank_words(d) and "同样五类" in docs.rank_words(d)
    d["priority"]["orders"] = {**d["priority"]["orders"], "reach": list("bacdf")}
    text = docs.rank_words(d)
    assert "第一名会变" in text and "「b」" in text and "有 4 类" in text
    d["priority"]["table"][4]["p_top5"] = 0.46
    assert "「e」不稳" in docs.stable_words(d) and "46%" in docs.stable_words(d)


def test_near_tie_is_said_and_the_requirement_goes_to_the_one_with_more_one_star():
    """事先说好：相差不到 5 分算并列，并列时写标准答案里打 1 星更多的那类。"""
    docs, d = words_case(gap=2)
    assert docs.TIE == 5 and docs.chosen(d) == "a" and "几乎并列" in docs.check_words(d) and "只差 2 分" in docs.check_brief(d) and "两件，几乎并列" in docs.lead_words(d) and "先写「a」" in docs.tie_reason(d)
    docs, d = words_case(gap=2, one_a=0.5, one_b=0.7)
    assert docs.chosen(d) == "b" and "先写「b」" in docs.tie_reason(d) and "先写「b」" in docs.lead_words(d) and "70%，提到「a」的是 50%" in docs.tie_reason(d)
    docs, d = words_case(gap=12, one_a=0.5, one_b=0.7)
    assert docs.chosen(d) == "a" and "并列" not in docs.check_words(d) + docs.lead_words(d) + docs.check_brief(d) and docs.tie_reason(d) == ""


def test_other_ways_of_ranking_hand_check():
    """甲 150 条，三国都有，没有 1 星；乙 120 条，只在美国和英国，全是 1 星；丙 10 条，在新加坡。
    按事先的权重：甲 0.5+0+0.2=0.70，乙 0.5×0.8+0.3×0.5+0.2×2/3=0.68。去掉「各国一不一致」：甲 0.625，乙 0.5+0.1875=0.69。"""
    L = np.zeros((280, 3), bool)
    L[:150, 0], L[150:270, 1], L[270:, 2] = True, True, True
    country = np.array(["us"] * 50 + ["gb"] * 50 + ["sg"] * 50 + ["us"] * 60 + ["gb"] * 60 + ["sg"] * 10)
    args = L, np.where(L[:, 1], 1, 2), np.zeros(280, bool), country, ["us", "gb", "sg"], 1
    assert analyze.first_by(*args, np.ones(3)) == {
        "weights:main": 0, "weights:equal": 0, "weights:severity": 1, "weights:reach": 0, "weights:product": 1,
        "without:us": 0, "without:gb": 0, "without:sg": 1, "raw": 0, "no_agree": 1, "big_only": 1}
    fixed = analyze.first_by(*args, np.array([0.3, 1.0, 1.0]))
    assert fixed["weights:main"] == 1 and fixed["raw"] == 0 and sum(analyze.rank.NO_AGREE) == 1


def test_small_countries_are_left_out_of_the_big_only_ranking():
    """小国只提丙：算进去时丙也「进了前三」，只看够 100 条的国家时不能算。"""
    seen = []
    keep = analyze.rank.parts

    def spy(L, stars, leaving, country, judged, *rest):
        seen.append(list(judged))
        return keep(L, stars, leaving, country, judged, *rest)
    analyze.rank.parts = spy
    try:
        L = np.eye(3, dtype=bool)[np.arange(230) % 3]
        analyze.first_by(L, np.ones(230, int), np.zeros(230, bool), np.array(["us"] * 100 + ["gb"] * 99 + ["my"] * 31), ["us", "gb", "my"], 1, np.ones(3))
    finally:
        analyze.rank.parts = keep
    assert seen[-1] == ["us"]


def test_german_reviews_get_their_own_correction_only_for_looking(cats):
    from conftest import ROOT
    rows = score.load_csv(ROOT / "data" / "labels.csv")
    G, P, _ = analyze.checked(rows, list(cats), "model")
    x = analyze.german_factors(rows, G, P, list(cats))
    land = {r["key"]: r["country"] for r in rows}
    gold = [g for p in ("choose", "blind") for g in score.load_csv(ROOT / "data" / "gold" / f"{p}.csv") if land[g["key"]] == "de"]
    model = {r["key"]: r["model"].split() for r in rows}
    want = sum("broken" in g["labels"].split() for g in gold) / sum("broken" in model[g["key"]] for g in gold)
    assert x["n_de"] == len(gold) and x["n_de"] + x["n_other"] == 350 and x["de"]["broken"] == pytest.approx(want)


def test_leaving_out_a_country_removes_its_reviews():
    """新加坡 40 条全说甲；美国、英国各有 18 条说乙、16 条说甲。去掉新加坡，第一名就该是乙。"""
    L = np.array([[1, 0, 0]] * 40 + ([[1, 0, 0]] * 16 + [[0, 1, 0]] * 18) * 2, bool)
    country = np.array(["sg"] * 40 + ["us"] * 34 + ["gb"] * 34)
    out = analyze.without_each_country(L, np.ones(108, int), np.zeros(108, bool), country, ["us", "gb", "sg"], 1, np.ones(3))
    assert out == {"us": 0, "gb": 0, "sg": 1}
    assert analyze.without_each_country(L, np.ones(108, int), np.zeros(108, bool), country, ["sg"], 1, np.ones(3)) == {}


def test_hand_only_ranking_ignores_the_programs(cats):
    from conftest import ROOT
    rows, cfg = score.load_csv(ROOT / "data" / "labels.csv"), analyze.store.load_yaml(ROOT / "config" / "apps.yaml")
    a = analyze.hand_only(rows, list(cats), cfg)
    b = analyze.hand_only([{**r, "rules": "", "model": "", "leaving_model": "1"} for r in rows], list(cats), cfg)
    assert a == b and a["n"] == 350
    gold = [g["labels"].split() for p in ("choose", "blind") for g in score.load_csv(ROOT / "data" / "gold" / f"{p}.csv")]
    assert a["count"] == {c: sum(c in g for g in gold) for c in cats}


def test_blind_result_close_to_the_line_is_said_so():
    import build_docs
    d = build_docs.load()
    b = d["accuracy_blind"]
    b["diff"], b["diff_ci"] = 0.055, [0.003, 0.111]
    assert "很近" in build_docs.blind_words(d) and "+0.055" in build_docs.blind_words(d) and "只好一点" in build_docs.accuracy_brief(d)
    b["diff"], b["diff_ci"] = 0.2, [0.12, 0.28]
    assert "很近" not in build_docs.blind_words(d) and "只好一点" not in build_docs.accuracy_brief(d)
    b["pick"] = "rules"
    assert "用关键词" in build_docs.accuracy_brief(d)


def country_case(gap):
    import build_docs
    tests = [{"country": "sg", "cat": "update", "gap": gap, "gap_fixed": gap / 2, "p": 0.001, "differs": True, "gap_gold": gap, "n_gold": 26},
             {"country": "de", "cat": "ads", "gap": 0.3, "gap_fixed": 0.3, "p": 0.2, "differs": False}]
    return build_docs, {"cats": {"update": {"name": "更新"}, "ads": {"name": "广告"}}, "cfg": {"countries": {"sg": "新加坡", "de": "德国"}},
                        "shares": {"country_tests": tests, "by_country": {"sg": {"n": 91}, "de": {"n": 250}}}}


def test_country_words_only_name_what_passed_the_check():
    docs, d = country_case(0.2)
    text = docs.country_words(d)
    assert "2 次里有 1 处" in text and "新加坡更常提到「更新」" in text and "只有 91 条，当线索看" in text and "德国" not in text
    assert "多 10 个百分点 | 0.10% | 多 20 个百分点（只有 26 条）" in docs.country_table(d) and "单独看新加坡的成功率" in docs.country_note(d)
    docs, d = country_case(-0.2)
    assert "更少提到" in docs.country_words(d) and "少 10 个百分点" in docs.country_table(d) and "成功率" not in docs.country_note(d)
    d["shares"]["country_tests"][0]["differs"] = False
    assert "没有一处" in docs.country_words(d) and docs.country_table(d) == "" and "不为某个国家单独改" in docs.country_note(d)
    assert docs.points(0.119) == "多 12 个百分点"


def test_country_gaps_are_corrected_and_checked_against_the_labels_only(cats):
    """占比按分错的比例修正过，国家之间的差距也要一样修正；再只用标准答案比一次。"""
    from conftest import ROOT
    s = analyze.store.read_json(ROOT / "results" / "shares.json")
    for t in s["country_tests"]:
        assert t["gap_fixed"] == pytest.approx(t["gap"] * s["factor"][t["cat"]], abs=2e-5)
    rows = score.load_csv(ROOT / "data" / "labels.csv")
    tests = [{"country": "de", "cat": "update", "differs": True}, {"country": "us", "cat": "ads", "differs": False}]
    analyze.gold_gaps([{**r, "model": ""} for r in rows], list(cats), tests)
    info = {r["key"]: r for r in rows}
    gold = [(info[g["key"]]["app"], info[g["key"]]["country"] == "de", "update" in g["labels"].split())
            for p in ("choose", "blind") for g in score.load_csv(ROOT / "data" / "gold" / f"{p}.csv")]
    top = low = 0
    for a in {x[0] for x in gold}:
        here, there = [h for x, c, h in gold if x == a and c], [h for x, c, h in gold if x == a and not c]
        if here and there:
            w = len(here) * len(there) / (len(here) + len(there))
            top, low = top + w * (sum(here) / len(here) - sum(there) / len(there)), low + w
    assert tests[0]["gap_gold"] == pytest.approx(top / low) and tests[0]["n_gold"] == sum(c for _, c, _ in gold) and "gap_gold" not in tests[1]
