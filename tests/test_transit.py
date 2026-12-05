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

        self.assertEqual(result["timezone"], "UTC+8")
        self.assertEqual([item["year"] for item in result["years"]], [2024, 2025, 2026])
        self.assertEqual([item["pillar"] for item in result["years"]], ["甲辰", "乙巳", "丙午"])
        self.assertEqual(result["years"][0]["start_term"], "立春")
        self.assertEqual(result["years"][0]["end_time"], result["years"][1]["start_time"])
        self.assertEqual(result["years"][1]["end_time"], result["years"][2]["start_time"])

    def test_get_years_supports_boundary_years_and_rejects_invalid_range(self):
        first = get_years(1900, 1900)
        last = get_years(2099, 2099)
        self.assertEqual(first["years"][0]["pillar"], "庚子")
        self.assertEqual(last["years"][0]["pillar"], "己未")

        with self.assertRaisesRegex(ValueError, "起始年份不能大于结束年份"):
            get_years(2026, 2025)
        with self.assertRaisesRegex(ValueError, "1900–2099"):
            get_years(1899, 1900)
        with self.assertRaisesRegex(ValueError, "1900–2099"):
            get_years(2099, 2100)

    def test_get_months_returns_12_contiguous_solar_term_months(self):
        result = get_months(2024)
        months = result["months"]

        self.assertEqual(result["year_pillar"], "甲辰")
        self.assertEqual(len(months), 12)
        self.assertEqual(months[0]["pillar"], "丙寅")
        self.assertEqual(months[0]["start_term"], "立春")
        self.assertEqual(months[-1]["pillar"], "丁丑")
        self.assertEqual(months[-1]["start_term"], "小寒")

        for current, following in zip(months, months[1:]):
            self.assertEqual(current["end_time"], following["start_time"])

        year_info = get_years(2024, 2024)["years"][0]
        self.assertEqual(months[0]["start_time"], year_info["start_time"])
        self.assertEqual(months[-1]["end_time"], year_info["end_time"])

    def test_get_days_covers_leap_february_and_marks_solar_term_day(self):
        result = get_days(2024, 2)

        self.assertEqual(len(result["days"]), 29)
        self.assertEqual(result["solar_term"]["name"], "立春")
        term_days = [item for item in result["days"] if "solar_term" in item]
        self.assertEqual(len(term_days), 1)
        self.assertEqual(term_days[0]["date"], "2024-02-04")
        self.assertEqual(term_days[0]["solar_term"], result["solar_term"])

        nov_2002 = get_days(2002, 11)
        self.assertEqual(nov_2002["days"][3]["date"], "2002-11-04")
        self.assertEqual(nov_2002["days"][3]["day_pillar"], "丙子")

    def test_get_day_detail_normal_day_and_january_before_lichun(self):
        normal = get_day_detail(2002, 11, 4)
        self.assertFalse(normal["is_solar_term_day"])
        self.assertEqual(normal["year_pillar"], "壬午")
        self.assertEqual(normal["month_pillar"], "庚戌")
        self.assertEqual(normal["day_pillar"], "丙子")

        before_lichun = get_day_detail(2024, 1, 20)
        self.assertFalse(before_lichun["is_solar_term_day"])
        self.assertEqual(before_lichun["year_pillar"], "癸卯")
        self.assertEqual(before_lichun["month_pillar"], "乙丑")

    def test_get_day_detail_on_solar_term_day(self):
        detail = get_day_detail(2024, 2, 4)
        self.assertTrue(detail["is_solar_term_day"])
        self.assertEqual(detail["solar_term"]["name"], "立春")
        self.assertEqual(detail["before_solar_term"], {
            "year_pillar": "癸卯",
            "month_pillar": "乙丑",
        })
        self.assertEqual(detail["after_solar_term"], {
            "year_pillar": "甲辰",
            "month_pillar": "丙寅",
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
                self.assertEqual(payload["timezone"], "UTC+8")


if __name__ == "__main__":
    unittest.main()
