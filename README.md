# 八字排盘 Skill

根据出生日期、时间、地点和性别排四柱及大运。排盘后给出藏干、十神、五行旺衰、日主强弱和格局分析。排盘脚本需要 Python 3.9 或更新版本，无需安装第三方包。 [使用说明](SKILL.md)

## 数据来源

- `assets/calendar.json` 的交节时刻（UTC+8）和农历月初日期生成自 `lunar-python 1.4.8`。数据覆盖 1899–2100 年，支持 1900–2099 年的公历和农历输入。 [lunar-python 1.4.8](https://pypi.org/project/lunar-python/1.4.8/) · [上游 MIT 许可](https://github.com/6tail/lunar-python/blob/master/LICENSE)
- `assets/iana-tzdata.zip` 收录 IANA 时区数据库 2026f 的 TZif 文件，取自 Python `tzdata 2026.6`。 [IANA tzdb 2026f](https://data.iana.org/time-zones/releases/tzdata2026f.tar.gz) · [tzdata 2026.6](https://pypi.org/project/tzdata/2026.6/) · [IANA 数据许可](https://data.iana.org/time-zones/tzdb/LICENSE)
