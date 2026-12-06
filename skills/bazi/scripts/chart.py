"""根据出生资料排四柱和大运，并输出命盘查表结果。"""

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
ELEMENTS = "木火土金水"  # 相生顺序，与 STEMS 中每两个天干的五行顺序一致。
HIDDEN_STEMS = dict(zip(BRANCHES, (
    "癸", "己癸辛", "甲丙戊", "乙", "戊乙癸", "丙戊庚",
    "丁己", "己丁乙", "庚壬戊", "辛", "戊辛丁", "壬甲",
)))
TEN_GODS = (
    ("比肩", "劫财"), ("食神", "伤官"), ("偏财", "正财"),
    ("七杀", "正官"), ("偏印", "正印"),
)
TWELVE_STAGES = (
    "长生", "沐浴", "冠带", "临官", "帝旺", "衰",
    "病", "死", "墓", "绝", "胎", "养",
)
CHANG_SHENG_START = dict(zip(STEMS, "亥午寅酉寅酉巳子申卯"))
STEM_WU_HE = (
    frozenset(("甲", "己")),
    frozenset(("乙", "庚")),
    frozenset(("丙", "辛")),
    frozenset(("丁", "壬")),
    frozenset(("戊", "癸")),
)
STEM_SI_CHONG = (
    frozenset(("甲", "庚")),
    frozenset(("乙", "辛")),
    frozenset(("丙", "壬")),
    frozenset(("丁", "癸")),
)
LIU_HE = (
    frozenset(("子", "丑")),
    frozenset(("寅", "亥")),
    frozenset(("卯", "戌")),
    frozenset(("辰", "酉")),
    frozenset(("巳", "申")),
    frozenset(("午", "未")),
)
SAN_HE = (
    ("申", "子", "辰"),
    ("亥", "卯", "未"),
    ("寅", "午", "戌"),
    ("巳", "酉", "丑"),
)
SAN_HUI = (
    ("亥", "子", "丑"),
    ("寅", "卯", "辰"),
    ("巳", "午", "未"),
    ("申", "酉", "戌"),
)
LIU_CHONG = (
    frozenset(("子", "午")),
    frozenset(("丑", "未")),
    frozenset(("寅", "申")),
    frozenset(("卯", "酉")),
    frozenset(("辰", "戌")),
    frozenset(("巳", "亥")),
)
SAN_XING = (
    (("寅", "巳", "申"), (frozenset(("寅", "巳")), frozenset(("巳", "申")))),
    (("丑", "戌", "未"), (frozenset(("丑", "戌")), frozenset(("戌", "未")))),
)
SELF_XING = frozenset(("辰", "午", "酉", "亥"))
LIU_HAI = (
    frozenset(("子", "未")),
    frozenset(("丑", "午")),
    frozenset(("寅", "巳")),
    frozenset(("卯", "辰")),
    frozenset(("申", "亥")),
    frozenset(("酉", "戌")),
)
LIU_PO = (
    frozenset(("子", "酉")),
    frozenset(("丑", "辰")),
    frozenset(("寅", "亥")),
    frozenset(("卯", "午")),
    frozenset(("巳", "申")),
    frozenset(("未", "戌")),
)
PILLAR_NAMES = ("年柱", "月柱", "日柱", "时柱")
GENDER_LABELS = {"male": "男", "female": "女"}
JIAZI_DAY = date(2000, 1, 7)
J2000_UTC = datetime(2000, 1, 1, 12)
ONE_SECOND = timedelta(seconds=1)
ONE_MICROSECOND = timedelta(microseconds=1)
FORTUNE_DAY = timedelta(minutes=12)


