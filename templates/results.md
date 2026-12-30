# 完整结果

本页的数由 `scripts/build_docs.py` 从 `results/` 填进来。占比都是「占 1 到 3 星评论的百分之几」，括号里是 95% 误差范围。

## 抽到了什么

取到 {{fetched}} 条评论，其中 {{since}} 以后、1 到 3 星的有 {{low}} 条，每格最多抽 {{per_cell}} 条，共抽 {{drawn}} 条；{{used_words}}下表每格是「用了几条 / 低分几条 / 这段时间一共取到几条」。

{{cells_table}}

## 用哪种分类办法

{{choose_n}} 条评论由 AI 助手只看原文标好。标的时候没有看任何预测。

{{accuracy_choose}}

差距 {{diff}}（95% 区间 {{diff_lo}} 到 {{diff_hi}}）。事先定的规则是「高出 0.05 以上，而且区间不包含 0，才用大模型」，所以用{{method}}。

{{labels_choose}}

不靠程序，直接数这 {{choose_n}} 条的标准答案，提到最多的三类是{{gold_words}}。

查全：真有 10 条，找出来几条。查准：它说 10 条是，几条真的是。查全或查准不到 60%、要先读原文再用的类：{{weak}}。

「说要走」用同一种办法判断。标准答案里只有 {{leave_n}} 条，数很粗：{{leave_words}}。程序说有 {{leave_over}}，所以下表里「说要走的」百分比不能直接引用，只用来比哪一类更高。

大模型一共做了 {{model_reviews}} 条，给了 {{quotes}} 句原话，{{quotes_bad}} 句在评论里找不到，已经丢掉。

{{blind}}

## 先后表

{{ranking}}

「重抽」是把评论重新抽 1,000 次，看名次稳不稳。{{other_words}}

换权重：

{{orders}}

{{rank_words}}

{{corrected_words}}这一步是看过挑选份的结果以后加的，不在事先的设计里。

{{corrected}}

## 各应用

{{by_app}}

应用之间不要直接比好坏：各款卖的设备不一样，评论的时间段也不一样（评论多的应用，订阅源只给最近几个月）。

## 各国

{{by_country}}

同一款应用内部比国家，一共比了 {{n_tests}} 次，{{n_differs}} 处过了检验：{{country_words}}。没过的，只能说看不出差别。

## 测试

故意改坏 {{planted}} 处关键代码，测试抓到 {{caught}} 处，清单在 `results/mutation.json`。
