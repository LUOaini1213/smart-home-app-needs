"""仓库守不守规矩：没有评论原文和昵称、四份不重叠、说明里的数是最新的、网页能单独打开。"""
import csv
import json
import re
from collections import Counter

import build_docs
import pytest
from conftest import ROOT
from shn import store


def rows(name):
    with open(ROOT / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_tables_have_only_the_allowed_columns(cats):
    assert list(rows("data/labels.csv")[0]) == ["key", "app", "country", "date", "stars", "part", "rules", "model", "leaving_rules", "leaving_model"]
    assert list(rows("results/blind_predictions.csv")[0]) == ["key", "rules", "model", "leaving_rules", "leaving_model"]
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    for r in rows("data/labels.csv"):
        assert re.fullmatch(r"[0-9a-f]{16}", r["key"]) and cfg["since"] <= r["date"] <= "2026-12-31" and r["stars"] in "123"
        assert r["app"] in cfg["apps"] and r["country"] in cfg["countries"]
        assert set(r["rules"].split()) <= set(cats) and set(r["model"].replace("-", "").split()) <= set(cats)
    for f in (ROOT / "data" / "gold").glob("*.csv"):
        assert list(csv.DictReader(open(f, encoding="utf-8")))[0].keys() == {"key", "labels", "leaving"}


def test_parts_do_not_overlap_and_gold_is_never_from_the_blind_part():
    t = rows("data/labels.csv")
    part = {r["key"]: r["part"] for r in t}
    assert len(part) == len(t) and sum(p == "blind" for p in part.values()) == 200
    for name in ("explore", "choose"):
        g = rows(f"data/gold/{name}.csv")
        assert {r["key"] for r in g} == {k for k, p in part.items() if p == name}
    assert {r["key"] for r in rows("results/blind_predictions.csv")} == {k for k, p in part.items() if p == "blind"}


def test_no_cell_has_more_than_the_cap():
    cfg, t = store.load_yaml(ROOT / "config" / "apps.yaml"), rows("data/labels.csv")
    n = {}
    for r in t:
        n[r["app"], r["country"]] = n.get((r["app"], r["country"]), 0) + 1
    assert max(n.values()) <= cfg["per_cell"]


def test_documents_match_the_results():
    for name, text in build_docs.build().items():
        want = text if text.endswith("\n") else text + "\n"
        assert (ROOT / name).read_text(encoding="utf-8") == want, f"{name} 不是最新的，运行 scripts/build_docs.py"


def test_missing_number_stops_the_build():
    assert build_docs.fill("有 {{n}} 条", {"n": 3}) == "有 3 条"
    with pytest.raises(KeyError):
        build_docs.fill("有 {{nope}} 条", {"n": 3})


def test_page_is_self_contained_and_data_matches():
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "{{" not in page and not re.search(r'(src|href)="(?!https://github\.com/LUOaini1213|#)', page) and "fetch(" not in page
    d = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
    s = store.read_json(ROOT / "results" / "shares.json")
    assert d["shares"]["all"]["n"] == s["all"]["n"] == len(rows("data/labels.csv"))
    assert d["priority"]["orders"]["main"] == store.read_json(ROOT / "results" / "priority.json")["orders"]["main"]
    assert (ROOT / "docs" / ".nojekyll").exists()


def test_headline_names_the_problems_with_the_biggest_corrected_share(cats):
    a = store.read_json(ROOT / "results" / "shares.json")["all"]["cats"]
    top = sorted(a, key=lambda c: -a[c]["share"])[:3]
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    lead = re.search(r'<p class="lead">(.*?)</p>', page, re.S).group(1)
    assert re.findall(r"「(.+?)」", lead) == [cats[c]["name"] for c in top] and ".share-b.cats[x].share" in page


def test_requirement_page_is_about_the_first_problem_and_is_checkable():
    first = store.read_json(ROOT / "results" / "priority.json")["orders"]["main"][0]
    assert first == store.read_json(ROOT / "data" / "first_problem_breakdown.json")["cat"], "第一名变了，产品需求要重写"
    text = (ROOT / "docs" / "requirement.md").read_text(encoding="utf-8")
    assert len(re.findall(r"^\| \d+ \|", text, re.M)) >= 6 and "假设" in text and "问工程师" in text and "卖给谁" in text


def test_breakdown_adds_up():
    b = store.read_json(ROOT / "data" / "first_problem_breakdown.json")
    assert sum(k["n"] for k in b["kinds"]) == b["read"] == len(b["items"]) == 80
    assert {k["id"]: k["n"] for k in b["kinds"]} == dict(Counter(b["items"].values()))
    assert set(b["worked_before"]["keys"]) | set(b["said_how_long"]["keys"]) <= set(b["items"])
    part = {r["key"]: r["part"] for r in rows("data/labels.csv")}
    assert {part[k] for k in b["items"]} <= {"explore", "choose"}


def test_results_and_choice_agree():
    c = store.load_yaml(ROOT / "config" / "choice.yaml")["method"]
    last = "blind" if (ROOT / "results" / "accuracy_blind.json").exists() else "choose"
    assert store.read_json(ROOT / "results" / f"accuracy_{last}.json")["pick"] == c == store.read_json(ROOT / "results" / "shares.json")["method"]
