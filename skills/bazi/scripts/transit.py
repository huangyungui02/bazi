"""查询流年、流月、流日与单日干支（基于内置节气数据，统一使用 UTC+8）。"""

import argparse
import json
from calendar import monthrange
from datetime import date, datetime, time, timedelta

if __package__:
    from .chart import BRANCHES, CALENDAR, JIAZI_DAY, STEMS
else:
    from chart import BRANCHES, CALENDAR, JIAZI_DAY, STEMS


MIN_YEAR = 1900
MAX_YEAR = 2099
TERM_BASE_YEAR = 1899
SOLAR_TERM_NAMES = (
    "小寒", "立春", "惊蛰", "清明", "立夏", "芒种",
    "小暑", "立秋", "白露", "寒露", "立冬", "大雪",
)


def _ganzhi(stem_index, branch_index):
    return STEMS[stem_index % 10] + BRANCHES[branch_index % 12]


def _format_term(value):
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _validate_year(year, label="年份"):
    if not isinstance(year, int) or isinstance(year, bool) or not MIN_YEAR <= year <= MAX_YEAR:
        raise ValueError(f"{label}须在 {MIN_YEAR}–{MAX_YEAR} 年之间。")


def _term_at(calendar_year, term_in_year):
    return CALENDAR.solar_terms[(calendar_year - TERM_BASE_YEAR) * 12 + term_in_year]


def _year_pillar(ganzhi_year):
    year_index = ganzhi_year - 4
    return _ganzhi(year_index, year_index)


def _month_pillar(ganzhi_year, month_offset):
    year_index = ganzhi_year - 4
    first_month_stem = 2 * (year_index % 5 + 1)
    return _ganzhi(first_month_stem + month_offset, 2 + month_offset)


def _day_pillar(day_date):
    day_index = (day_date - JIAZI_DAY).days
    return _ganzhi(day_index, day_index)


def _year_month_at(beijing_dt):
    last_term = CALENDAR.solar_term_at(beijing_dt)
    ganzhi_year = last_term.year - (last_term.month == 1)
    month_offset = (last_term.month - 2) % 12
    return _year_pillar(ganzhi_year), _month_pillar(ganzhi_year, month_offset)


def get_years(start_year, end_year):
    """查询指定年份区间内每个流年的干支及精确起止时间（立春至次年立春，UTC+8）。"""
    _validate_year(start_year, "起始年份")
    _validate_year(end_year, "结束年份")
    if start_year > end_year:
        raise ValueError("起始年份不能大于结束年份。")

    years = []
    for year in range(start_year, end_year + 1):
        start_dt = _term_at(year, 1)
        end_dt = _term_at(year + 1, 1)
        years.append({
            "年份": year,
            "干支": _year_pillar(year),
            "起始节气": "立春",
            "开始时间": _format_term(start_dt),
            "结束时间": _format_term(end_dt),
        })
    return {
        "时区": "UTC+8",
        "起始年份": start_year,
        "结束年份": end_year,
        "流年": years,
    }


def get_months(year):
    """查询指定干支年全部 12 个节气月（寅月至丑月）的干支及精确起止时间（UTC+8）。"""
    _validate_year(year)
    months = []
    for offset in range(12):
        # offset 0..10 对应当年立春(1)..大雪(11)；offset 11 对应次年小寒(0)。
        start_year = year if offset < 11 else year + 1
        start_term_idx = offset + 1 if offset < 11 else 0
        end_year = year if offset < 10 else year + 1
        end_term_idx = offset + 2 if offset < 10 else (0 if offset == 10 else 1)

        start_dt = _term_at(start_year, start_term_idx)
        end_dt = _term_at(end_year, end_term_idx)
        months.append({
            "序号": offset + 1,
            "干支": _month_pillar(year, offset),
            "起始节气": SOLAR_TERM_NAMES[start_term_idx],
            "开始时间": _format_term(start_dt),
            "结束时间": _format_term(end_dt),
        })
    return {
        "时区": "UTC+8",
        "年份": year,
        "年柱": _year_pillar(year),
        "流月": months,
    }


