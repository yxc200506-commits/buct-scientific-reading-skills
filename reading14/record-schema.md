# 记录规范 2.0

权威交换形式是 UTF-8 JSON 对象 `{"nanopublications":[...]}`。空数组合法但只能表示“没有记录”，校验器会明确警告它不能证明覆盖率。

每条记录包含：

- `id`：下述稳定 ID；`synthetic`：JSON 布尔值，合成材料必须为 `true`。
- `assertion`：非空 `subject/relation/object`，字符串数组 `scope`，以及 `kind`：`observation`、`author_interpretation` 或 `cross_source_conflict`。一条记录只放一个关系。
- `evidence`：至少一项。每项含 `source_id`、连续逐字 `quote`、`locator` 和 `support_direction`。定位含相对 `file`，并且恰含一个从 1 开始的 `page`、`paragraph` 或 `line`。文本的 paragraph 由空行分隔，page 由换页符 U+000C 分隔。
- `source`：输入论文/材料的书目信息 `title/authors/year/version/identifiers`。未知标题或版本可明确写 `unknown`，年份可为 `null`，不得猜测。
- `nanopub_publication`：本纳米出版物的创建信息 `created_at/created_by/version`；不得拿输入论文作者、年份冒充创建者和创建时间。
- `uncertainty`：`level` (`low/medium/high`) 与至少一个具体 `reasons`。
- 冲突记录另有 `conflict.linked_observations`：至少两个不同、确实存在且 `kind=observation` 的记录 ID；冲突自身还必须含至少两个不同 `source_id` 的逐字证据。保留双方，不强行裁决。

## 无歧义稳定 ID

按此顺序建立 JSON 数组：

```text
[subject, relation, object, scope, kind,
 [[source_id, quote, locator, support_direction], ...],
 linked_observations-or-empty-array]
```

用 UTF-8、`ensure_ascii=false`、无多余空白（JSON 分隔符 `,` 和 `:`）序列化，求 SHA-256，前缀为 `nano:sha256:`。数组、对象及 JSON 字符串边界消除了旧式分隔符拼接的碰撞歧义；证据和冲突链接顺序有意义，生成者必须保持确定顺序。

## 回源与哈希

`--source-root DIR` 将相对文件限制在该目录内，读取真实 UTF-8 字节。它验证引文恰在声称段落/行/页内；若只出现在相邻片段，会单独报错。`source_id` 形如 `source:sha256:<64 hex>` 时必须等于完整文件字节哈希。PDF 二进制不由此标准库工具解析：执行 Agent 应先按页生成可复核 UTF-8 文本旁车，或诚实标为部分完成，不能声称已自动核验。

## TriG

`--trig-out FILE` 机械导出 RDF 1.1 TriG。每条 nanopub 有四个命名图：`#head`、`#assertion`、`#provenance`、`#pubinfo`。head 使用 `np:Nanopublication`、`np:hasAssertion`、`np:hasProvenance`、`np:hasPublicationInfo`（`http://www.nanopub.org/nschema#`）。provenance 使用 PROV-O；pubinfo 同时保留 nanopub 创建信息与独立的输入材料书目信息。JSON 仍是无损权威记录，TriG 不增添科学事实。

assertion 图不把科研关系导出成无条件裸三元组，而以 `han:mainStatement` 指向 `rdf:Statement`；其 `rdf:subject`、`rdf:predicate`、`rdf:object` 可独立查询。`han:assertionKind`、有顺序的 `han:hasScope` 节点、不确定性及 `han:conflictsWith` 与该 assertion 同图，因此相同关系在不同条件或认识论角色下不会坍缩。provenance 图逐项保留证据顺序、`han:supportDirection`、逐字引文、结构化文件/页/段/行定位，并用 `prov:hadPrimarySource` 绑定由 `source_id` 稳定得到的来源实体。pubinfo 图保留 `synthetic`、创建信息和输入材料的标题、作者顺序、年份、版本、标识符。`han:` 为本工具的 `urn:han:vocab:` 扩展词表。

RDF reification 只描述“记录声称了这个关系”，不蕴含该关系本身为真；尤其 `author_interpretation` 不会被提升成直接观察事实。RDF 消费者应从 assertion 图的 statement、kind 和 scope 联合读取，证据立场则从对应 provenance 图读取。数组顺序通过显式整数索引保留；JSON 仍是稳定 ID 与交换的权威形式。