class CalendarData:
    """项目内置的节气与农历数据。"""

    def __init__(self):
        with (ASSETS / "calendar.json").open(encoding="utf-8") as file:
            calendar_data = json.load(file)
        self.solar_terms = tuple(
            datetime.fromisoformat(term)
            for year_terms in calendar_data["solar_terms"]
            for term in year_terms
        )
        self.lunar_months = tuple((year, month) for year, month, _ in calendar_data["lunar_months"])
        self.lunar_month_starts = tuple(
            date.fromisoformat(start) for _, _, start in calendar_data["lunar_months"]
        )
        self.lunar_month_index = {month: index for index, month in enumerate(self.lunar_months)}

    def solar_term_at(self, beijing, *, following=False):
        next_index = bisect_right(self.solar_terms, beijing)
        return self.solar_terms[next_index if following else next_index - 1]

    def gregorian_date(self, calendar, value, leap_month):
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
        if leap_month is None and (year, -month) in self.lunar_month_index:
            raise ValueError("这一年有同名的普通月和闰月，请确认后指定 --regular-month 或 --leap-month。")
        signed_month = -month if leap_month else month
        index = self.lunar_month_index.get((year, signed_month))
        if index is not None:
            start = self.lunar_month_starts[index]
            month_length = (self.lunar_month_starts[index + 1] - start).days
            if 1 <= day <= month_length:
                return start + timedelta(days=day - 1)
        raise ValueError("该农历日期不存在，请检查年份、月份、日期及闰月。")

    def format_lunar_date(self, day):
        index = bisect_right(self.lunar_month_starts, day) - 1
        year, month = self.lunar_months[index]
        lunar_day = (day - self.lunar_month_starts[index]).days + 1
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


CALENDAR = CalendarData()


