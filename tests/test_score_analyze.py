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
    s, p = analyze.analyze(rows, CATS, cfg, "rules")
    assert s["judged_countries"] == ["us"] and not s["by_country"]["my"]["enough"] and s["by_country"]["us"]["enough"]
    assert s["all"]["cats"]["ads"]["k"] == 50 and s["all"]["cats"]["ads"]["share"] == 0.5
    assert {t["country"] for t in s["country_tests"]} == {"us"} and p["table"][-1]["cat"] == "connection" and not p["table"][-1]["ranked"]
    assert sum(v["n"] for v in s["by_cell"].values()) == 100 and np.isclose(p["all_one_star"], 1)
