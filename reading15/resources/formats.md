# 数据格式（KG 1.0）

所有文件均为 UTF-8 JSON。

`documents.json`：

```json
{"schema_version":"documents-1.0","sources":[{"source_id":"paper-a","title":"…","identifiers":{},"locator_note":"JATS paragraph IDs","paragraphs":[{"paragraph_id":"p1","section":"Results","text":"连续原文"}]}]}
```

`graph.json` 顶层必需 `schema_version`、`sources`、`nodes`、`edges`；推荐再含 `alignment_decisions`、`open_items`、`change_records`。`sources` 至少含 `source_id` 和 `title`。

证据对象：`{"source_id":"paper-a","paragraph_id":"p1","quote":"逐字短引","stance":"author_result"}`。`stance` 可取 `author_result`、`author_interpretation`、`background`、`cited_work`、`hypothesis`、`unknown`。

节点：`id`、`type`、`label`、`mentions`、`evidence`、`certainty`。mention 推荐含 `text`、`source_id`、`paragraph_id`。类型可扩展，但应稳定且有意义。

边：`id`、`source`、`target`、`relation`、`direction:"source_to_target"`、`conditions`（对象，未知可为空）、`assertion_scope`、`evidence`、`certainty`。不能用边 ID 或 relation 名暗示相反方向。

对齐决定：`id`、`candidates`、`decision`（`merge|keep_separate|pending`）、`reason`、`evidence`。待确认项：`id`、`question`、`reason`、`related_ids`、`needed_evidence`。

`graph.jsonl` 首行是 `meta`，随后逐行保存 source/node/edge/alignment/open_item/change_record；导入可无损恢复规范 JSON。
