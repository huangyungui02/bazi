---
name: bazi
description: 当用户想算八字、排生辰命盘、看五行喜忌与格局，或是在没有明确提“八字”的情况下追问自己及亲友的流年、流月、流日运势和择期方向时使用；也适用于查看、补充或修改已保存的命盘档案。
---

# 八字排盘

## 核心流程

### 1. 读取记忆与定位档案

- 从当前 Skill 目录运行 `python3 scripts/archive_dir.py` 获取数据根目录的绝对路径（需 Python 3.9+，Windows 可用 `python` 或 `py -3`）。
- 优先检查并读取 `<数据根目录>/memory.md`（若存在），获取用户的默认本人档案、人物关系与当前有效记忆；读取时按 [memory-format.md](references/memory-format.md) 顺带清理过期条目。
- 根据用户报出的称呼或关系定位 `<数据根目录>/archives/<称呼>.md`（未命中时顺带检查旧版路径 `<数据根目录>/<称呼>.md`，排除 `memory.md`）。若用户忘记档案名或想查看列表，列出 `archives/` 下的 `.md` 文件名供其选择。

### 2. 判断是否需要排盘

- **已有排盘**（命中已有档案，或用户已直接提供四柱命盘）：直接复用已有盘面与核心摘要进入下一步，**无需重新问询生辰、无需重跑排盘脚本，也无需套用完整排盘输出模板**（除非用户明确要求重新查看完整排盘）。
- **需要排盘**（新命主，或用户明确要求补充/修改出生信息重排）：读取 [charting-guide.md](references/charting-guide.md)，依次补齐缺失信息、联网查询出生地经度与时区，并运行 `scripts/chart.py` 生成命盘。修正重排时以原档案 Frontmatter 参数为基础。

### 3. 命理与岁运分析

- 需要解读原局五行、强弱、格局、喜用神或专项问题时，按需读取 [analysis-reference.md](references/analysis-reference.md)。
- 涉及流年、流月、流日或交节推算时，必须运行 `scripts/transit.py` 获取精确干支与交节时刻，不得凭记忆推算。

### 4. 输出、存档与记忆维护

- **组织回复**：仅在需要排盘（首次排盘、修正重排，或用户明确要求输出完整排盘）时，读取并遵循 [output-format.md](references/output-format.md)；已有排盘时直接围绕用户问题作答。
- **保存排盘档案**：新排盘或重排完成后，若用户未拒绝存档，读取并遵循 [chart-storage-format.md](references/chart-storage-format.md) 将静态盘面与核心摘要写入 `<数据根目录>/archives/<称呼>.md`，并在回复末尾简短告知。
- **维护用户记忆**：对话中出现新的明确事实、关系变动或用户要求遗忘时，读取并遵循 [memory-format.md](references/memory-format.md) 更新 `<数据根目录>/memory.md`（只记客观事实，严禁将命理推断当作事实写入）。

---

## 资源索引

### 参考文档（按需读取，各模块相互独立）

| 文件 | 用途 | 读取时机 |
|---|---|---|
| [references/charting-guide.md](references/charting-guide.md) | 问询规范、经度与时区查询、`chart.py` 参数与排盘口径 | 需要新排盘或修正重排时 |
| [references/analysis-reference.md](references/analysis-reference.md) | 五行、藏干、十神、干支关系、月令、十二长生、旺衰与取格规范 | 解读原局命理或专项分析时 |
| [references/output-format.md](references/output-format.md) | 完整排盘与命局分析的回复结构模板 | 首次排盘、修正重排或用户要求输出完整排盘时 |
| [references/chart-storage-format.md](references/chart-storage-format.md) | 静态排盘档案的文件名安全、重名处理与存储模板 | 保存或更新 `archives/<称呼>.md` 时 |
| [references/memory-format.md](references/memory-format.md) | 长/中/短期分层记忆模板、记录原则与主动遗忘规则 | 创建、更新或清理 `memory.md` 时 |

### 脚本工具（路径相对于当前 Skill 目录）

- **`scripts/archive_dir.py`**：输出本地数据根目录的绝对路径。
- **`scripts/chart.py`**：离线排盘脚本，参数与用法见 [charting-guide.md](references/charting-guide.md)。
- **`scripts/transit.py`**：查询 1900–2099 年精确流年、流月、流日干支与交节时刻（UTC+8，亦提供同名 Python 函数 `get_years`、`get_months`、`get_days`、`get_day_detail`）：

```sh
python3 scripts/transit.py years --start-year 2026 --end-year 2030
python3 scripts/transit.py months --year 2026
python3 scripts/transit.py days --year 2026 --month 5
python3 scripts/transit.py day --year 2026 --month 5 --day 5
```

- `years`：返回区间内每个流年的干支及立春起止时刻。
- `months`：按干支年返回全部 12 个节气月（立春寅月至次年小寒丑月）的干支及精确起止时刻。
- `days`：返回指定公历月每一天的日柱干支与农历日期，并标出当月交节日。
- `day`：返回指定公历日的流年、流月与流日干支；遇交节日同时返回交节前后的流年与流月干支。
