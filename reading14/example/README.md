# 20 条合成演示

所有内容由 `generate.py` 确定性生成，完全虚构、非生物、不是论文、正式案例、官方题目答案或基准。`source.txt` 是 UTF-8 多语言源文；`nanopublications.json` 有 20 条匹配的原子观察并全部标记 `synthetic:true`。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 generate.py
PYTHONDONTWRITEBYTECODE=1 python3 ../validator.py --case case.json --result result.json --nano nanopublications.json --source-root . --trig-out out.trig
```