class BirthTime:
    """当地出生时间及对应的 UTC 时段。"""

    def __init__(self, day, value, zone_name):
        self.day = day
        self.zone_name = zone_name
        self.zone = self.load_timezone(zone_name)
        self.label, self.windows = self._parse_windows(value)

    @staticmethod
    def load_timezone(value):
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

    def _local_instant(self, wall_time):
        local = wall_time.replace(tzinfo=self.zone)
        utc = local.astimezone(timezone.utc)
        if utc.astimezone(self.zone).replace(tzinfo=None) == wall_time:
            return local

    @staticmethod
    def _parse_clock(value):
        if not re.fullmatch(r"[0-9]{2}(?::[0-9]{2})?", value):
            raise ValueError("出生时间须为 HH 或 HH:MM。")
        try:
            return time(*map(int, value.split(":")))
        except ValueError:
            raise ValueError("出生时间须在 00:00–23:59 之间。") from None

    def _parse_windows(self, value):
        if not value:
            raise ValueError("须提供出生时间或时间区间。")
        start_text, separator, end_text = value.partition("-")
        start = datetime.combine(self.day, self._parse_clock(start_text))
        label = start.strftime("%H:%M")
        if not separator:
            local = self._local_instant(start)
            if local is None:
                raise ValueError("该当地时刻不存在，请核对记录、时区及夏令时。")
            instant = local.astimezone(timezone.utc)
            return label, [(instant, instant)]

        midnight = datetime.combine(self.day + timedelta(days=1), time())
        end = midnight if end_text == "24:00" else datetime.combine(self.day, self._parse_clock(end_text))
        if end == start:
            raise ValueError("出生时间区间的起点和终点须不同。")
        if end < start:
            end += timedelta(days=1)
        label = f"{label}-{end_text if end_text == '24:00' else end.strftime('%H:%M')}"

        # IANA 时区在整秒切换。按偏移合并连续时段，并跳过拨快时不存在的钟表时间。
        offsets = (
            local.utcoffset() if local is not None else None
            for second in range((end - start) // ONE_SECOND)
            for local in (self._local_instant(start + second * ONE_SECOND),)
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

    def midpoint(self):
        remaining = sum((end - start for start, end in self.windows), timedelta()) / 2
        for start, end in self.windows[:-1]:
            duration = end - start
            if remaining < duration:
                return start + remaining
            remaining -= duration
        return self.windows[-1][0] + remaining


def analyze_stem_relations(pillars):
    """识别原局已知柱位间的两类天干关系：天干五合、天干四冲。"""
    ordered = [
        (position, pillars[position][0])
        for position in PILLAR_NAMES
        if pillars.get(position)
    ]
    wu_he, si_chong = [], []
    for left_index in range(len(ordered)):
        pos1, stem1 = ordered[left_index]
        for right_index in range(left_index + 1, len(ordered)):
            pos2, stem2 = ordered[right_index]
            pair = frozenset((stem1, stem2))
            if pair in STEM_WU_HE:
                wu_he.append({"柱位": [pos1, pos2], "关系": f"{stem1}{stem2}合"})
            if pair in STEM_SI_CHONG:
                si_chong.append({"柱位": [pos1, pos2], "关系": f"{stem1}{stem2}冲"})
    return {
        "五合": wu_he,
        "四冲": si_chong,
    }


def analyze_branch_relations(pillars):
    """识别原局已知柱位间的七类地支关系：六合、三合（含半合/拱合）、三会、六冲、相刑、六害、六破。"""
    ordered = [
        (position, pillars[position][1])
        for position in PILLAR_NAMES
        if pillars.get(position)
    ]

    liu_he, liu_chong, liu_hai, liu_po, xing = [], [], [], [], []
    for left_index in range(len(ordered)):
        pos1, branch1 = ordered[left_index]
        for right_index in range(left_index + 1, len(ordered)):
            pos2, branch2 = ordered[right_index]
            pair = frozenset((branch1, branch2))
            if pair in LIU_HE:
                liu_he.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}合"})
            if pair in LIU_CHONG:
                liu_chong.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}冲"})
            if pair in LIU_HAI:
                liu_hai.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}害"})
            if pair in LIU_PO:
                liu_po.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}破"})
            if pair == frozenset(("子", "卯")):
                xing.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}刑"})
            if branch1 == branch2 and branch1 in SELF_XING:
                xing.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}自刑"})

    for group, partial_pairs in SAN_XING:
        matched = [(pos, branch) for pos, branch in ordered if branch in group]
        if len({branch for _, branch in matched}) == 3:
            branches = "".join(branch for _, branch in matched)
            xing.append({"柱位": [pos for pos, _ in matched], "关系": f"{branches}三刑"})
        else:
            for left_index in range(len(matched)):
                pos1, branch1 = matched[left_index]
                for right_index in range(left_index + 1, len(matched)):
                    pos2, branch2 = matched[right_index]
                    if frozenset((branch1, branch2)) in partial_pairs:
                        xing.append({"柱位": [pos1, pos2], "关系": f"{branch1}{branch2}刑"})

    san_he = []
    for group in SAN_HE:
        middle = group[1]
        matched = [(pos, branch) for pos, branch in ordered if branch in group]
        present = {branch for _, branch in matched}
        branches = "".join(branch for _, branch in matched)
        if len(present) == 3:
            san_he.append({"柱位": [pos for pos, _ in matched], "关系": f"{branches}三合"})
        elif len(present) == 2:
            kind = "半合" if middle in present else "拱合"
            san_he.append({"柱位": [pos for pos, _ in matched], "关系": f"{branches}{kind}"})

    san_hui = []
    for group in SAN_HUI:
        matched = [(pos, branch) for pos, branch in ordered if branch in group]
        if len({branch for _, branch in matched}) == 3:
            branches = "".join(branch for _, branch in matched)
            san_hui.append({"柱位": [pos for pos, _ in matched], "关系": f"{branches}三会"})

    return {
        "六合": liu_he,
        "三合": san_he,
        "三会": san_hui,
        "六冲": liu_chong,
        "相刑": xing,
        "六害": liu_hai,
        "六破": liu_po,
    }


