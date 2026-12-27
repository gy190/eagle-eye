from datetime import date

import pytest

from eagle_eye.core.calendar import TradingCalendar

CAL = TradingCalendar([date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)])


def test_is_trading_day():
    assert CAL.is_trading_day(date(2026, 12, 25)) is True
    assert CAL.is_trading_day(date(2026, 12, 26)) is False


def test_prev_next_shift():
    assert CAL.prev_trading_day(date(2026, 12, 28)) == date(2026, 12, 25)
    assert CAL.next_trading_day(date(2026, 12, 25)) == date(2026, 12, 28)
    assert CAL.shift(date(2026, 12, 25), 1) == date(2026, 12, 28)
    assert CAL.shift(date(2026, 12, 25), -1) == date(2026, 12, 24)
    assert CAL.shift(date(2026, 12, 25), 0) == date(2026, 12, 25)


def test_between_and_count():
    assert CAL.between(date(2026, 12, 24), date(2026, 12, 28)) == [
        date(2026, 12, 24),
        date(2026, 12, 25),
        date(2026, 12, 28),
    ]
    assert CAL.count_trading_days(date(2026, 12, 24), date(2026, 12, 28)) == 3


def test_out_of_range_raises():
    with pytest.raises(ValueError):
        CAL.prev_trading_day(date(2026, 12, 21))
    with pytest.raises(ValueError):
        CAL.next_trading_day(date(2026, 12, 30))
