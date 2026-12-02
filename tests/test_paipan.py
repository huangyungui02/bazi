import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path

from scripts.paipan import BirthTime, cast


class ApparentSolarTimeTest(unittest.TestCase):
    def test_kunming_hour_shorthand_means_the_start_of_the_hour(self):
        shorthand = cast("solar", "2002-11-04", "11", "Asia/Shanghai", longitude=102.7, gender="male")
        minute = cast("solar", "2002-11-04", "11:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(shorthand, minute)
        self.assertEqual(shorthand["local_time"], "11:00")
        self.assertEqual(shorthand["pillars"], {
            "year": "壬午", "month": "庚戌", "day": "丙子", "hour": "癸巳",
        })

    def test_range_omits_hour_pillar_when_it_changes(self):
        result = cast("solar", "2002-11-04", "11:00-13:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["local_time"], "11:00-13:00")
        self.assertEqual(result["pillars"], {"year": "壬午", "month": "庚戌", "day": "丙子"})

    def test_range_reports_hour_pillar_when_it_is_constant(self):
        result = cast("solar", "2002-11-04", "11:00-11:30", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["pillars"]["hour"], "癸巳")

    def test_range_weights_each_solar_date_by_duration(self):
        cases = (("00:30-01:10", "乙亥"), ("00:30-01:30", "丙子"), ("23:30-01:00", "丙子"))
        for clocks, day_pillar in cases:
            with self.subTest(clocks=clocks):
                result = cast("solar", "2002-11-04", clocks, "Asia/Shanghai", longitude=102.7, gender="male")
                self.assertEqual(result["pillars"]["day"], day_pillar)
                self.assertEqual(result["day_master"], day_pillar[0])
                self.assertNotIn("hour", result["pillars"])

    def test_birth_time_rejects_seconds(self):
        with self.assertRaisesRegex(ValueError, "HH 或 HH:MM"):
            cast("solar", "2002-11-04", "11:00:00", "Asia/Shanghai", longitude=102.7, gender="male")

    def test_day_pillar_changes_at_solar_midnight(self):
        before = cast("solar", "2002-11-04", "00:30", "Asia/Shanghai", longitude=102.7, gender="male")
        after = cast("solar", "2002-11-04", "01:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(before["solar_date"], "2002-11-04")
        self.assertEqual((before["pillars"]["day"], before["pillars"]["hour"]), ("乙亥", "丙子"))
        self.assertEqual((after["pillars"]["day"], after["pillars"]["hour"]), ("丙子", "戊子"))

    def test_solar_time_does_not_shift_term_instant(self):
        before = cast("solar", "2024-02-04", "16:27", "Asia/Shanghai", longitude=102.7, gender="male")
        after = cast("solar", "2024-02-04", "16:28", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual((before["pillars"]["year"], before["pillars"]["month"]), ("癸卯", "乙丑"))
        self.assertEqual((after["pillars"]["year"], after["pillars"]["month"]), ("甲辰", "丙寅"))

    def test_range_marks_year_and_month_pending_across_a_term(self):
        result = cast("solar", "2024-02-04", "16:27-16:29", "Asia/Shanghai", longitude=102.7, gender="male")
        midpoint = cast("solar", "2024-02-04", "16:28", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertIsNone(result["pillars"]["year"])
        self.assertIsNone(result["pillars"]["month"])
        self.assertEqual(result["dayun"], {**midpoint["dayun"], "estimated": True})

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

        self.assertEqual(local["solar_time_range"], utc["solar_time_range"])
        self.assertEqual(local["pillars"], utc["pillars"])

    def test_range_skips_nonexistent_clocks_at_spring_transition(self):
        local = cast("solar", "2024-03-10", "01:59-03:01", "America/New_York", longitude=-73.9692, gender="male")
        utc = cast("solar", "2024-03-10", "06:59-07:01", "Etc/UTC", longitude=-73.9692, gender="male")

        self.assertEqual(local["solar_time_range"], utc["solar_time_range"])
        self.assertEqual(local["pillars"], utc["pillars"])

    def test_cli_requires_longitude_time_and_gender(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "paipan.py"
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
        forward = cast(*args, longitude=102.7, gender="male")["dayun"]
        backward = cast(*args, longitude=102.7, gender="female")["dayun"]

        self.assertEqual(forward["direction"], "forward")
        self.assertFalse(forward["estimated"])
        self.assertEqual([cycle["pillar"] for cycle in forward["cycles"]], [
            "辛亥", "壬子", "癸丑", "甲寅", "乙卯", "丙辰", "丁巳", "戊午", "己未", "庚申",
        ])
        self.assertEqual(forward["cycles"][0], {"pillar": "辛亥", "start_year": 2003, "end_year": 2013})
        self.assertEqual(forward["cycles"][1], {"pillar": "壬子", "start_year": 2013, "end_year": 2023})
        self.assertEqual(backward["direction"], "backward")
        self.assertEqual(backward["cycles"][0], {"pillar": "己酉", "start_year": 2011, "end_year": 2021})

    def test_estimated_fortunes_use_midpoint_and_roll_over_calendar_year(self):
        result = cast("solar", "2002-11-04", "08:00-12:00", "Asia/Shanghai", longitude=102.7, gender="male")
        midpoint = cast("solar", "2002-11-04", "10:00", "Asia/Shanghai", longitude=102.7, gender="male")

        self.assertEqual(result["dayun"], {**midpoint["dayun"], "estimated": True})
        self.assertEqual(result["dayun"]["cycles"][0], {"pillar": "辛亥", "start_year": 2004, "end_year": 2014})

    def test_yin_year_reverses_direction(self):
        args = ("solar", "2023-11-04", "11", "Asia/Shanghai")
        self.assertEqual(cast(*args, longitude=102.7, gender="male")["dayun"]["direction"], "backward")
        self.assertEqual(cast(*args, longitude=102.7, gender="female")["dayun"]["direction"], "forward")