def twelve_stage(stem, branch):
    """按阳干顺行、阴干逆行（戊随丙、己随丁）查询十二长生阶段。"""
    stem_index = STEMS.index(stem)
    start_index = BRANCHES.index(CHANG_SHENG_START[stem])
    branch_index = BRANCHES.index(branch)
    step = 1 if stem_index % 2 == 0 else -1
    return TWELVE_STAGES[(branch_index - start_index) * step % len(BRANCHES)]


class ChartDetails:
    """从排出的四柱提取供解读使用的结构资料。"""

    def __init__(self, pillars):
        self.pillars = {position: pillar for position, pillar in pillars.items() if pillar}
        self.day_stem = self.pillars["日柱"][0]

    def _ten_god(self, stem):
        day_index, stem_index = STEMS.index(self.day_stem), STEMS.index(stem)
        element_offset = (stem_index // 2 - day_index // 2) % len(ELEMENTS)
        different_polarity = (stem_index % 2) != (day_index % 2)
        return TEN_GODS[element_offset][different_polarity]

    def _pillar_details(self, position, pillar):
        stem, branch = pillar
        stem_index = STEMS.index(stem)
        hidden = [
            {
                "干": item,
                "气": qi,
                "五行": ELEMENTS[STEMS.index(item) // 2],
                "十神": self._ten_god(item),
            }
            for item, qi in zip(HIDDEN_STEMS[branch], ("本气", "中气", "余气"))
        ]
        return {
            "天干": {
                "干": stem,
                "五行": ELEMENTS[stem_index // 2],
                "十神": "日主" if position == "日柱" else self._ten_god(stem),
            },
            "地支": {
                "支": branch,
                "五行": hidden[0]["五行"],
                "藏干": hidden,
            },
            "地势": twelve_stage(self.day_stem, branch),
            "自坐": twelve_stage(stem, branch),
        }

    def as_dict(self, day_pillar_varies):
        details = {
            position: self._pillar_details(position, pillar)
            for position, pillar in self.pillars.items()
        }
        return {
            "待定柱": [
                name for name in PILLAR_NAMES if name not in details
            ],
            "日柱变动": day_pillar_varies,
            "各柱": details,
            "天干关系": analyze_stem_relations(self.pillars),
            "地支关系": analyze_branch_relations(self.pillars),
        }


class Chart:
    """按出生时段排四柱和大运。"""

    def __init__(self, birth, longitude, gender):
        self.birth = birth
        self.longitude = longitude
        self.gender = gender

    @staticmethod
    def _ganzhi(stem_index, branch_index):
        return STEMS[stem_index % 10] + BRANCHES[branch_index % 12]

    def _apparent_solar_time(self, instant):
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
        return utc + timedelta(minutes=4 * self.longitude + equation_of_time)

    def _pillars_at(self, instant):
        beijing = instant.astimezone(BEIJING_TIME).replace(tzinfo=None)
        last_term = CALENDAR.solar_term_at(beijing)
        year_index = last_term.year - (last_term.month == 1) - 4
        # 立春起为寅月，小寒起为同一干支年的最后一个月。
        month_offset = (last_term.month - 2) % 12
        first_month_stem = 2 * (year_index % 5 + 1)

        solar_time = self._apparent_solar_time(instant)
        day_index = (solar_time.date() - JIAZI_DAY).days
        hour_branch = ((solar_time.hour + 1) // 2) % 12
        return {
            "year": self._ganzhi(year_index, year_index),
            "month": self._ganzhi(first_month_stem + month_offset, 2 + month_offset),
            "day": self._ganzhi(day_index, day_index),
            "hour": self._ganzhi(2 * (day_index % 5) + hour_branch, hour_branch),
        }

    def _chart_spans(self, start, end):
        if start == end:
            yield self._pillars_at(start), 0
            return
        while start < end:
            chart = self._pillars_at(start)
            # 半小时内各柱最多各变化一次。若有变化，二分查找最早的交节、换日或换时边界。
            stop = min(start + timedelta(minutes=30), end)
            low, high = start, stop - ONE_MICROSECOND
            if self._pillars_at(high) != chart:
                while high - low > ONE_MICROSECOND:
                    middle = low + (high - low) // 2
                    if self._pillars_at(middle) == chart:
                        low = middle
                    else:
                        high = middle
                stop = high
            yield chart, (stop - start) // ONE_MICROSECOND
            start = stop

    def _major_fortunes(self):
        windows = self.birth.windows
        instant = self.birth.midpoint()
        chart = self._pillars_at(instant)
        year_pillar, month_pillar = chart["year"], chart["month"]

        yang_year = STEMS.index(year_pillar[0]) % 2 == 0
        forward = yang_year == (self.gender == "male")
        step = 1 if forward else -1
        beijing = instant.astimezone(BEIJING_TIME).replace(tzinfo=None)
        term = CALENDAR.solar_term_at(beijing, following=forward)
        # 三个实际日折一岁，按一年 360 天换算，即 12 分钟折一个起运日。
        start_days = (abs(term - beijing) + FORTUNE_DAY / 2) // FORTUNE_DAY
        months, days = divmod(start_days, 30)
        birthday = instant.astimezone(self.birth.zone).date()
        year, month_index = divmod(birthday.year * 12 + birthday.month - 1 + months, 12)
        month = month_index + 1
        month_day = min(birthday.day, monthrange(year, month)[1])
        first_year = (date(year, month, month_day) + timedelta(days=days)).year
        stem, branch = STEMS.index(month_pillar[0]), BRANCHES.index(month_pillar[1])
        return {
            "排法": "顺排" if forward else "逆排",
            "估算": windows[0][0] != windows[-1][1],
            "运程": [
                {
                    "干支": self._ganzhi(stem + (index + 1) * step, branch + (index + 1) * step),
                    "起运年份": first_year + index * 10,
                    "止运年份": first_year + (index + 1) * 10,
                }
                for index in range(10)
            ],
        }

    def as_dict(self):
        windows = self.birth.windows
        day_durations = Counter()
        year_pillars, month_pillars, hour_pillars = set(), set(), set()
        for start, end in windows:
            for chart, duration in self._chart_spans(start, end):
                day_durations[chart["day"]] += duration
                year_pillars.add(chart["year"])
                month_pillars.add(chart["month"])
                hour_pillars.add(chart["hour"])
        # max 在时长相等时保留先出现的日柱。
        day_pillar = max(day_durations, key=day_durations.get)
        pillars = {
            "年柱": next(iter(year_pillars)) if len(year_pillars) == 1 else None,
            "月柱": next(iter(month_pillars)) if len(month_pillars) == 1 else None,
            "日柱": day_pillar,
        }
        if len(hour_pillars) == 1:
            pillars["时柱"] = next(iter(hour_pillars))
        first = min(start for start, _ in windows)
        last = max(end for _, end in windows)
        return {
            "公历日期": self.birth.day.isoformat(),
            "农历日期": CALENDAR.format_lunar_date(self.birth.day),
            "钟表时间": self.birth.label,
            "时区": self.birth.zone_name,
            "性别": GENDER_LABELS[self.gender],
            "四柱": pillars,
            "日主": day_pillar[0],
            "命盘详情": ChartDetails(pillars).as_dict(day_pillar_varies=len(day_durations) > 1),
            "大运": self._major_fortunes(),
            "真太阳时范围": [
                self._apparent_solar_time(point).isoformat(timespec="seconds") for point in (first, last)
            ],
        }


def cast(calendar, date_value, time_value, zone_value, leap_month=None, *, longitude, gender):
    if gender not in ("male", "female"):
        raise ValueError("性别须为 male 或 female。")
    if not -180 <= longitude <= 180:
        raise ValueError("出生地经度须在 −180° 至 180° 之间，东经为正。")
    day = CALENDAR.gregorian_date(calendar, date_value, leap_month)
    birth = BirthTime(day, time_value, zone_value)
    return Chart(birth, longitude, gender).as_dict()


if __name__ == "__main__":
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
