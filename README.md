# 智能家居应用的低分评论，变成「先改哪几件」

读 8 款智能家居、安防摄像头和家用路由器应用（Tapo、eufy、Ring、Reolink、Arlo、Google Home、eero、Deco）在 6 个国家的 1061 条低分公开评论，分成 10 类问题，排出先做哪几件，并把第一件写成一页产品需求。提到最多、综合排下来也是第一的，是「闪退、功能失灵」（28%）。它和「难用、缺功能」咬得很紧：不把程序分错的部分修正掉，第一名就是「难用、缺功能」。最大的局限：写评论的只是少数人，而且准确率还没有定论：另外留了 200 条从没打开过的评论，等别人盲标完再算。

| 想看什么 | 在哪里 |
|---|---|
| 结论和可以点的图表 | 下载后双击 [docs/index.html](docs/index.html)，不用联网 |
| 排第一那件事的一页产品需求，和「卖给谁、怎么跟人讲」 | [docs/requirement.md](docs/requirement.md) |
| 全部数字 | [docs/results.md](docs/results.md) |
| 看评论之前写好的设计，和后来改了什么 | [docs/design.md](docs/design.md) |

![网页截图](docs/img/page.png)

## 先做这五件

| 先后 | 哪类问题 | 先做什么 | 低分评论里占 | 这类里打 1 星的 |
| --- | --- | --- | --- | --- |
| 1 | 闪退、功能失灵 | 列出用户每天用的几个功能，发布前逐个在旧手机和旧设备上跑一遍 | 28% | 73% |
| 2 | 难用、缺功能 | 每天用的三四个动作一步到位，去掉老功能之前先问用的人 | 23% | 61% |
| 3 | 连不上、老掉线 | 让设备掉线以后自己连回来，连不上时说清楚断在哪一段（手机、路由器、云端还是设备） | 18% | 77% |
| 4 | 更新以后变差 | 更新前先小范围试，出事能退回去；常用功能的位置不随便动 | 19% | 68% |
| 5 | 订阅收费和价格 | 把不订阅能用什么、不能用什么写在包装和购买页上，基本的提醒和录像不锁 | 5% | 71% |

- 换另外四套权重，第一名都不变。每套权重都进前五的有 4 类：「闪退、功能失灵」「难用、缺功能」「连不上、老掉线」「更新以后变差」。第五名「订阅收费和价格」不稳：重抽 1,000 次，只有 38% 进前五。不修正、直接用程序数出来的条数排，第一名是「难用、缺功能」（37%，「闪退、功能失灵」是 34%）；但这一类程序多报得厉害，它说的每 10 条里，按标准答案只该有约 6 条。所以这两类咬得很紧，都值得先做。
- 各国差别：没有一处过得了检验，只能说看不出可靠的差别。
- 样本少的地方不下结论：48 个「应用加国家」的格子里，只有 24 个够 30 条。新加坡 69 条、马来西亚 56 条，各应用合起来才够看。

## 怎么做的

1. **取评论。** 苹果应用商店公开的评论订阅源，不用登录。只看最近 24 个月、1 到 3 星。不看好评，是因为好评多少主要看应用弹不弹窗请人打分。
2. **定类别。** 先随机读 100 条，再定 10 类。一条评论可以有几个标签。
3. **比两种分类办法。** 关键词规则，和在自己笔记本上跑的大模型（qwen3.5:4b）。大模型每打一个标签都要抄一句原话，程序去原文里找，找不到就丢掉。事先定好：大模型要明显更准才用它，否则用关键词。
4. **修正占比。** 大模型有的类多报、有的类少报。按标准答案和它的出入修正，误差范围里也算进这一层不准。
5. **排先后。** 公式和换权重的办法都在看结果之前写好；修正占比这一步是后来加的，不修正的结果也列出来。

## 哪种分类办法更准

150 条评论由 AI 助手只看原文标好，没有用来调规则和提示词。宏平均 F1 是每一类算一个 0 到 1 的准确分再平均，两种办法是：

| 做法 | 宏平均 F1（95% 区间） | 微平均 F1 |
| --- | --- | --- |
| 关键词规则 | 0.62（0.55 到 0.67） | 0.62 |
| 本机大模型 | 0.70（0.64 到 0.74） | 0.71 |

差距是 +0.08（95% 区间 +0.02 到 +0.15），按事先写好的规则，用**本机大模型**。

另外留了 200 条开发时从没打开过的评论，等别人盲标。标完以前，不能说准确率是多少。

## 怎么运行

```
python -m pip install -r requirements.txt
python -m pytest                      # 测试，不联网，不用大模型
python scripts/reproduce.py           # 从仓库里的标签重算全部结果、说明和网页
```

从头来一遍要先取评论（取到的会是新的评论，数字会不同）：`scripts/fetch_reviews.py`，`scripts/split.py`，`scripts/run_llm.py`（要本机装 Ollama），`scripts/make_labels.py`，再运行 `scripts/reproduce.py`。大模型在 4 GB 显存的笔记本上，每条评论约 3.5 秒。

盲标完成以后算分，一条命令：`python scripts/score.py blind --labels 标好的文件.jsonl --by "谁标的"`。

## 局限

- 写评论的只是少数人，占比是「占低分评论的百分之几」，不能当成「多少用户有这个问题」。
- 挑选用的标准答案是 AI 助手标的，AI 助手和大模型可能错在相似的地方。
- 商店里的评论多半在说应用，画质、电池这些硬件问题会少报。
- 占比按有标准答案的 150 条评论修正过。条数少的类，修正数本身也不准，所以误差范围比较宽。
- 订阅源常返回空页，有不少页一直没取到；有的应用在新加坡、马来西亚一条也没有，分不清是真没有还是没取到。

## 用了什么现成的

取评论、误差范围、准确率、原话核对这几段代码，改自作者的另一个仓 [strategy-game-feedback](https://github.com/LUOaini1213/strategy-game-feedback)。新写的是：类别和词表（英语、德语）、抽样、同一款应用内部比国家的检验、先后公式和换权重、产品需求、网页。

## 数据和署名

评论来自苹果应用商店公开的评论订阅源。仓库里只有编号的哈希、日期、星级、应用、国家和标签，没有昵称，也没有评论原文；评论的著作权属于写评论的人。应用名称属于各自的权利人，几款并列，只为比较问题，本项目和它们、和苹果公司都没有关系。

作者 Wenjie Luo（GitHub LUOaini1213）。个人学习项目，代码、标注、概括和文字由 AI 编程助手协助完成。代码、标签和说明用 MIT 许可（见 LICENSE）。

## English summary

1061 public one-to-three-star App Store reviews of 8 smart home, security camera and router apps in 6 countries, sorted into 10 problem types and turned into a ranked list of what to fix first, a one-page product requirement and an offline web page. Shares are of low-star reviews, not of all users; they are corrected for the measured classification error and come with 95% intervals; cells with fewer than 30 reviews are not judged. Countries are compared within the same app. A keyword list and a 4B model on a laptop were compared under a rule fixed in advance; reference labels were made by an AI assistant. No review text is stored in this repository. Personal study project, not affiliated with any of the apps or with Apple.
