# 同一份程序，换一套验收标准

两版程序各运行一次采集检查结果，两套评分标准复用相同布尔证据。表里的平均分对题目等权，放行还要求所有关键检查通过。

| 评分标准 | 程序 | 平均分（百分制） | 通过 | 关键项拦截 |
| --- | --- | ---: | ---: | ---: |
| catalog-safe | baseline | 76.67 | 4/6 | 1 |
| catalog-safe | candidate | 98.33 | 5/6 | 1 |
| equal-points | baseline | 80.00 | 4/6 | 0 |
| equal-points | candidate | 96.67 | 6/6 | 0 |

## 代码修改影响

改善 6 项，退步 1 项。两版都未整题通过时，也可能有以前能通过的子项退步。

改善项为 gallery_hours.rollover、label_index.collisions、label_index.unicode、tray_batches.limits、visit_peaks.plateaus、visit_peaks.ties。

退步项为 label_index.rebuild。

## 逐题核对

下表每行固定同一份程序。右侧只改变评分标准。

| 程序 | 题目 | 原始得分 | 原判定 | 新得分 | 新判定 | 未通过的检查 |
| --- | --- | ---: | --- | ---: | --- | --- |
| baseline | gallery_hours | 8/10 | pass | 4/5 | pass | rollover |
| baseline | label_index | 4/10 | blocked | 3/5 | below_minimum | collisions、unicode |
| baseline | loan_desk | 10/10 | pass | 5/5 | pass | 无 |
| baseline | loan_gaps | 10/10 | pass | 5/5 | pass | 无 |
| baseline | tray_batches | 8/10 | pass | 4/5 | pass | limits |
| baseline | visit_peaks | 6/10 | below_minimum | 3/5 | below_minimum | plateaus、ties |
| candidate | gallery_hours | 10/10 | pass | 5/5 | pass | 无 |
| candidate | label_index | 9/10 | blocked | 4/5 | pass | rebuild |
| candidate | loan_desk | 10/10 | pass | 5/5 | pass | 无 |
| candidate | loan_gaps | 10/10 | pass | 5/5 | pass | 无 |
| candidate | tray_batches | 10/10 | pass | 5/5 | pass | 无 |
| candidate | visit_peaks | 10/10 | pass | 5/5 | pass | 无 |

`blocked` 表示关键项失败，`below_minimum` 表示未达到分数线。两个条件同时不满足时，表内优先显示关键项失败。[分值](../examples/policy.json)与[等权方案](../examples/equal.json)可逐项核对。失败项及输入指纹见 [原始分析](analysis.json)。
