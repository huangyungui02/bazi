import json
import subprocess
import sys
import unittest
from pathlib import Path

from skills.bazi.scripts.transit import get_day_detail, get_days, get_months, get_years


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "bazi" / "scripts" / "transit.py"


class TransitQueryTest(unittest.TestCase):
    def test_get_years_returns_pillars_and_exact_lichun_boundaries(self):
        result = get_years(2024, 2026)

        self.assertEqual(result["时区"], "UTC+8")
        self.assertEqual([item["年份"] for item in result["流年"]], [2024, 2025, 2026])
        self.assertEqual([item["干支"] for item in result["流年"]], ["甲辰", "乙巳", "丙午"])
        self.assertEqual(result["流年"][0]["起始节气"], "立春")
        self.assertEqual(result["流年"][0]["结束时间"], result["流年"][1]["开始时间"])
        self.assertEqual(result["流年"][1]["结束时间"], result["流年"][2]["开始时间"])

    def test_get_years_supports_boundary_years_and_rejects_invalid_range(self):
        first = get_years(1900, 1900)
        last = get_years(2099, 2099)
        self.assertEqual(first["流年"][0]["干支"], "庚子")
        self.assertEqual(last["流年"][0]["干支"], "己未")

        with self.assertRaisesRegex(ValueError, "起始年份不能大于结束年份"):
            get_years(2026, 2025)
        with self.assertRaisesRegex(ValueError, "1900–2099"):
            get_years(1899, 1900)
        with self.assertRaisesRegex(ValueError, "1900–2099"):
            get_years(2099, 2100)

    def test_get_months_returns_12_contiguous_solar_term_months(self):
        result = get_months(2024)
        months = result["流月"]

        self.assertEqual(result["年柱"], "甲辰")
        self.assertEqual(len(months), 12)
        self.assertEqual(months[0]["干支"], "丙寅")
        self.assertEqual(months[0]["起始节气"], "立春")
        self.assertEqual(months[-1]["干支"], "丁丑")
        self.assertEqual(months[-1]["起始节气"], "小寒")

        for current, following in zip(months, months[1:]):
            self.assertEqual(current["结束时间"], following["开始时间"])

        year_info = get_years(2024, 2024)["流年"][0]
        self.assertEqual(months[0]["开始时间"], year_info["开始时间"])
        self.assertEqual(months[-1]["结束时间"], year_info["结束时间"])

    def test_get_days_covers_leap_february_and_marks_solar_term_day(self):
        result = get_days(2024, 2)

        self.assertEqual(len(result["流日"]), 29)
        self.assertEqual(result["交节"]["节气"], "立春")
        term_days = [item for item in result["流日"] if "交节" in item]
        self.assertEqual(len(term_days), 1)
        self.assertEqual(term_days[0]["公历日期"], "2024-02-04")
        self.assertEqual(term_days[0]["交节"], result["交节"])

        nov_2002 = get_days(2002, 11)
        self.assertEqual(nov_2002["流日"][3]["公历日期"], "2002-11-04")
        self.assertEqual(nov_2002["流日"][3]["日柱"], "丙子")

    def test_get_day_detail_normal_day_and_january_before_lichun(self):
        normal = get_day_detail(2002, 11, 4)
        self.assertFalse(normal["是否交节日"])
        self.assertEqual(normal["年柱"], "壬午")
        self.assertEqual(normal["月柱"], "庚戌")
        self.assertEqual(normal["日柱"], "丙子")

        before_lichun = get_day_detail(2024, 1, 20)
        self.assertFalse(before_lichun["是否交节日"])
        self.assertEqual(before_lichun["年柱"], "癸卯")
        self.assertEqual(before_lichun["月柱"], "乙丑")

    def test_get_day_detail_on_solar_term_day(self):
        detail = get_day_detail(2024, 2, 4)
        self.assertTrue(detail["是否交节日"])
        self.assertEqual(detail["交节"]["节气"], "立春")
        self.assertEqual(detail["交节前"], {
            "年柱": "癸卯",
            "月柱": "乙丑",
        })
        self.assertEqual(detail["交节后"], {
            "年柱": "甲辰",
            "月柱": "丙寅",
        })

    def test_cli_subcommands(self):
        commands = (
            ["years", "--start-year", "2026", "--end-year", "2026"],
            ["months", "--year", "2026"],
            ["days", "--year", "2026", "--month", "2"],
            ["day", "--year", "2026", "--month", "2", "--day", "4"],
        )
        for args in commands:
            with self.subTest(args=args):
                proc = subprocess.run(
                    [sys.executable, str(SCRIPT), *args],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["时区"], "UTC+8")


if __name__ == "__main__":
    unittest.main()
