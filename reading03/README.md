# 锚定式科研翻译 Skill

本 Skill 将英文或中文科研材料按原文位置切成稳定片段，输出逐段双语对照，并重点核验否定、模态限定、比较符、数量—单位—实验组绑定、标签、公式和引文占位符。它不会预写正式案例答案，也不把“数字集合相同”误当作对应关系正确。

运行时先读取 `/input/case.json`、`task.md` 和其中实际提供的材料，在 `/app/work` 整理片段，最终把保留 `case_id` 与全部 `output_contract` 字段的 `result.json` 写入 `/app/output`。建议同时保存 `bilingual.md`、`glossary.json` 与 `qa.json`。

辅助检查器接收 JSON（格式见 `resources/example.json`）：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 scripts/check_anchors.py check resources/example.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

检查器只做确定性的文本不变量检查，不负责翻译，也不能判断科学结论真伪、复杂指代或 OCR 正确性。扫描模糊、跨栏顺序不明、图片公式/表格不可辨、指代或否定范围存在多解时，应保留已完成片段，状态设为 `partial`，并逐处标记 `[需人工复核：原因]`。

