# 八字排盘 Skill

根据出生日期、时间、地点和性别排四柱及大运。排盘后给出藏干、十神、五行旺衰、日主强弱和格局分析。排盘脚本需要 Python 3.9 或更新版本，无需安装第三方包。 [使用说明](skills/bazi/SKILL.md)

## 安装

运行以下命令，将 Skill 安装到 Codex。

```sh
npx skills add huangyungui02/bazi --skill bazi -a codex -g
```

去掉 `-g` 可安装到当前项目。CLI 安装 `skills/bazi/` 中的 Skill 文件。仓库根目录的 README 和测试留在源码仓库中。

## 排盘档案与用户记忆

用户记忆与排盘档案保存在用户本地数据目录，供更新 Skill 后继续查阅。首次写入时会创建目录。

- `<数据根目录>/memory.md`：记录用户的默认昵称、档案人物关系，以及分层的长期/中期/短期记忆（支持过期主动遗忘）。
- `<数据根目录>/archives/<称呼>.md`：保存各命主的静态基础排盘与核心结论。

| 系统 | 默认数据根目录 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\bazi` |
| macOS | `~/Library/Application Support/bazi` |
| Linux | `$XDG_DATA_HOME/bazi`，未设置时为 `~/.local/share/bazi` |

如果旧版曾把档案直接保存在 `data/` 或数据根目录下，可将其中的命主 Markdown 档案移动到新目录的 `archives/` 子目录下。在仓库根目录运行 `python3 skills/bazi/scripts/archive_dir.py` 可查看实际路径。Windows 上也可用 `py -3`。

## 数据来源

- [calendar.json](skills/bazi/assets/calendar.json) 的交节时刻（UTC+8）和农历月初日期生成自 `lunar-python 1.4.8`。数据覆盖 1899–2100 年，支持 1900–2099 年的公历和农历输入。 [lunar-python 1.4.8](https://pypi.org/project/lunar-python/1.4.8/) · [上游 MIT 许可](https://github.com/6tail/lunar-python/blob/master/LICENSE)
- [iana-tzdata.zip](skills/bazi/assets/iana-tzdata.zip) 收录 IANA 时区数据库 2026f 的 TZif 文件，取自 Python `tzdata 2026.6`。 [IANA tzdb 2026f](https://data.iana.org/time-zones/releases/tzdata2026f.tar.gz) · [tzdata 2026.6](https://pypi.org/project/tzdata/2026.6/) · [IANA 数据许可](https://data.iana.org/time-zones/tzdb/LICENSE)
