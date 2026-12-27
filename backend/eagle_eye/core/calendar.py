from bisect import bisect_left, bisect_right
from datetime import date


class TradingCalendar:
    def __init__(self, dates: list[date]):
        self._dates: list[date] = sorted(set(dates))

    @property
    def dates(self) -> list[date]:
        return list(self._dates)

    def is_trading_day(self, d: date) -> bool:
        i = bisect_left(self._dates, d)
        return i < len(self._dates) and self._dates[i] == d

    def prev_trading_day(self, d: date) -> date:
        i = bisect_left(self._dates, d) - 1
        if i < 0:
            raise ValueError(f"no trading day before {d}")
        return self._dates[i]

    def next_trading_day(self, d: date) -> date:
        i = bisect_right(self._dates, d)
        if i >= len(self._dates):
            raise ValueError(f"no trading day after {d}")
        return self._dates[i]

    def shift(self, d: date, n: int) -> date:
        i = bisect_left(self._dates, d)
        target = i + n
        if target < 0 or target >= len(self._dates):
            raise ValueError(f"shift out of range: {d} {n}")
        return self._dates[target]

    def between(self, start: date, end: date) -> list[date]:
        lo = bisect_left(self._dates, start)
        hi = bisect_right(self._dates, end)
        return self._dates[lo:hi]

    def count_trading_days(self, start: date, end: date) -> int:
        return len(self.between(start, end))
