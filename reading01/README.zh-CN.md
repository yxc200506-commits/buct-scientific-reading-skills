# 科研 PDF 证据化解析

这是一个离线轻量工作流。它优先用 Poppler 读取原生文字及坐标，按物理页排序并用横向位置恢复分栏；仅对没有可用文字的页面选择性调用 Tesseract。输出保留页码、区块坐标、方法、工具轨迹和不确定性，方便人工回查。

## 使用

```sh
python3 -B scripts/parse_pdf.py \
  --pdf paper.pdf --case-json case.json --task task.md \
  --output result.json --work work --ocr auto
```

不需要 OCR 时省略 `--ocr auto`。脚本不联网、不上传。二进制中间物（渲染页、测试 PDF）应放在 `work` 或 `/tmp`，不要放入提交目录。

主要输出：`document.pages` 是逐页状态与可编辑行块；`elements` 仅把题注、表格、公式标为正则候选，不冒充视觉语义验证；`sources` 是页级证据锚点；`coverage` 分开报告文字坐标覆盖和视觉覆盖。bbox XML 会仅清除 XML 1.0 禁止字符（保留合法补充平面字符）并记录数量和偏移，且不会对 XML 已解码文字再次做 HTML 解码。原生 `bbox` 使用 Poppler 报告的页坐标（左上原点）。OCR 同时保留渲染像素坐标 `ocr_pixel_bbox`；仅在渲染像素宽高与 PDF 页宽高都已取得时，才逐轴缩放为兼容的页坐标 `bbox`。映射条件不足时保留文字、令 `bbox` 为 `null` 并报告 `ocr_geometry_unmapped`。单页坐标损坏或纯文本回退时，`bbox`、文字面积比和几何面积保持 `null`。只有渲染实证为空才标 `blank`；有图片对象证据才标 `image_only`，仅有渲染墨迹则标 `visual_only` 并声明无法识别视觉语义；提取失败且无法渲染时标 `unknown`。任何未识读的 `image_only`/`visual_only` 页都会使整体状态为 `partial`，不会因其他页有原生文字而报告 `success`。

输入 `output_contract` 支持直接字段、JSON Schema `properties/required`、`result_json.required_fields`（字符串或常见字段对象）和 `required_files`。公共字段（包括 `case_id`、`changes`、`document`、`status`、`pages`、`sources`）按原名映射，请求字段也可从顶层读取；核心字段不会被契约覆盖，`result` 不会自递归。类型不符或尚需 Agent 阅读回答的字段为 `null`，并在 `contract_unmet.fields` 精确列出；严重抽取失败仍保持 `unable`。产物中的输入仅保存文件 basename。

自测：

```sh
python3 -B -m unittest discover -s tests -v
```

测试会在临时目录生成原创三页 PDF，检查双栏物理阅读顺序、表格与重复题注、公式特殊字符、空白页/图片页状态及输出契约。解析器不会解释图片内容，也不会补造无法核验的公式。
