"""根据出生资料排四柱和大运，输出 JSON。"""

import argparse
import json
import math
import re
from bisect import bisect_right
from calendar import monthrange
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


ASSETS = Path(__file__).resolve().parents[1] / "assets"
BEIJING_TIME = timezone(timedelta(hours=8))
STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
JIAZI_DAY = date(2000, 1, 7)
J2000_UTC = datetime(2000, 1, 1, 12)
ONE_SECOND = timedelta(seconds=1)
ONE_MICROSECOND = timedelta(microseconds=1)
FORTUNE_DAY = timedelta(minutes=12)

with (ASSETS / "calendar.json").open(encoding="utf-8") as file:
    calendar_data = json.load(file)
SOLAR_TERMS = tuple(
    datetime.fromisoformat(term)
    for year_terms in calendar_data["solar_terms"]
    for term in year_terms
)
LUNAR_MONTHS = tuple((year, month) for year, month, _ in calendar_data["lunar_months"])
LUNAR_MONTH_STARTS = tuple(
    date.fromisoformat(start) for _, _, start in calendar_data["lunar_months"]
)
LUNAR_MONTH_INDEX = {month: index for index, month in enumerate(LUNAR_MONTHS)}


def gregorian_date(calendar, value, leap_month):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("出生日期须为 YYYY-MM-DD。")
    year, month, day = map(int, value.split("-"))
    if not 1900 <= year <= 2099:
        raise ValueError("出生日期的输入年份须在 1900–2099 年之间。")
    if calendar == "solar":
        if leap_month is not None:
            raise ValueError("请仅在输入农历日期时指定普通月或闰月。")
        try:
            return date(year, month, day)
        except ValueError:
            raise ValueError("该公历日期不存在，请检查年、月、日。") from None

    if not 1 <= month <= 12:
        raise ValueError("农历月份须在 01–12 之间。")
    if leap_month is None and (year, -month) in LUNAR_MONTH_INDEX:
        raise ValueError("这一年有同名的普通月和闰月，请确认后指定 --regular-month 或 --leap-month。")
    signed_month = -month if leap_month else month
    index = LUNAR_MONTH_INDEX.get((year, signed_month))
    if index is not None:
        start = LUNAR_MONTH_STARTS[index]
        month_length = (LUNAR_MONTH_STARTS[index + 1] - start).days
        if 1 <= day <= month_length:
            return start + timedelta(days=day - 1)
    raise ValueError("该农历日期不存在，请检查年份、月份、日期及闰月。")


