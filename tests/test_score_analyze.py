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


def test_words_say_when_the_first_place_changes():
    import build_docs
    cats = {c: {"name": c} for c in "abcdef"}
    same = {h: list("abcde") for h in build_docs.HOW_NAME}
    d = {"cats": cats, "cfg": {"countries": {"us": "美国", "sg": "新加坡"}},
         "priority": {"orders": same, "raw_order": list("abcde"), "first_without_country": {"us": "a", "sg": "a"}}}
    assert "第一名都不变" in build_docs.close_words(d)
    d["priority"]["raw_order"] = list("bacde")
    assert "并列" in build_docs.close_words(d) and "「b」" in build_docs.close_words(d)
    assert "第一名都不变" in build_docs.rank_words(d) and "同样五类" in build_docs.rank_words(d)
    d["priority"]["orders"] = {**same, "reach": list("bacdf")}
    text = build_docs.rank_words(d)
    assert "第一名会变" in text and "「b」" in text and "有 4 类" in text
    d["priority"]["raw_order"], d["priority"]["orders"] = list("abcde"), same
    d["priority"]["first_without_country"] = {"us": "a", "sg": "b"}
    text = build_docs.close_words(d)
    assert "并列" in text and "去掉新加坡的评论" in text and "美国" not in text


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
    assert "很近" in build_docs.blind_words(d) and "+0.055" in build_docs.blind_words(d)
    b["diff"], b["diff_ci"] = 0.2, [0.12, 0.28]
    assert "很近" not in build_docs.blind_words(d)
    assert len(build_docs.blind_words(d, full=False)) < len(build_docs.blind_words(d))
