from datetime import date, datetime
from zoneinfo import ZoneInfo

from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.timeutil import is_poll_window, market_phase, now_cn, today_cn

TZ = ZoneInfo("Asia/Shanghai")
CAL = TradingCalendar([date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)])


def dt(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=TZ)


def test_now_cn_is_aware():
    now = now_cn()
    assert now.tzinfo is not None
    assert today_cn() == now.date()


def test_market_phase_boundaries():
    assert market_phase(dt(2026, 12, 25, 9, 0), CAL) == "pre_open"
    assert market_phase(dt(2026, 12, 25, 9, 15), CAL) == "call_auction"
    assert market_phase(dt(2026, 12, 25, 9, 20), CAL) == "call_auction"
    assert market_phase(dt(2026, 12, 25, 9, 25), CAL) == "pre_continuous"
    assert market_phase(dt(2026, 12, 25, 9, 27), CAL) == "pre_continuous"
    assert market_phase(dt(2026, 12, 25, 9, 30), CAL) == "morning"
    assert market_phase(dt(2026, 12, 25, 10, 0), CAL) == "morning"
    assert market_phase(dt(2026, 12, 25, 11, 30), CAL) == "lunch_break"
    assert market_phase(dt(2026, 12, 25, 12, 0), CAL) == "lunch_break"
    assert market_phase(dt(2026, 12, 25, 13, 0), CAL) == "afternoon"
    assert market_phase(dt(2026, 12, 25, 14, 0), CAL) == "afternoon"
    assert market_phase(dt(2026, 12, 25, 15, 0), CAL) == "closed"
    assert market_phase(dt(2026, 12, 26, 10, 0), CAL) == "non_trading_day"


def test_poll_window():
    assert is_poll_window(dt(2026, 12, 25, 9, 25), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 9, 24), CAL) is False
    assert is_poll_window(dt(2026, 12, 25, 11, 35), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 11, 36), CAL) is False
    assert is_poll_window(dt(2026, 12, 25, 12, 55), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 15, 5), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 15, 6), CAL) is False
    assert is_poll_window(dt(2026, 12, 26, 10, 0), CAL) is False
