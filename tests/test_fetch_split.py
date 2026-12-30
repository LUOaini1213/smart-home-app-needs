"""取评论和抽样：昵称不留、翻到旧的就停、四份不重叠、每格不超过上限。"""
import json

import split
from conftest import ROOT
from shn import fetch


def entry(i, stars="1", date="2026-05-01T00:00:00-07:00"):
    return {"id": {"label": str(i)}, "im:rating": {"label": stars}, "im:version": {"label": "1.0"}, "updated": {"label": date},
            "author": {"name": {"label": "Nick Name"}, "uri": {"label": "https://example.com/u/1"}},
            "title": {"label": "t"}, "content": {"label": "body"}}


def test_minimise_drops_nickname_and_raw_id():
    r = fetch.minimise(entry(123456789), "x", "us", "9")
    assert set(r) == {"key", "app", "country", "date", "stars", "version", "title", "text"}
    assert "Nick" not in json.dumps(r) and "123456789" not in json.dumps(r) and len(r["key"]) == 16
    assert r["stars"] == 1 and r["date"] == "2026-05-01"


def test_xml_and_json_give_the_same_review():
    xml = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:im="http://itunes.apple.com/rss">
    <link rel="last" href="https://x/page=4/id=9/xml"/><entry><id>77</id><title>t</title><updated>2026-05-01T00:00:00-07:00</updated>
    <im:rating>1</im:rating><im:version>1.0</im:version><author><name>Nick</name></author>
    <content type="text">body</content><content type="html">no</content></entry></feed>"""
    p = fetch.parse_xml(xml)
    assert fetch.parse_page(p, "x", "us", "9") == fetch.parse_page({"feed": {"entry": entry(77)}}, "x", "us", "9")
    assert fetch.last_page(p) == 4


def test_sweep_keeps_going_until_pages_arrive_and_respects_skip():
    calls, got = [], []

    def get(url):
        calls.append(url)
        if "page=3" in url:
            raise OSError("offline")
        return {"feed": {"entry": [entry(len(calls))]}} if len(calls) > 2 else {"feed": {}}

    t = iter(range(1000))
    todo = [("a", "us", 1), ("a", "us", 2), ("a", "us", 3), ("a", "us", 9)]
    res = fetch.sweep(todo, {"a": {"app_id": "9"}}, get=get, on_page=lambda i, rows: got.append(i), workers=1, pause=0,
                      skip=lambda x: x[2] == 9, clock=lambda: next(t), deadline=4, sleep=lambda s: None)
    assert ("a", "us", 1) in got and ("a", "us", 2) in got
    assert res["left"] == [("a", "us", 3)] and len({u.rsplit("id=9/")[1] for u in calls}) > 1


def test_sweep_stops_asking_for_pages_that_became_too_old():
    """第一圈取到第 1 页以后，才知道后面的页都太旧；第二圈就不该再去要。"""
    asked, got = [], []

    def get(url):
        asked.append(int(url.split("page=")[1].split("/")[0]))
        return {"feed": {"entry": [entry(1)]}} if asked[-1] == 1 else {"feed": {}}

    t = iter(range(100))
    res = fetch.sweep([("a", "us", 1), ("a", "us", 5)], {"a": {"app_id": "9"}}, get=get, on_page=lambda i, rows: got.append(i), workers=1,
                      pause=0, skip=lambda x: bool(got) and x[2] > 1, clock=lambda: next(t), deadline=6, sleep=lambda s: None)
    assert asked == [1, 5] and res["left"] == []


CFG = {"seed": 1, "since": "2025-01-01", "max_stars": 3, "per_cell": 20}


def fake(n, app="a", country="us", stars=1, date="2026-01-01"):
    return [{"key": f"{app}{country}{stars}{date}{i:04d}", "app": app, "country": country, "stars": stars, "date": date} for i in range(n)]


def test_split_takes_only_recent_low_star_reviews_and_caps_each_cell():
    rows = fake(50) + fake(5, country="my") + fake(9, stars=4) + fake(9, date="2024-12-31")
    ex = split.draw_explore(rows, CFG, 6)
    out = split.split(rows, CFG, ex)
    n = {c: sum(r["country"] == c for r in out) for c in ("us", "my")}
    assert n == {"us": 20, "my": 5} and all(r["stars"] <= 3 and r["date"] >= "2025-01-01" for r in out)
    assert {r["key"] for r in out if r["part"] == "explore"} == set(ex) and len({r["key"] for r in out}) == len(out)


def test_split_does_not_depend_on_download_order():
    rows = [r for c in ("us", "gb", "de") for r in fake(400, country=c)]
    cfg = {**CFG, "per_cell": 200}
    ex = split.draw_explore(rows, cfg, 24)
    a, b = split.split(rows, cfg, ex), split.split(rows[::-1], cfg, ex[::-1])
    assert {(r["key"], r["part"]) for r in a} == {(r["key"], r["part"]) for r in b}
    count = {p: sum(r["part"] == p for r in a) for p in ("blind", "explore", "choose", "rest")}
    assert count == {"blind": 200, "explore": 24, "choose": 150, "rest": 226}
    assert max(sum(r["country"] == c for r in rows if r["key"] in ex) for c in ("us", "gb", "de")) == 8


def test_config_matches_the_design():
    from shn import store
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    assert (cfg["since"], cfg["max_stars"], cfg["per_cell"], cfg["min_n"]) == ("2025-01-01", 3, 45, 30)
