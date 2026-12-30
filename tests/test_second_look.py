"""请人再标一遍的表格：没有预测，没填完的不算，和 AI 助手对得上多少能手算。"""
import csv

import pytest
import second_look as sl
from conftest import ROOT, review
from shn import store

CATS = {"ads": {"name": "广告"}, "cost": {"name": "收费"}}
GOLD = {"a": {"labels": "ads", "leaving": "0"}, "b": {"labels": "ads cost", "leaving": "1"}, "c": {"labels": "", "leaving": "0"}}


def line(key, ads="", cost="", leave="", done="1"):
    return {"编号": key, "广告": ads, "收费": cost, sl.LEAVE: leave, sl.DONE: done}


def test_agreement_hand_check():
    r = sl.compare([line("a", ads="1"), line("b", ads="√", leave="1"), line("c", cost="是"), line("a", done="")], GOLD, CATS)
    assert (r["n"], r["not_done"], r["same_set"]) == (3, 1, 1)
    assert r["overlap"] == pytest.approx(2 * 2 / (3 + 3)) and r["per_label"]["ads"] == {"person": 2, "ai": 2, "both": 2} and r["per_label"]["cost"] == {"person": 1, "ai": 1, "both": 0}
    assert r["leaving"]["tp"] == 1 and r["leaving"]["n_pred"] == 1


def test_zero_and_no_count_as_not_there():
    r = sl.compare([line("a", ads="0", cost="否"), line("c")], GOLD, CATS)
    assert r["per_label"]["ads"] == {"person": 0, "ai": 1, "both": 0} and r["same_set"] == 1


@pytest.mark.parametrize("code", ["utf-8-sig", "gb18030"])
def test_sheet_saved_by_a_spreadsheet_program_is_read(tmp_path, code):
    f = tmp_path / "x.csv"
    f.write_bytes("编号,正文,广告,看完了填1\r\na,\"两行\n文字\",1,1\r\n".encode(code))
    assert sl.read_sheet(f) == [{"编号": "a", "正文": "两行\n文字", "广告": "1", "看完了填1": "1"}]


def test_empty_sheet_and_unknown_ids_are_refused():
    with pytest.raises(ValueError, match="没有一行"):
        sl.compare([line("a", ads="1", done="")], GOLD, CATS)
    with pytest.raises(ValueError, match="不在盲标份"):
        sl.compare([line("z")], GOLD, CATS)


def test_sheet_is_drawn_from_the_blind_part_and_shows_no_answers(cats):
    cfg = store.load_yaml(ROOT / "config" / "apps.yaml")
    rows = [review("text", app="tapo", part="blind" if i % 2 else "rest") | {"key": f"{i:03d}", "rules": "ads", "model": "cost"} for i in range(60)]
    got = sl.pick(rows, 10)
    assert got == sl.pick(rows[::-1], 10) and len({r["key"] for r in got}) == 10 and all(r["part"] == "blind" for r in got)
    s = sl.sheet(got, cats, cfg)
    assert list(s[0]) == ["编号", "应用", "国家", "星级", "标题", "正文", *[v["name"] for v in cats.values()], sl.LEAVE, sl.DONE]
    assert all(r[k] == "" for r in s for k in list(s[0])[6:])


def test_ai_answers_compared_with_themselves_match_fully(cats):
    with open(ROOT / "data" / "gold" / "blind.csv", encoding="utf-8", newline="") as f:
        gold = {r["key"]: r for r in csv.DictReader(f)}
    filled = [{"编号": k, **{v["name"]: "1" if c in g["labels"].split() else "" for c, v in cats.items()}, sl.LEAVE: g["leaving"], sl.DONE: "1"} for k, g in gold.items()]
    r = sl.compare(filled, gold, cats)
    assert r["same_set"] == r["n"] == 200 and r["overlap"] == 1.0
