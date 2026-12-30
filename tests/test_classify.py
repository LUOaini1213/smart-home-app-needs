"""关键词、大模型、原话核对。"""
import json
import re
import urllib.error

import pytest
from conftest import ROOT, review
from shn import evidence, llm, store
from shn.rules import KeywordRules


@pytest.fixture(scope="module")
def rules():
    return KeywordRules(ROOT / "config" / "keywords.yaml")


@pytest.mark.parametrize(("text", "want"), [
    ("The porch camera has been offline since Tuesday", {"connection"}),
    ("Die Kamera ist ständig offline", {"connection"}),
    ("I get no notifications when somebody walks up", {"alerts"}),
    ("Viel zu viel Werbung", {"ads"}),
    ("Ohne Abo kann man nichts speichern, viel zu teuer", {"cost"}),
    ("It crashes every time", {"broken"}),
    ("Everything is so slow", {"slow"}),
    ("I can’t log in", {"account"}),
    ("Too complicated for my parents", {"usability"}),
    ("Garbage. Do not buy.", set()),
])
def test_rules_on_plain_sentences(rules, text, want):
    assert set(rules.classify(review(text))) == want


def test_rules_read_the_title_and_skip_lookalikes(rules):
    assert "ads" in rules.classify(review("why?", title="Ads everywhere"))
    assert "update" not in rules.classify(review("Update 2: still waiting"))
    assert "ads" not in rules.classify(review("I had high hopes and it loads badly"))        # 词里面夹着 ads 不算


def test_leaving_is_about_the_writer_not_advice(rules):
    assert rules.leaving(review("Sending it back tomorrow")) and rules.leaving(review("Ich werde zu einem anderen Anbieter wechseln"))
    assert not rules.leaving(review("Do not buy this, keep your money"))


def test_evidence_needs_the_words_to_be_there():
    s = "My camera’s feed is GONE, again!"
    assert evidence.check("feed is GONE", s) == "exact"
    assert evidence.check("my cameras feed is gone again", s) == "loose"
    assert evidence.check("my camera exploded", s) == "made_up"
    assert evidence.check("my doorbell is gone", s) == "made_up" and evidence.check("is", s) == "made_up" and evidence.check("", s) == "made_up"


def answer(*pairs):
    return {"content": json.dumps({"problems": [{"label": a, "quote": b} for a, b in pairs], "leaving": True})}


def test_model_labels_without_a_real_quote_are_dropped(cats):
    r = llm.classify(review("It is offline all day"), "sys", cats, ask=lambda m, f: answer(("connection", "offline all day"), ("ads", "too many ads")))
    assert r["final"] == ["connection"] and r["dropped"] == ["ads"] and r["status"] == "ok" and r["leaving"] is True


def test_model_bad_format_is_asked_again_and_then_given_up(cats):
    seq = iter([{"content": "not json"}, answer(("connection", "offline"))])
    r = llm.classify(review("offline"), "sys", cats, ask=lambda m, f: next(seq))
    assert r["final"] == ["connection"] and r["bad_format"] == 1
    r = llm.classify(review("offline"), "sys", cats, ask=lambda m, f: {"content": '{"problems":[{"label":"zzz","quote":"offline"}],"leaving":false}'})
    assert r["status"] == "no_result" and r["final"] == [] and r["bad_format"] == 2


def test_model_timeouts_are_counted_and_long_reviews_are_cut(cats):
    def ask(m, f):
        assert len(m[1]["content"]) <= llm.MAX_CHARS + 5
        raise urllib.error.URLError("x")
    r = llm.classify(review("a" * 2000), "sys", cats, ask=ask)
    assert r["errors"] == 2 and r["cut"] and r["status"] == "no_result"


def test_prompt_keywords_and_categories_agree(cats):
    assert 8 <= len(cats) <= 10 and all({"name", "def", "not"} == set(v) for v in cats.values())
    words = store.load_yaml(ROOT / "templates" / "words.yaml")
    assert set(words) == set(cats) and all(w["do"] and w["who"] and len(w["says"]) >= 3 for w in words.values())
    assert set(store.load_yaml(ROOT / "config" / "keywords.yaml")["labels"]) == set(cats)
    prompt = store.load_yaml(ROOT / "config" / "choice.yaml")["prompt"]
    body = (ROOT / "prompts" / f"{prompt}.md").read_text(encoding="utf-8")
    n = 0
    for text, ans in re.findall(r"评论：(.+)\n回答：(\{.*\})", body):
        for x in json.loads(ans)["problems"]:
            assert x["label"] in cats and evidence.check(x["quote"], text) == "exact"
            n += 1
    assert n >= 6
    system = llm.system_prompt(body, cats)
    assert "{categories}" not in system and all(v["name"] in system for v in cats.values())
