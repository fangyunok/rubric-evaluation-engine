# Rubric Evaluation Engine · 编程验收的关键项

[![Scoring checks](https://github.com/fangyunok/rubric-evaluation-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/fangyunok/rubric-evaluation-engine/actions/workflows/ci.yml)　[四组对照](reports/report.md) · [逐项证据](examples/checks.json) · [修改评分标准](examples/policy.json)

**换展之后，已经撤下的标本还能被搜到。这个版本能通过验收吗？**

在[展签索引](https://github.com/fangyunok/coding-agent-benchmark/tree/main/starters/label_index)中，候选程序修好了多语文字匹配和同名去重，却在重建索引时留下旧数据。它通过 4/5 项检查。下面两行复用同一份程序的执行证据，分数线都设为 80%。

| 评测方案 | 该题得分 | 旧展签问题如何处理 | 该题判定 | 六题通过数 |
| --- | ---: | --- | --- | ---: |
| 各项等权 | 4/5 | 普通失败 | 通过 | 6/6 |
| 按行为加权，另设关键项 | 9/10 | 索引重建为必过项 | 拦截 | 5/6 |

分数和放行是两个不同判断。这里同时改变了权重和关键项。为了单独确认关键项的影响，[单测](tests/test_engine.py)还会只取消重建检查的强制要求，保留权重。该题仍为 90 分，判定从拦截变为通过。

## 运行

在仓库根目录使用 Python 3.11+。只用标准库，无需模型服务。

```bash
python -m rubric_engine validate
python -m rubric_engine compare --out out
python -m unittest discover -s tests -v
```

- `out/report.md` 展示两版程序与两套标准的交叉对照，列出具体改善项和新增失败项。
- `out/analysis.json` 保存每项判定、分维度得分、规则指纹和证据指纹。
- `out/baseline.json` 与 `out/candidate.json` 可一起导入 [Eval Platform](https://github.com/fangyunok/eval-platform)。数据集名含规则指纹，避免混用不同标准。也可[直接看五组对照](https://github.com/fangyunok/evaluation-quality-control/raw/refs/heads/main/reports/explorer.html)。

## 数据从哪里来

题目和程序都是为虚构自然博物馆编写的演示样例。这里的布尔值来自[固定版本的真实程序检查](https://github.com/fangyunok/coding-agent-benchmark/blob/275b1dc6dde18995fd39085f72997ba4edbbdab9/reports/checks.json)。不含真实模型结论。评分器不执行提交代码，只读取证据。

把两个仓库放在同一父目录，可先在编程基准中运行 `python -m museum_bench export --check` 复核输出，再回到这里使用原始文件。

```bash
python -m rubric_engine compare --evidence ../coding-agent-benchmark/reports/checks.json --out out
```

## 换成自己的标准

1. 复制 [policy.json](examples/policy.json)。每题有一个分组。每个检查含文字说明、所属维度、正整数分值和是否必过。标准改动时同时更新 `revision`。
2. 按 [checks.json](examples/checks.json) 编写 `版本 → 题号 → 检查名 → 结果`。使用 `true`、`false` 或 `null` 表示通过、失败或待判。多余字段、漏项、重复键和把 0/1 当布尔值的输入都会被拒绝。
3. 对比模式要求版本名为 `baseline` 与 `candidate`。按 [equal.json](examples/equal.json) 提供另一套条件。仅允许改分值、必过标记和总分线，不能借调权更换检查。每题满分为该题所有分值之和，按得分比例判定，再对各题比例取等权平均。判定使用精确分数，页面保留两位小数。
4. 单版本用 `score`，通过 `--version` 指定键名。待判项会阻止发布二值报告，不能作为失败或从分母中删除。`--gate` 要求每题通过，退出码 0 表示达标，1 表示未达标，2 表示配置或输入错误。下面的示例预期返回 1。

```bash
python -m rubric_engine score --version candidate --gate
```

权重和必过项是演示决策，正式验收应在看候选结果前确定。若换了测试逻辑，需要在同一批提交上重跑检查。仅靠两份布尔记录无法判断题目或执行环境是否变化。
