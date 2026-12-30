"""统计和先后表，用能手算的小例子。"""
import numpy as np
import pytest
from shn import rank, stats


def test_wilson_hand_check():
    lo, hi = stats.wilson(8, 10)
    assert (round(lo, 3), round(hi, 3)) == (0.490, 0.943)
    assert stats.wilson(0, 20)[0] == 0 and stats.wilson(0, 20)[1] == pytest.approx(0.161, abs=1e-3) and stats.wilson(0, 0) == (0.0, 1.0)


def test_f1_hand_check():
    m = stats.prf([1, 1, 1, 0], [1, 1, 0, 1])
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3) and m["n_gold"] == 3
    G, P = np.array([[1, 0], [1, 0], [0, 1]], bool), np.array([[1, 0], [0, 0], [0, 1]], bool)
    assert stats.macro_f1(G, P) == pytest.approx((2 / 3 + 1) / 2) and stats.micro_f1(G, P) == pytest.approx(0.8)
    assert stats.macro_f1(G, P, [1]) == 1.0


def test_country_gap_is_compared_inside_each_app():
    """甲应用人人抱怨、乙应用没人抱怨；德国的评论多半来自甲。各应用内部没有差别，就不该说德国更常抱怨。"""
    app = np.array(["a"] * 50 + ["b"] * 50)
    here = np.array([1] * 40 + [0] * 10 + [1] * 10 + [0] * 40, bool)
    hit = np.array([1.0] * 50 + [0.0] * 50)
    assert stats.gap(hit, here) == pytest.approx(0.6)
    t = stats.shuffle_test(hit, here, app, reps=200)
    assert t["gap"] == pytest.approx(0) and t["p"] == 1.0


def test_shuffle_test_finds_a_real_gap_and_reports_no_comparison():
    app, here = np.array(["a"] * 100), np.array([1] * 50 + [0] * 50, bool)
    t = stats.shuffle_test(np.array([1] * 40 + [0] * 10 + [0] * 40 + [1] * 10), here, app, reps=500)
    assert t["gap"] == pytest.approx(0.6) and t["p"] == pytest.approx(1 / 501)
    assert stats.shuffle_test(np.ones(4), np.ones(4, bool), np.array(["a"] * 4))["p"] is None


def test_benjamini_hochberg_hand_check():
    assert stats.benjamini_hochberg([0.01, 0.04, 0.03, 0.5]) == [True, False, False, False]
    assert stats.benjamini_hochberg([0.04, 0.03, 0.02, 0.05]) == [True] * 4 and stats.benjamini_hochberg([0.9]) == [False]


def small():
    """100 条评论，三类：甲 60 条、乙 40 条、丙 5 条。"""
    L = np.zeros((100, 3), bool)
    L[:60, 0], L[50:90, 1], L[95:, 2] = True, True, True
    stars = np.where(np.arange(100) < 50, 2, 1)
    return L, stars, np.arange(100) >= 80, np.array(["us", "de"] * 50)


def test_priority_scores_hand_check():
    L, stars, leaving, country = small()
    p = rank.parts(L, stars, leaving, country, ["us", "de"], 30)
    assert list(p["ranked"]) == [True, True, False]
    assert p["one_star"][:2] == pytest.approx([1 / 6, 1.0]) and p["leaving"][:2] == pytest.approx([0, 0.25])
    assert p["reach"][:2] == pytest.approx([1.0, 2 / 3]) and p["severity"][:2] == pytest.approx([1 / 12, 1.0])
    assert p["agree"][0] == 1.0
    s = rank.score(p)
    assert s[0] == pytest.approx(100 * (0.5 + 0.3 / 12 + 0.2)) and s[1] == pytest.approx(100 * (0.5 * 2 / 3 + 0.3 + 0.2)) and s[2] == -1
    assert rank.order(s) == [1, 0] and rank.order(rank.score(p, "reach")) == [0, 1]
    assert rank.score(p, "product")[1] == pytest.approx(100 * 2 / 3)


def test_top3_counts_only_judged_countries():
    L = np.zeros((60, 5), bool)
    for j, k in enumerate((25, 20, 15, 10, 2)):
        L[:k, j] = True
    L[30:, 4] = True        # 马来西亚只提到第五类，但条数不够，不能算
    country = np.array(["us"] * 30 + ["my"] * 30)
    p = rank.parts(L, np.ones(60, int), np.zeros(60, bool), country, ["us"], 1)
    assert list(p["countries_top3"]) == [1, 1, 1, 0, 0]


def test_stability_adds_up_and_weights_match_the_design():
    L, stars, leaving, country = small()
    r = rank.stability(L, stars, leaving, country, country, ["us", "de"], 30, reps=50)
    assert r["first"].sum() == pytest.approx(1) and r["first"][1] > 0.9 and r["top5"][0] == 1.0
    assert rank.WEIGHTS["main"] == (0.5, 0.3, 0.2) and rank.WEIGHTS["severity"] == (0.3, 0.5, 0.2) and rank.TOP_K == 3
    assert all(sum(w) == pytest.approx(1) for w in rank.WEIGHTS.values())


def test_saved_numbers_are_rounded(tmp_path):
    from shn import store
    store.write_json(tmp_path / "a.json", {"x": [1 / 3, (2 / 3, 1)], "n": 7})
    assert store.read_json(tmp_path / "a.json") == {"x": [0.33333, [0.66667, 1]], "n": 7}
