---
name: han-nano-evidence
description: 离线读取任意语言科研材料，把最小可判真关系绑定实际逐字引文与稳定来源，检查跨来源冲突并导出可互操作的四图 Nanopublication TriG；适合论文问答、证据核验和结构化交付。
---

# 汉证微刊

## 不可越过的边界

只读取本案例提供的 `/input/case.json`、`/input/task.md` 和实际材料；不联网，不靠文件名、领域标签或常识补事实，不寻找或使用预制案例答案。科学材料可以是任何语言：`quote` 必须逐字保留原语言，面向用户的回答、术语说明与不确定性解释使用中文。输出首先精确服从运行时 `output_contract`。

## 执行流程

1. 在 `/app/work` 工作。读取实际 `case_id`、任务、契约和材料，立即在 `/app/output/result.json` 保存含 `case_id` 的契约骨架。逐项记录输入文件和版本；不得猜作者、年份、DOI 或软件状态。
2. 只围绕任务阅读。PDF 优先提取逐页文本并保留 PDF 页索引/印刷页码映射；扫描件才使用可用 OCR。无可靠文本层、跨图表或 OCR 可疑时返回部分完成，并指出人工接管页，不生成肯定引文。
3. 把候选结论拆成一个主体—关系—客体。不同谓词、对象、条件、来源分别拆开；样本、时间、剂量、统计量、装置条件写入 `scope`。分别标为直接报告的 `observation`、作者推断的 `author_interpretation` 或来源间不一致的 `cross_source_conflict`。原文没明确因果或设计不足时，不升级成因果。
4. 复制连续、最小充分、完全逐字的原文到 `quote`，不翻译、不润色、不用省略号拼接。定位到相对文件及恰好一个 1-based `page`、`paragraph` 或 `line`。若需机器回源，为每页/段生成 UTF-8 文本旁车；旁车必须来自实际材料并保留页映射。
5. 每个普通记录至少一项证据。若材料给出可靠 DOI 等，作为 `source_id`；否则对实际定位文件字节计算 `source:sha256:<hex>`。输入材料的 `source` 书目信息与本记录的 `nanopub_publication` 创建时间/创建者/版本严格分开。
6. 遇到来源冲突，先各建一条保留原文和方向的 `observation`；再建冲突记录。冲突记录的 `conflict.linked_observations` 至少链接两个不同主观察 ID，自身 `evidence` 至少含两个不同来源的原文。并列双方、说明可比条件与差异，不在材料不能裁决时强判胜负。
7. 按 `record-schema.md` 的规范 JSON 数组计算稳定 ID，绝不使用带分隔符的字符串拼接。相同 ID 不得重复；相同断言若来源/条件不同保留不同记录并说明关系。
8. 将答案、证据、来源、状态、不确定性和变更映射回原 `output_contract`。不得改字段名、类型、嵌套或枚举。契约允许附加时可嵌入记录；否则完整记录写 `/app/output/nanopublications.json`，仅在契约已有说明/附件字段中引用。未知 JSON Schema 约束不声称已验证。
9. 状态使用契约允许的成功、部分完成、无法判断或拒答等值。材料缺失、定位失败、证据冲突、空语料分别说明；空记录数组不是“成功抽取”。保存真实变更，不编造耗时、分数、请求数或基准。
10. 运行回源校验：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/validator.py \
  --case /input/case.json --result /app/output/result.json \
  --nano /app/output/nanopublications.json --source-root /app/work \
  --trig-out /app/output/nanopublications.trig
```

材料旁车不在 `/app/work` 时，`--source-root` 指向其共同、最小根目录，JSON 中只写该根下相对路径。修复所有错误；对 `source not checked`、未知 schema 关键字等警告，在结果限制中如实披露。若不能制作可靠 UTF-8 旁车，不传 `--source-root` 冒充核验，而是标记部分完成并人工核对原 PDF。

## 记录与 RDF

JSON 字段、规范元组、定位语义见 `record-schema.md`。`validator.py` 只依赖 Python 3 标准库，并机械导出 RDF 1.1 TriG。每条记录恰有 head、assertion、provenance、pubinfo 四个命名图；head 使用 nanopublication vocabulary 的 `np:Nanopublication`、`np:hasAssertion`、`np:hasProvenance`、`np:hasPublicationInfo`。科研关系以带 kind、顺序 scope 和不确定性的 `rdf:Statement` 描述，证据立场、结构化定位和稳定来源实体在 provenance 图中，冲突显式链接主观察。不要把 reified statement 当成已断言的裸事实；查询时必须联合 scope/kind。JSON 是稳定 ID 与交换的无损权威形式，TriG 不添加新科学事实。

## 最终自检

- 每条是否只有一个可独立判断的关系，限定没有丢失？
- 原语言引文是否连续、逐字，且确实位于声称的页/段/行，而非相邻片段？
- 文件哈希、稳定 ID、重复 ID 是否由工具实际检查？
- 冲突是否有至少两份不同证据，并链接至少两个主观察？
- 输入论文书目信息是否与 nanopub 创建信息分开？
- 中文解释是否忠实区分观察、作者解释、未报告和无法判断？
- `result.json` 是否保留全部原始契约字段、类型及 `case_id`？