def get_days(year, month):
    """查询指定公历年月每一天的日柱干支与农历日期，并标出当月交节日。"""
    _validate_year(year)
    if not isinstance(month, int) or isinstance(month, bool) or not 1 <= month <= 12:
        raise ValueError("月份须在 1–12 之间。")

    term_dt = _term_at(year, month - 1)
    term_name = SOLAR_TERM_NAMES[month - 1]
    term_info = {"节气": term_name, "时刻": _format_term(term_dt)}

    days = []
    total_days = monthrange(year, month)[1]
    for day_num in range(1, total_days + 1):
        current = date(year, month, day_num)
        item = {
            "公历日期": current.isoformat(),
            "农历日期": CALENDAR.format_lunar_date(current),
            "日柱": _day_pillar(current),
        }
        if current == term_dt.date():
            item["交节"] = term_info
        days.append(item)
    return {
        "时区": "UTC+8",
        "年份": year,
        "月份": month,
        "交节": term_info,
        "流日": days,
    }


def get_day_detail(year, month, day):
    """查询指定公历日期的流年、流月与流日干支。遇交节日同时返回交节前后干支。"""
    _validate_year(year)
    try:
        target = date(year, month, day)
    except (TypeError, ValueError):
        raise ValueError("该公历日期不存在，请检查年、月、日。") from None

    term_dt = _term_at(year, month - 1)
    term_name = SOLAR_TERM_NAMES[month - 1]
    is_term_day = target == term_dt.date()

    result = {
        "时区": "UTC+8",
        "公历日期": target.isoformat(),
        "农历日期": CALENDAR.format_lunar_date(target),
        "日柱": _day_pillar(target),
        "是否交节日": is_term_day,
    }
    if not is_term_day:
        year_pillar, month_pillar = _year_month_at(datetime.combine(target, time(12, 0)))
        result["年柱"] = year_pillar
        result["月柱"] = month_pillar
        return result

    before_year, before_month = _year_month_at(term_dt - timedelta(seconds=1))
    after_year, after_month = _year_month_at(term_dt)
    result["交节"] = {"节气": term_name, "时刻": _format_term(term_dt)}
    result["交节前"] = {
        "年柱": before_year,
        "月柱": before_month,
    }
    result["交节后"] = {
        "年柱": after_year,
        "月柱": after_month,
    }
    return result


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    years_parser = subparsers.add_parser("years", help="查询时间段内各流年干支及精确起止时间")
    years_parser.add_argument("--start-year", required=True, type=int, help="起始公历年份（1900–2099）")
    years_parser.add_argument("--end-year", required=True, type=int, help="结束公历年份（1900–2099）")

    months_parser = subparsers.add_parser("months", help="查询某干支年全部 12 个流月干支及精确起止时间")
    months_parser.add_argument("--year", required=True, type=int, help="年份（1900–2099）")

    days_parser = subparsers.add_parser("days", help="查询某公历月每一天的流日干支")
    days_parser.add_argument("--year", required=True, type=int, help="公历年份（1900–2099）")
    days_parser.add_argument("--month", required=True, type=int, help="公历月份（1–12）")

    day_parser = subparsers.add_parser("day", help="查询某公历日期的流年、流月与流日干支")
    day_parser.add_argument("--year", required=True, type=int, help="公历年份（1900–2099）")
    day_parser.add_argument("--month", required=True, type=int, help="公历月份（1–12）")
    day_parser.add_argument("--day", required=True, type=int, help="公历日期（1–31）")

    return parser


if __name__ == "__main__":
    parser = _build_parser()
    args = parser.parse_args()
    try:
        if args.command == "years":
            output = get_years(args.start_year, args.end_year)
        elif args.command == "months":
            output = get_months(args.year)
        elif args.command == "days":
            output = get_days(args.year, args.month)
        else:
            output = get_day_detail(args.year, args.month, args.day)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(output, ensure_ascii=False, indent=2))
