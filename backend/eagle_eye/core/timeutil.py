from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from eagle_eye.core.calendar import TradingCalendar

TZ = ZoneInfo("Asia/Shanghai")


def now_cn() -> datetime:
    return datetime.now(TZ)


def today_cn() -> date:
    return now_cn().date()


def _to_cn(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def market_phase(dt: datetime, calendar: TradingCalendar) -> str:
    local = _to_cn(dt)
    if not calendar.is_trading_day(local.date()):
        return "non_trading_day"
    t = local.time()
    if t < time(9, 15):
        return "pre_open"
    if t < time(9, 25):
        return "call_auction"
    if t < time(9, 30):
        return "pre_continuous"
    if t < time(11, 30):
        return "morning"
    if t < time(13, 0):
        return "lunch_break"
    if t < time(15, 0):
        return "afternoon"
    return "closed"


def is_poll_window(dt: datetime, calendar: TradingCalendar) -> bool:
    local = _to_cn(dt)
    if not calendar.is_trading_day(local.date()):
        return False
    t = local.time()
    return (time(9, 25) <= t <= time(11, 35)) or (time(12, 55) <= t <= time(15, 5))
