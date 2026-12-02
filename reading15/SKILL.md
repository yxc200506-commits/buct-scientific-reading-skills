---
name: evidence-literature-graph
description: 逐篇阅读科研材料，构建可查询、可增量更新且逐节点逐关系回链原文的证据知识图谱；适合多论文实体对齐、关系方向/条件核验、冲突与未知项管理。
---

# 证据优先的文献知识图谱

## 何时使用

当任务要求从一篇或多篇科研材料抽取实体与关系、回答跨文献问题、保留原文依据或导出图谱时使用。输入可以是 PDF、JATS/XML、JSON、Markdown 或纯文本。对非论文文体、扫描件、表格/公式密集材料也可使用，但必须由 Agent 先做结构感知阅读；本 Skill 不以关键词规则替代阅读。

本 Skill 不提供领域事实，不包含正式案例答案。事实依据只能来自当前案例实际文件。脚本仅用 Python 3 标准库。

## 运行契约

- 实际输入：`/input/case.json`、`task.md` 和案例列出的材料；先读取任务及 manifest，再读取实际文件，不从文件名或领域标签猜内容。
- 工作目录：`/app/work`；尽早保存中间 `graph.json`。
- 最终目录：`/app/output`；必须生成 `result.json` 和可编辑 `graph.json`，可另导出 `graph.jsonl`。
- `result.json` 必须保留 `case_id` 和 case.json 的全部 `output_contract` 字段；字段含义不明时原样保留并补充，不静默删除。至少包含 `status`、`answer`、`sources`、`uncertainty`、`change_records`、`queries`、`artifacts`。
- 状态只能诚实使用 `success`、`partial`、`cannot_determine`、`refused`。材料缺失、解析失败、未报告、相互冲突分别记录。

## Agent 必须执行的工作流

### 1. 盘点与划分

1. 读取任务问题、输出契约和 manifest；为每个独立论文分配稳定 `source_id`。同篇的 XML/JSON/文本副本不是多篇证据。
2. 核对 DOI、题名、作者、许可证、哈希属于哪篇，禁止把根层元数据套给其他论文。
3. 按原始定位划分可引用段落。优先保留 JATS `paragraph_id`；没有段落 ID 时建立 `p0001` 等，并在 source 的 `locator_note` 说明这是本地段落号，不冒充 PDF 页码。
4. 将逐篇连续正文写入 `documents.json`（格式见 `resources/formats.md`）。引文必须是正文中可逐字匹配的短片段。

### 2. 逐篇全程阅读与语义抽取

这一步必须由 Agent 完成，脚本不会替代：逐篇读完与问题相关的连续章节，区分作者结果、作者解释、他人工作转述、假设和背景。先做篇内抽取，再跨篇对齐。

为真实出现且对问题有用的对象建立节点：研究对象/材料、物理样品或模型实例、方法、任务、指标、条件、观察/结论、研究者等。每个实质节点至少绑定一个 `evidence`；不要把常识补成节点属性。结论节点应写成有范围的陈述，不把整段压成无条件事实。

建立边前逐项审问：原文是否真正断言关系，而非只共同出现？主语和宾语方向是什么？是谁的陈述？适用于什么样品、参数、环境或比较基线？否定、模态和转述是否保留？只有答案充分时建边。提及但不足以断言时写入 `open_items`，不要建边。

每条边包含 `source`、`target`、受控但可扩展的 `relation`、`direction`（固定为 `source_to_target`）、结构化 `conditions`、`assertion_scope`、`evidence` 和 `certainty`。比较/优于关系必须明确指标、基线和条件；缺一项则降级为待确认。

### 3. 跨篇去歧义

为每个 mention 保留原文表述。全称-缩写只在同一来源明确定义时形成 alias 依据；跨篇相同缩写或通用术语只产生候选，不自动合并。区分“概念/方法类型”和“该论文中的具体样品、模型实例、数据集、实验条件”。

在 `alignment_decisions` 中记录每个 `merge`、`keep_separate` 或 `pending`：候选节点、理由及证据。不同全称、类型、上下文或实例范围是不得合并的积极依据。合并后每个 mention 的独立来源证据仍保留。证据不足时 `pending`，不强行统一。

### 4. 校验、查询与交付

在 Skill 根目录执行（安装后通常为 `/skills/weekly-skill`）：

```bash
python3 scripts/kg.py validate /app/work/documents.json /app/work/graph.json
python3 scripts/kg.py query /app/work/graph.json --question "A 指向谁？" --from-id n-a --relation supports --show-evidence
python3 scripts/kg.py query /app/work/graph.json --question "谁指向 A？" --to-id n-a --show-evidence
python3 scripts/kg.py export /app/work/graph.json /app/output/graph.jsonl
python3 scripts/kg.py import /app/output/graph.jsonl /app/work/reloaded.json
python3 scripts/kg.py validate /app/work/documents.json /app/work/reloaded.json
```

至少实际执行 3 个由案例问题驱动的查询，不能只列查询模板。`--entity` 保留旧版“两端任意、子字符串”语义；方向问题使用 `--from-entity`/`--to-entity` 的完整名称或 alias 严格匹配，最稳妥时使用 `--from-id`/`--to-id`。只有问题明确允许反向边时才加 `--include-reverse`；输出的 `match_orientation` 显示该边是否由反向包含得到。相同文本命中多个节点时查询返回 `ambiguous` 和候选，不猜实体；用 `--source-id` 限定来源或稳定节点 ID 消歧。还可用 `--relation`、`--condition KEY=VALUE` 组合筛选；无结果也应记录，并说明是图中无证据，不等同于现实中不存在。把命令的 JSON 输出写入 `result.json.queries`，每条结果携带节点、边和证据。

完成前执行 `resources/checklist.md`。对每个节点和边逐一验证引文能在对应 `source_id + paragraph_id` 原文中精确找到。同一来源的重复 `paragraph_id` 是输入身份冲突，必须修正或标为部分完成；校验器会拒绝，不能让后段静默覆盖旧证据。导出后必须重载并再次校验、查询，确认不是只验证内存对象。

## 增量更新

载入旧图后保留既有 ID；新节点 ID 使用脚本建议的内容稳定 ID 或自行指定稳定 ID。新论文先独立抽取，再作 alignment decision。不得改写旧证据以迎合新论文；冲突应以两条带各自条件和来源的边并存，并在 `open_items`/`change_records` 标记。记录新增、合并、保持分离、冲突和纠错。

## 失败处理与范围

- PDF 无文本层：若运行环境有可用解析器可提取后逐段核对；否则标为 `partial` 并指出需要 OCR/人工接管，禁止臆造。
- 图表、公式、上下标或图像像素不可可靠取得：引用可见内容，缺失数值明确“未报告/无法判断”。
- 元数据冲突：各来源值并列并定位，不擅自裁决。
- 非论文材料：Agent 按其真实结构（条款、网页段落、记录轮次等）建立 locator 并阅读；若无法识别断言者或上下文，仅做节点/提及和待确认项。
- 本流程适合可读取正文、需要证据图谱与实用查询的任务；不提供 OCR、统计复算、外部事实核查或自动领域本体发现。

## 最小示例

`examples/README.md` 从两篇连续合成光学短文开始，演示 Agent 语义抽取、验证、查询、负例及导出重载。它是原创公开示例，不是正式案例产物。
