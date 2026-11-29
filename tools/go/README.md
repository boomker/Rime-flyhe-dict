# flypy-dict-check（Go 词库 QA 工具）

移植自 wusong 仓库（boomker/rime-ice fork）`others/script` @ 927e1cf，适配
flyhe-fast 的词库布局与小鹤双拼编码。上游原工具见
<https://github.com/boomker/rime-ice/tree/main/others/script>。

## 功能

| 子命令 | 说明 | 是否改写词库 |
|---|---|---|
| `make check`（默认） | 只读检查：列数/权重格式/空格/非小写码/非汉字词/字数≠音节数/错别字/字级编码校验/同义多音字双读 | 否 |
| `make sort`（`go run . sort`） | 排序去重：编码升序 → 权重降序 → 词序；ext 与 base 跨库去重；改写后 version 行更新为当天 | **是**（人工确认，`--auto_confirm` 跳过） |

检查范围：`flypy_base` + `flypy_ext1-5` + `flypy_zhwiki/sghot/stock`。
排序范围：`flypy_base` + `flypy_ext1-5`（zhwiki/sghot/stock 由各自生成管线维护顺序，不在此排序）。

## 与上游的差异（代码内均以 `[flypy]` 注释标记）

1. **双模式**：存在 `cn_dicts/8105.dict.yaml` 时按 rime-ice 全拼模式工作（路径、
   `# +_+` 标记、注音流程与上游一致）；否则按 flyhe-fast 模式（根目录
   `flypy_*.dict.yaml`，yaml 头 `...` 行作为词条起点）。
2. **字级编码校验**：上游用 8105 字表 + `汉字拼音映射.txt`（全拼）；flypy 模式改用
   `rime/汉字小鹤映射.txt` —— 由 `tools/python/gen_flypy_hanzi_map.py` 扫描全量词库
   按 字↔音节 位次对齐生成的静态快照。此后词库中新引入的错码会被检出。
3. **两字词规则关闭**：上游约定两字词只进 base；flyhe-fast 的 ext5/zhwiki/sghot
   本就含大量两字词，该检查仅全拼模式启用。
4. **默认不排序**：上游默认流程先检查后排序；本移植默认只检查，排序必须显式
   `make sort`。`flypy_base` 等词库经过人工裁决（如 口角/回调 双读行），排序键为
   编码序，与现行的整行字节序不同，执行前请知悉。
5. **未移植**：`lint/`（针对 rime-ice 的 lua/yaml lint，本仓库无 lua/）、`smoke/`
   （依赖 rime CLI 部署器的 CI 套件）。

## 重新生成字级映射

词库发生批量增删后运行：

```bash
python3 tools/python/gen_flypy_hanzi_map.py
```
