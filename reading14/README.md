# 汉证微刊

离线把任何语言科研材料中的原子断言绑定到可回源的原文证据，并导出标准四图 nanopublication TriG。原文始终保留原语言；回答/解释用中文。它不含官方案例答案，也不联网。

完整校验并导出：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 validator.py \
  --case example/case.json --result example/result.json \
  --nano example/nanopublications.json --source-root example \
  --trig-out example/out.trig
```

`--source-root` 会实际解析所声明的 UTF-8 文件及页/段/行，检查逐字引文、相邻片段误定位、声明的文件 SHA-256、稳定 ID、重复 ID 和冲突链接。省略它会逐项警告“未回源”，不会假装验证成功。只校验运行契约或记录也可分别使用 `--case/--result` 或 `--nano`。

20 条合成夹具均为虚构的非生物光学/传感器原子观察，覆盖中、英、法、日、俄文、不同单位与限定；每条 `synthetic:true`，源文与 ID 匹配。确定性重建命令：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 example/generate.py
```

回归测试：

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_validator.py
```

测试实测 16 项（若装有 `rdflib` 则 17 项）：引文漂移、邻段错位、哈希错误、重复 ID、分隔符碰撞、两份相反来源与主观察链接、跨条件作用域/证据立场/解释类型、冲突 RDF 链接、无条件裸事实规避、稳定 ID/字节序列化、空语料、bool/整数、坏嵌套类型、未知 schema 关键字披露；并报告夹具 20 条。这里没有宣称平台分数或真实性能基准。

限制：标准库校验器只回源 UTF-8 文本（换页符分 page）；PDF/OCR 需执行环境先生成逐页文本旁车并保留映射。实现的是常用 JSON Schema 子集；遇到未知关键字会列出 `not enforced` 警告，绝不声称完整约束已验证。TriG 中科研关系采用 `rdf:Statement` 描述而不是无条件裸事实，RDF 读者须联合 kind、scope 与 provenance 解释。TriG 可由任意 RDF 1.1 解析器消费；测试仅在可选 `rdflib` 已安装时额外解析。