def format_lunar_date(day):
    index = bisect_right(LUNAR_MONTH_STARTS, day) - 1
    year, month = LUNAR_MONTHS[index]
    lunar_day = (day - LUNAR_MONTH_STARTS[index]).days + 1
    digits = "〇一二三四五六七八九"
    year_label = str(year).translate(str.maketrans("0123456789", digits))
    month_label = "正二三四五六七八九十冬腊"[abs(month) - 1]
    if month < 0:
        month_label = "闰" + month_label
    if lunar_day in (10, 20, 30):
        day_label = {10: "初十", 20: "二十", 30: "三十"}[lunar_day]
    else:
        day_label = "初十廿"[lunar_day // 10] + digits[lunar_day % 10]
    return f"{year_label}年{month_label}月{day_label}"


def birth_timezone(value):
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        # Windows 等没有系统 IANA 数据的环境也可以直接运行。
        with ZipFile(ASSETS / "iana-tzdata.zip") as archive:
            try:
                with archive.open(value) as zone_file:
                    return ZoneInfo.from_file(zone_file, key=value)
            except (KeyError, ValueError):
                raise ValueError("时区须为 IANA 名称，如 Asia/Shanghai。") from None


def local_instant(wall_time, zone):
    local = wall_time.replace(tzinfo=zone)
    utc = local.astimezone(timezone.utc)
    if utc.astimezone(zone).replace(tzinfo=None) == wall_time:
        return local


def parse_clock(value):
    if not re.fullmatch(r"[0-9]{2}(?::[0-9]{2})?", value):
        raise ValueError("出生时间须为 HH 或 HH:MM。")
    try:
        return time(*map(int, value.split(":")))
    except ValueError:
        raise ValueError("出生时间须在 00:00–23:59 之间。") from None


def birth_windows(day, value, zone):
    if not value:
        raise ValueError("须提供出生时间或时间区间。")
    start_text, separator, end_text = value.partition("-")
    start = datetime.combine(day, parse_clock(start_text))
    label = start.strftime("%H:%M")
    if not separator:
        local = local_instant(start, zone)
        if local is None:
            raise ValueError("该当地时刻不存在，请核对记录、时区及夏令时。")
        instant = local.astimezone(timezone.utc)
        return label, [(instant, instant)]

    midnight = datetime.combine(day + timedelta(days=1), time())
    end = midnight if end_text == "24:00" else datetime.combine(day, parse_clock(end_text))
    if end == start:
        raise ValueError("出生时间区间的起点和终点须不同。")
    if end < start:
        end += timedelta(days=1)
    label = f"{label}-{end_text if end_text == '24:00' else end.strftime('%H:%M')}"

    # IANA 时区在整秒切换。按偏移合并连续时段，并跳过拨快时不存在的钟表时间。
    offsets = (
        local.utcoffset() if local is not None else None
        for second in range((end - start) // ONE_SECOND)
        for local in (local_instant(start + second * ONE_SECOND, zone),)
    )
    windows = []
    cursor = start
    for offset, group in groupby(offsets):
        stop = cursor + sum(1 for _ in group) * ONE_SECOND
        if offset is not None:
            utc_start = (cursor - offset).replace(tzinfo=timezone.utc)
            utc_end = (stop - offset).replace(tzinfo=timezone.utc)
            windows.append((utc_start, utc_end))
        cursor = stop
    if not windows:
        raise ValueError("该出生时间区间在所给时区不存在。")
    return label, windows


def ganzhi(stem_index, branch_index):
    return STEMS[stem_index % 10] + BRANCHES[branch_index % 12]


def apparent_solar_time(instant, longitude):
    utc = instant.astimezone(timezone.utc).replace(tzinfo=None)
    days = (utc - J2000_UTC).total_seconds() / 86400
    # USNO 的太阳近似坐标公式由黄经、赤经的差算出均时差。
    # https://aa.usno.navy.mil/faq/sun_approx
    mean_anomaly = math.radians((357.529 + 0.98560028 * days) % 360)
    mean_longitude = (280.459 + 0.98564736 * days) % 360
    apparent_longitude = math.radians(
        mean_longitude + 1.915 * math.sin(mean_anomaly) + 0.020 * math.sin(2 * mean_anomaly)
    )
    obliquity = math.radians(23.439 - 0.00000036 * days)
    right_ascension = math.degrees(math.atan2(
        math.cos(obliquity) * math.sin(apparent_longitude), math.cos(apparent_longitude)
    ))
    equation_of_time = 4 * ((mean_longitude - right_ascension + 180) % 360 - 180)
    return utc + timedelta(minutes=4 * longitude + equation_of_time)


def pillars_at(instant, longitude):
    beijing = instant.astimezone(BEIJING_TIME).replace(tzinfo=None)
    last_term = SOLAR_TERMS[bisect_right(SOLAR_TERMS, beijing) - 1]
    year_index = last_term.year - (last_term.month == 1) - 4
    # 立春起为寅月，小寒起为同一干支年的最后一个月。
    month_offset = (last_term.month - 2) % 12
    first_month_stem = 2 * (year_index % 5 + 1)

    solar_time = apparent_solar_time(instant, longitude)
    day_index = (solar_time.date() - JIAZI_DAY).days
    hour_branch = ((solar_time.hour + 1) // 2) % 12
    return {
        "year": ganzhi(year_index, year_index),
        "month": ganzhi(first_month_stem + month_offset, 2 + month_offset),
        "day": ganzhi(day_index, day_index),
        "hour": ganzhi(2 * (day_index % 5) + hour_branch, hour_branch),
    }


def chart_spans(start, end, longitude):
    if start == end:
        yield pillars_at(start, longitude), 0
        return
    while start < end:
        chart = pillars_at(start, longitude)
        # 半小时内各柱最多各变化一次。若有变化，二分查找最早的交节、换日或换时边界。
        stop = min(start + timedelta(minutes=30), end)
        low, high = start, stop - ONE_MICROSECOND
        if pillars_at(high, longitude) != chart:
            while high - low > ONE_MICROSECOND:
                middle = low + (high - low) // 2
                if pillars_at(middle, longitude) == chart:
                    low = middle
                else:
                    high = middle
            stop = high
        yield chart, (stop - start) // ONE_MICROSECOND
        start = stop


def birth_midpoint(windows):
    remaining = sum((end - start for start, end in windows), timedelta()) / 2
    for start, end in windows[:-1]:
        duration = end - start
        if remaining < duration:
            return start + remaining
        remaining -= duration
    return windows[-1][0] + remaining


def major_fortunes(windows, zone, longitude, gender):
    instant = birth_midpoint(windows)
    chart = pillars_at(instant, longitude)
    year_pillar, month_pillar = chart["year"], chart["month"]

    yang_year = STEMS.index(year_pillar[0]) % 2 == 0
    forward = yang_year == (gender == "male")
    step = 1 if forward else -1
    beijing = instant.astimezone(BEIJING_TIME).replace(tzinfo=None)
    next_term = bisect_right(SOLAR_TERMS, beijing)
    term = SOLAR_TERMS[next_term if forward else next_term - 1]
    # 三个实际日折一岁，按一年 360 天换算，即 12 分钟折一个起运日。
    start_days = (abs(term - beijing) + FORTUNE_DAY / 2) // FORTUNE_DAY
    months, days = divmod(start_days, 30)
    birthday = instant.astimezone(zone).date()
    year, month_index = divmod(birthday.year * 12 + birthday.month - 1 + months, 12)
    month = month_index + 1
    month_day = min(birthday.day, monthrange(year, month)[1])
    first_year = (date(year, month, month_day) + timedelta(days=days)).year
    stem, branch = STEMS.index(month_pillar[0]), BRANCHES.index(month_pillar[1])
    return {
        "direction": "forward" if forward else "backward",
        "estimated": windows[0][0] != windows[-1][1],
        "cycles": [
            {
                "pillar": ganzhi(stem + (index + 1) * step, branch + (index + 1) * step),
                "start_year": first_year + index * 10,
                "end_year": first_year + (index + 1) * 10,
            }
            for index in range(10)
        ],
    }


def cast(calendar, date_value, time_value, zone_value, leap_month=None, *, longitude, gender):
    if gender not in ("male", "female"):
        raise ValueError("性别须为 male 或 female。")
    if not -180 <= longitude <= 180:
        raise ValueError("出生地经度须在 −180° 至 180° 之间，东经为正。")
    day = gregorian_date(calendar, date_value, leap_month)
    zone = birth_timezone(zone_value)
    local_time, windows = birth_windows(day, time_value, zone)
    day_durations = Counter()
    year_pillars, month_pillars, hour_pillars = set(), set(), set()
    for start, end in windows:
        for chart, duration in chart_spans(start, end, longitude):
            day_durations[chart["day"]] += duration
            year_pillars.add(chart["year"])
            month_pillars.add(chart["month"])
            hour_pillars.add(chart["hour"])
    # max 在时长相等时保留先出现的日柱。
    day_pillar = max(day_durations, key=day_durations.get)
    pillars = {
        "year": next(iter(year_pillars)) if len(year_pillars) == 1 else None,
        "month": next(iter(month_pillars)) if len(month_pillars) == 1 else None,
        "day": day_pillar,
    }
    if len(hour_pillars) == 1:
        pillars["hour"] = next(iter(hour_pillars))
    first = min(start for start, _ in windows)
    last = max(end for _, end in windows)
    return {
        "solar_date": day.isoformat(),
        "lunar_date": format_lunar_date(day),
        "local_time": local_time,
        "timezone": zone_value,
        "gender": gender,
        "pillars": pillars,
        "day_master": day_pillar[0],
        "dayun": major_fortunes(windows, zone, longitude, gender),
        "longitude": longitude,
        "solar_time_range": [
            apparent_solar_time(point, longitude).isoformat(timespec="seconds") for point in (first, last)
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", required=True, choices=("solar", "lunar"))
    parser.add_argument("--date", required=True, help="出生日期，YYYY-MM-DD")
    parser.add_argument("--time", required=True, help="当地出生时间，HH:MM、HH 或 HH:MM-HH:MM")
    parser.add_argument("--timezone", required=True, help="IANA 时区名称，如 Asia/Shanghai")
    parser.add_argument("--longitude", required=True, type=float, help="出生地经度，东经为正，西经为负")
    parser.add_argument("--gender", required=True, choices=("male", "female"), help="性别，用于确定大运顺逆")
    lunar_month = parser.add_mutually_exclusive_group()
    lunar_month.add_argument("--leap-month", dest="leap_month", action="store_true")
    lunar_month.add_argument("--regular-month", dest="leap_month", action="store_false")
    parser.set_defaults(leap_month=None)
    args = parser.parse_args()
    try:
        result = cast(
            args.calendar, args.date, args.time, args.timezone, args.leap_month,
            longitude=args.longitude,
            gender=args.gender,
        )
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
