# 可复现合成示例

`documents.json` 是两篇原创、无害的合成光学短文，每篇含两段连续正文。`graph.json` 是 Agent 实际逐篇阅读后的示意抽取，不是正式案例答案。它刻意包含同缩写 `LC` 的不同实体、只提及而不能建边的薄膜，以及带方向和条件的两条关系。

从 Skill 根目录运行：

```bash
python3 scripts/kg.py validate examples/documents.json examples/graph.json
python3 scripts/kg.py query examples/graph.json --question "电压在什么条件下影响相位延迟？" --entity "phase delay" --relation increases --show-evidence
python3 scripts/kg.py query examples/graph.json --question "哪个样品的反射率较低？" --relation has_lower_metric_than --condition incidence_angle=8° --show-evidence
python3 scripts/kg.py query examples/graph.json --question "抗反射膜是否改变相位延迟？" --entity "antireflection film" --relation increases --show-evidence
python3 scripts/kg.py query examples/graph.json --question "电压指向谁？" --from-id n-applied-voltage --show-evidence
python3 scripts/kg.py query examples/graph.json --question "谁指向相位延迟？" --to-id n-phase-delay --show-evidence
python3 scripts/kg.py query examples/graph.json --question "LC 指向谁？" --from-entity LC --show-evidence
python3 scripts/kg.py query examples/graph.json --question "限定来源后的 LC 指向谁？" --from-entity LC --source-id paper-prism --show-evidence
python3 scripts/kg.py query examples/graph.json --question "相位延迟相关的双向边？" --from-id n-phase-delay --include-reverse --show-evidence
python3 scripts/kg.py export examples/graph.json /tmp/evidence-kg-example.jsonl
python3 scripts/kg.py import /tmp/evidence-kg-example.jsonl /tmp/evidence-kg-reloaded.json
python3 scripts/kg.py validate examples/documents.json /tmp/evidence-kg-reloaded.json
python3 scripts/kg.py query /tmp/evidence-kg-reloaded.json --question "重载后查询同缩写实体" --entity "LC" --show-evidence
```

预期：校验为 `valid`；前两个查询各返回一条有原文证据的边；第三个负例只命中薄膜节点、返回零条边（相关“未测试”保存在 `open_items`，不能误建关系）。两个定向查询分别只返回正确出边和入边；未限定来源的 `LC` 返回 `ambiguous` 及两个候选，限定 `paper-prism` 后只解析为液晶单元；相位延迟没有出边，只有显式 `--include-reverse` 才返回电压到相位延迟的边，且标为 `reverse`。重载后的旧 `--entity LC` 仍按既有非定向子字符串语义命中两个分离节点。

本包制作时实际执行过上述流程；可按这些命令重新生成结果。示例不声称校验器能判断任意科学蕴含。

明显局限：脚本不理解科学语义，也不会从正文自动生成图。Agent 必须独立阅读连续原文、抽取并评审关系；校验器只能保证结构、端点、方向字段和逐字证据回链等确定性约束，不能证明科学解释本身正确。
