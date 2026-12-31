# 智能家居应用的低分评论，变成「先改哪几件」

读 {{n_apps}} 款智能家居、安防摄像头和家用路由器应用（{{apps}}）在 {{n_countries}} 个国家的 {{n}} 条低分公开评论，分成 {{n_cats}} 类问题，排出先做哪几件，再写成一页产品需求。{{lead}}最大的局限：写评论的只是少数人，分类由程序做，也会分错。

| 想看什么 | 在哪里 |
|---|---|
| 结论和可以点的图表 | [在线网页](https://luoaini1213.github.io/smart-home-app-needs/)；也可以下载后双击 [docs/index.html](docs/index.html)，不用联网 |
| 先做的那件事：一页产品需求，和「卖给谁、怎么跟人讲」 | [docs/requirement.md](docs/requirement.md) |
| 全部数字 | [docs/results.md](docs/results.md) |
| 看评论之前写好的设计，和后来改了什么 | [docs/design.md](docs/design.md) |

![网页截图](docs/img/page.png)

## 先做这五件

{{top5}}

- 前两名：{{check_brief}}每种排法的结果列在 [docs/results.md](docs/results.md)。
- {{stable_words}}
- 各国差别：{{country_words}}
- 样本少的地方不下结论：{{cells_all}} 个「应用加国家」的格子里，只有 {{cells_enough}} 个够 {{min_n}} 条。新加坡 {{sg_n}} 条、马来西亚 {{my_n}} 条，各应用合起来才够看。

## 怎么做的

1. **取评论。** 苹果应用商店公开的评论订阅源，不用登录。只看最近 24 个月、1 到 3 星。不看好评，是因为好评多少主要看应用弹不弹窗请人打分。
2. **定类别。** 先随机读 100 条，再定 {{n_cats}} 类。一条评论可以有几个标签。
3. **比两种分类办法。** 关键词规则，和在自己笔记本上跑的大模型（qwen3.5:4b）。大模型每打一个标签都要抄一句原话，程序去原文里找，找不到就丢掉。事先定好：大模型要明显更准才用它，否则用关键词。
4. **修正占比。** 大模型有的类多报、有的类少报。按标准答案和它的出入修正，误差范围里也算进这一层不准。
5. **排先后。** 公式和换权重的办法都在看结果之前写好；修正占比、去掉一个国家再排这些是看过结果以后加的，写明了。

## 哪种分类办法更准

两份评论都没有用来调规则和提示词，标准答案都由 AI 助手只看原文标好，后一份由另一个没有参与开发的 AI 助手标。下表是宏平均 F1：每一类算一个 0 到 1 的准确分，再平均，越高越准。

{{accuracy_brief}}

## 怎么运行

```
python -m pip install -r requirements.txt
python -m pytest                      # 测试，不联网，不用大模型
python scripts/reproduce.py           # 从仓库里的标签重算全部结果、说明和网页
```

从头来一遍要先取评论（取到的会是新的评论，数字会不同）：`scripts/fetch_reviews.py`，`scripts/split.py`，`scripts/run_llm.py`（要本机装 Ollama），`scripts/make_labels.py`，再运行 `scripts/reproduce.py`。大模型在 4 GB 显存的笔记本上，每条评论约 {{model_seconds}} 秒。

想换一份自己标的答案重新算分：`python scripts/score.py blind --labels 标好的文件.jsonl --by "谁标的"`。

想请人核对 AI 助手的标准答案：`python scripts/second_look.py make` 随机挑 40 条做成表格（要本机的评论原文），填好以后 `python scripts/second_look.py compare --labels 表格.csv --by "谁标的"`，看两边对得上多少。

## 局限

- 写评论的只是少数人，占比是「占低分评论的百分之几」，不能当成「多少用户有这个问题」。
- 标准答案都是 AI 助手标的（盲标那份由另一个没有参与开发的 AI 助手标），没有人逐条核对过。AI 助手和大模型可能错在相似的地方。
- 商店里的评论多半在说应用，画质、电池这些硬件问题会少报。有人嫌应用占空间太大、耗手机的电，这 {{n_cats}} 类里没有地方放，下一版要加一类。
- 占比按有标准答案的 {{fixed_n}} 条评论修正过。条数少的类，修正数本身也不准，所以误差范围比较宽。
- 订阅源常返回空页，有不少页一直没取到；有的应用在新加坡、马来西亚一条也没有，分不清是真没有还是没取到。

## 用了什么现成的

取评论、误差范围、准确率、原话核对这几段代码，改自作者的另一个仓 [strategy-game-feedback](https://github.com/LUOaini1213/strategy-game-feedback)。新写的是：类别和词表（英语、德语）、抽样、同一款应用内部比国家的检验、先后公式和换权重、产品需求、网页。

## 数据和署名

评论来自苹果应用商店公开的评论订阅源。仓库里只有编号的哈希、日期、星级、应用、国家和标签，没有昵称，也没有评论原文；评论的著作权属于写评论的人。应用名称属于各自的权利人，几款并列，只为比较问题，本项目和它们、和苹果公司都没有关系。

作者 Wenjie Luo（GitHub LUOaini1213）。个人学习项目，代码、标注、概括和文字由 AI 编程助手协助完成。代码、标签和说明用 MIT 许可（见 LICENSE）。

## English summary

{{n}} public one-to-three-star App Store reviews of {{n_apps}} smart home, security camera and router apps in {{n_countries}} countries, sorted into {{n_cats}} problem types and turned into a ranked list of what to fix first, a one-page product requirement and an offline web page. Shares are of low-star reviews, not of all users; they are corrected for the measured classification error and come with 95% intervals; cells with fewer than {{min_n}} reviews are not judged. Countries are compared within the same app. A keyword list and a 4B model on a laptop were compared under a rule fixed in advance; reference labels were made by an AI assistant. No review text is stored in this repository. Personal study project, not affiliated with any of the apps or with Apple.
