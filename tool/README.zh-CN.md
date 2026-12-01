# 用已有 CI 报告比较两份测试清单

两份清单各选相同数量的测试。工具回答“A 比 B 多选中了几个至少失败过一次的测试”。同一个测试失败多次只计一次，两份清单共有的测试抵消。Python 3.9 以上即可运行，无需安装其他库。

从研究包根目录运行内置示例。

```sh
cd tool/examples
python3 ../retry_audit.py inventory manifest.json
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv --open browser
```

示例中的 browser 测试都预期通过，其合成 XML 记录最后一次尝试，因此清单中显式填写了 `junit-terminal`。两份清单的末次失败数相差 +1，曾经失败过的测试数之差落在 [−1, 2]。读取 browser 的 Playwright JSON 后可以看到一次超时后通过的测试，区间缩为 [2, 2]，A 获胜。每次命令单独运行，可重复传入 `--open` 保留已经查过的文件。

接入自己的数据时，填写报告 ID、格式和路径，再按 `inventory` 导出的四列 CSV 填写实际选择。通用 `junit` 仅读取测试身份，所有结局位均未知。只有逐例核实目标为预期通过、普通 XML 的 failure/error 与末次实际尝试一致后，才可为该批数据选用 `junit-terminal`。该格式遇到重试扩展或 properties 时保留未知量。完整的 Maven 原生 Surefire 报告另选 `surefire`。[清单示例](examples/manifest.json)

Playwright 串行分组中，同组测试可能触发重跑。一个预期失败的测试连续两次按预期失败，也可能带 flakyFailure 标记。预期通过的测试先通过再失败，XML 仍可能没有 failure 标记。完整 `playwright` JSON 按每次实际状态与报告声明的预期状态计算差异；选择 `native` 则计失败和超时。若可能遗漏末次尝试，选用 `playwright-partial`，仅使用已观测到的失败来确定曾经失败，末次结局仍未知。跳过、中断和缺失身份均保留相应未知量。重复身份会报错。

CI 生产端可用 `metadata manifest.json --kind presence`、`count` 或 `indices` 将恢复信息输出为 JSON。消费端用 `compare ... --metadata 文件路径` 重用该信息。索引绑定原始文件摘要，仅覆盖末次已知通过的行。旧版本侧车需要从原始报告按 `retry-audit/2` 重新生成。下一个文件按可能缩小的区间宽度除以成本排序。

在 20 个 cBioPortal 作业的 7,397 个实例中，逐例核实了 6,422 个预期通过实例的 XML 末态，其余 975 行被跳过。两份清单各选 1,860 个实例。通用 `junit` 的判定区间为 [−342, 342]。使用核实后的 `junit-terminal` 得到 [−341, 342]，数量字段缩到 [−10, 20]，位置字段给出 [3, 12]，可断定 A 胜。打开全部 JSON 也得到 [3, 12]，其中 989 行的历史结局仍未知。[完整输入约定、成本和复现命令](README.md)
