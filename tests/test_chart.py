import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path

from skills.bazi.scripts.chart import (
    BirthTime,
    analyze_branch_relations,
    analyze_stem_relations,
    cast,
    twelve_stage,
)


class ApparentSolarTimeTest(unittest.TestCase):
    def test_kunming_hour_shorthand_means_the_start_of_the_hour(self):
        shorthand = cast("solar", "2002-11-04", "11", "Asia/Shanghai", longitude=102.7, gender="male")
        minute = cast("solar", "2002-11-04", "11:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(shorthand, minute)
        self.assertEqual(shorthand["钟表时间"], "11:00")
        self.assertEqual(shorthand["性别"], "男")
        self.assertEqual(shorthand["四柱"], {
            "年柱": "壬午", "月柱": "庚戌", "日柱": "丙子", "时柱": "癸巳",
        })

    def test_range_omits_hour_pillar_when_it_changes(self):
        result = cast("solar", "2002-11-04", "11:00-13:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["钟表时间"], "11:00-13:00")
        self.assertEqual(result["四柱"], {"年柱": "壬午", "月柱": "庚戌", "日柱": "丙子"})

    def test_range_reports_hour_pillar_when_it_is_constant(self):
        result = cast("solar", "2002-11-04", "11:00-11:30", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["四柱"]["时柱"], "癸巳")

    def test_range_weights_each_solar_date_by_duration(self):
        cases = (("00:30-01:10", "乙亥"), ("00:30-01:30", "丙子"), ("23:30-01:00", "丙子"))
        for clocks, day_pillar in cases:
            with self.subTest(clocks=clocks):
                result = cast("solar", "2002-11-04", clocks, "Asia/Shanghai", longitude=102.7, gender="male")
                self.assertEqual(result["四柱"]["日柱"], day_pillar)
                self.assertEqual(result["日主"], day_pillar[0])
                self.assertNotIn("时柱", result["四柱"])

    def test_birth_time_rejects_seconds(self):
        with self.assertRaisesRegex(ValueError, "HH 或 HH:MM"):
            cast("solar", "2002-11-04", "11:00:00", "Asia/Shanghai", longitude=102.7, gender="male")

    def test_day_pillar_changes_at_solar_midnight(self):
        before = cast("solar", "2002-11-04", "00:30", "Asia/Shanghai", longitude=102.7, gender="male")
        after = cast("solar", "2002-11-04", "01:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(before["公历日期"], "2002-11-04")
        self.assertEqual((before["四柱"]["日柱"], before["四柱"]["时柱"]), ("乙亥", "丙子"))
        self.assertEqual((after["四柱"]["日柱"], after["四柱"]["时柱"]), ("丙子", "戊子"))

    def test_solar_time_does_not_shift_term_instant(self):
        before = cast("solar", "2024-02-04", "16:27", "Asia/Shanghai", longitude=102.7, gender="male")
        after = cast("solar", "2024-02-04", "16:28", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual((before["四柱"]["年柱"], before["四柱"]["月柱"]), ("癸卯", "乙丑"))
        self.assertEqual((after["四柱"]["年柱"], after["四柱"]["月柱"]), ("甲辰", "丙寅"))

    def test_range_marks_year_and_month_pending_across_a_term(self):
        result = cast("solar", "2024-02-04", "16:27-16:29", "Asia/Shanghai", longitude=102.7, gender="male")
        midpoint = cast("solar", "2024-02-04", "16:28", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertIsNone(result["四柱"]["年柱"])
        self.assertIsNone(result["四柱"]["月柱"])
        self.assertEqual(result["大运"], {**midpoint["大运"], "估算": True})

    def test_named_zone_uses_birth_date_daylight_saving_offset(self):
        cases = (
            ("America/New_York", "2005-07-23", "-0400"),
            ("America/New_York", "2005-12-23", "-0500"),
            ("Asia/Shanghai", "1986-07-01", "+0900"),
            ("Asia/Shanghai", "1991-07-01", "+0900"),
            ("Asia/Shanghai", "1991-12-01", "+0800"),
        )
        for zone, date, offset in cases:
            with self.subTest(zone=zone, date=date):
                instant = datetime.fromisoformat(date).replace(tzinfo=BirthTime.load_timezone(zone))
                self.assertEqual(instant.strftime("%z"), offset)

    def test_timezone_rejects_numeric_offsets(self):
        with self.assertRaisesRegex(ValueError, "时区须为 IANA 名称"):
            cast("solar", "2002-11-04", "11:00", "+08:00", longitude=102.7, gender="male")

    def test_repeated_clock_time_uses_first_occurrence(self):
        local = cast("solar", "2024-11-03", "01:30", "America/New_York", longitude=-73.9692, gender="male")
        utc = cast("solar", "2024-11-03", "05:30", "Etc/UTC", longitude=-73.9692, gender="male")

        self.assertEqual(local["真太阳时范围"], utc["真太阳时范围"])
        self.assertEqual(local["四柱"], utc["四柱"])

    def test_range_skips_nonexistent_clocks_at_spring_transition(self):
        local = cast("solar", "2024-03-10", "01:59-03:01", "America/New_York", longitude=-73.9692, gender="male")
        utc = cast("solar", "2024-03-10", "06:59-07:01", "Etc/UTC", longitude=-73.9692, gender="male")

        self.assertEqual(local["真太阳时范围"], utc["真太阳时范围"])
        self.assertEqual(local["四柱"], utc["四柱"])

    def test_cli_requires_longitude_time_and_gender(self):
        script = Path(__file__).resolve().parents[1] / "skills" / "bazi" / "scripts" / "chart.py"
        result = subprocess.run(
            [sys.executable, str(script), "--calendar", "solar", "--date", "2002-11-04", "--timezone=Asia/Shanghai"],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("--time, --longitude, --gender", result.stderr)


class MajorFortunesTest(unittest.TestCase):
    def test_yang_year_fortunes_follow_gender_and_month_pillar(self):
        args = ("solar", "2002-11-04", "11", "Asia/Shanghai")
        forward = cast(*args, longitude=102.7, gender="male")["大运"]
        backward = cast(*args, longitude=102.7, gender="female")["大运"]

        self.assertEqual(forward["排法"], "顺排")
        self.assertFalse(forward["估算"])
        self.assertEqual([cycle["干支"] for cycle in forward["运程"]], [
            "辛亥", "壬子", "癸丑", "甲寅", "乙卯", "丙辰", "丁巳", "戊午", "己未", "庚申",
        ])
        self.assertEqual(forward["运程"][0], {"干支": "辛亥", "起运年份": 2003, "止运年份": 2013})
        self.assertEqual(forward["运程"][1], {"干支": "壬子", "起运年份": 2013, "止运年份": 2023})
        self.assertEqual(backward["排法"], "逆排")
        self.assertEqual(backward["运程"][0], {"干支": "己酉", "起运年份": 2011, "止运年份": 2021})

    def test_estimated_fortunes_use_midpoint_and_roll_over_calendar_year(self):
        result = cast("solar", "2002-11-04", "08:00-12:00", "Asia/Shanghai", longitude=102.7, gender="male")
        midpoint = cast("solar", "2002-11-04", "10:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["大运"], {**midpoint["大运"], "估算": True})
        self.assertEqual(result["大运"]["运程"][0], {"干支": "辛亥", "起运年份": 2004, "止运年份": 2014})

    def test_yin_year_reverses_direction(self):
        args = ("solar", "2023-11-04", "11", "Asia/Shanghai")
        self.assertEqual(cast(*args, longitude=102.7, gender="male")["大运"]["排法"], "逆排")
        self.assertEqual(cast(*args, longitude=102.7, gender="female")["大运"]["排法"], "顺排")


class BranchRelationsTest(unittest.TestCase):
    def test_detects_liu_he_liu_chong_liu_hai_and_liu_po(self):
        relations = analyze_branch_relations({
            "年柱": "甲子", "月柱": "乙丑", "日柱": "丙午", "时柱": "丁酉",
        })
        self.assertEqual(relations["六合"], [{"柱位": ["年柱", "月柱"], "关系": "子丑合"}])
        self.assertEqual(relations["六冲"], [{"柱位": ["年柱", "日柱"], "关系": "子午冲"}])
        self.assertEqual(relations["六害"], [{"柱位": ["月柱", "日柱"], "关系": "丑午害"}])
        self.assertEqual(relations["六破"], [{"柱位": ["年柱", "时柱"], "关系": "子酉破"}])

    def test_detects_san_he_ban_he_gong_he_and_san_hui(self):
        full = analyze_branch_relations({
            "年柱": "甲申", "月柱": "丙子", "日柱": "戊辰", "时柱": "庚午",
        })
        self.assertEqual(full["三合"], [
            {"柱位": ["年柱", "月柱", "日柱"], "关系": "申子辰三合"},
        ])

        ban_and_gong = analyze_branch_relations({
            "年柱": "甲寅", "月柱": "丙戌", "日柱": "戊亥", "时柱": "庚卯",
        })
        self.assertEqual(ban_and_gong["三合"], [
            {"柱位": ["日柱", "时柱"], "关系": "亥卯半合"},
            {"柱位": ["年柱", "月柱"], "关系": "寅戌拱合"},
        ])

        hui = analyze_branch_relations({
            "年柱": "甲寅", "月柱": "丙卯", "日柱": "戊辰", "时柱": "庚午",
        })
        self.assertEqual(hui["三会"], [
            {"柱位": ["年柱", "月柱", "日柱"], "关系": "寅卯辰三会"},
        ])

    def test_detects_xing_types(self):
        three_xing = analyze_branch_relations({
            "年柱": "甲寅", "月柱": "丙巳", "日柱": "戊申", "时柱": "庚子",
        })
        self.assertEqual(three_xing["相刑"], [
            {"柱位": ["年柱", "月柱", "日柱"], "关系": "寅巳申三刑"},
        ])

        other_xing = analyze_branch_relations({
            "年柱": "甲子", "月柱": "丁卯", "日柱": "戊辰", "时柱": "丙辰",
        })
        self.assertEqual(other_xing["相刑"], [
            {"柱位": ["年柱", "月柱"], "关系": "子卯刑"},
            {"柱位": ["日柱", "时柱"], "关系": "辰辰自刑"},
        ])

    def test_detects_stem_wu_he_and_si_chong(self):
        self.assertEqual(
            analyze_stem_relations({
                "年柱": "甲子", "月柱": "己巳", "日柱": "丙午", "时柱": "辛卯",
            }),
            {
                "五合": [
                    {"柱位": ["年柱", "月柱"], "关系": "甲己合"},
                    {"柱位": ["日柱", "时柱"], "关系": "丙辛合"},
                ],
                "四冲": [],
            },
        )
        self.assertEqual(
            analyze_stem_relations({
                "年柱": "甲子", "月柱": "庚午", "日柱": "丁卯", "时柱": "癸酉",
            }),
            {
                "五合": [],
                "四冲": [
                    {"柱位": ["年柱", "月柱"], "关系": "甲庚冲"},
                    {"柱位": ["日柱", "时柱"], "关系": "丁癸冲"},
                ],
            },
        )

    def test_cast_includes_relations_in_chart_details(self):
        result = cast("solar", "2002-11-04", "11:00", "Asia/Shanghai", longitude=102.7, gender="male")
        stem_relations = result["命盘详情"]["天干关系"]
        branch_relations = result["命盘详情"]["地支关系"]
        # 壬午 庚戌 丙子 癸巳 -> 天干壬丙冲；地支午戌半合、午子冲
        self.assertEqual(stem_relations, {
            "五合": [],
            "四冲": [{"柱位": ["年柱", "日柱"], "关系": "壬丙冲"}],
        })
        self.assertEqual(branch_relations["三合"], [{"柱位": ["年柱", "月柱"], "关系": "午戌半合"}])
        self.assertEqual(branch_relations["六冲"], [{"柱位": ["年柱", "日柱"], "关系": "午子冲"}])


class TwelveStagesTest(unittest.TestCase):
    def test_twelve_stage_yang_forward_and_yin_backward(self):
        cases = (
            ("甲", "亥", "长生"),
            ("甲", "卯", "帝旺"),
            ("乙", "午", "长生"),
            ("乙", "卯", "临官"),
            ("丙", "寅", "长生"),
            ("丙", "午", "帝旺"),
            ("丙", "子", "胎"),
            ("丁", "酉", "长生"),
            ("丁", "巳", "帝旺"),
            ("戊", "寅", "长生"),
            ("己", "酉", "长生"),
            ("庚", "巳", "长生"),
            ("庚", "戌", "衰"),
            ("辛", "子", "长生"),
            ("壬", "申", "长生"),
            ("壬", "午", "胎"),
            ("癸", "卯", "长生"),
            ("癸", "巳", "胎"),
        )
        for stem, branch, expected in cases:
            with self.subTest(stem=stem, branch=branch):
                self.assertEqual(twelve_stage(stem, branch), expected)

    def test_cast_includes_di_shi_and_zi_zuo(self):
        result = cast("solar", "2002-11-04", "11:00", "Asia/Shanghai", longitude=102.7, gender="male")
        pillars = result["命盘详情"]["各柱"]
        # 壬午 庚戌 丙子 癸巳
        expected = {
            "年柱": ("帝旺", "胎"),
            "月柱": ("墓", "衰"),
            "日柱": ("胎", "胎"),
            "时柱": ("临官", "胎"),
        }
        for pos, (exp_di_shi, exp_zi_zuo) in expected.items():
            with self.subTest(position=pos):
                self.assertEqual(pillars[pos]["地势"], exp_di_shi)
                self.assertEqual(pillars[pos]["自坐"], exp_zi_zuo)
