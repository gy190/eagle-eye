from decimal import ROUND_HALF_UP, Decimal

from eagle_eye.core.symbols import board_of

_CENT = Decimal("0.01")
_EPS = 0.005


def limit_pct(symbol: str, is_st: bool, list_days: int) -> float | None:
    board = board_of(symbol)
    no_limit_days = 1 if board == "北交所" else 5
    if list_days <= no_limit_days:
        return None
    if board in ("创业板", "科创板"):
        return 0.20
    if board == "北交所":
        return 0.30
    return 0.05 if is_st else 0.10


def _round_price(value: Decimal) -> float:
    return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def limit_prices(pre_close: float, pct: float) -> tuple[float, float]:
    base = Decimal(str(pre_close))
    p = Decimal(str(pct))
    up = _round_price(base * (Decimal(1) + p))
    down = _round_price(base * (Decimal(1) - p))
    return up, down


def classify_bar(high: float, close: float, pre_close: float, pct: float | None) -> str | None:
    if pct is None:
        return None
    up, down = limit_prices(pre_close, pct)
    if close >= up - _EPS:
        return "涨停"
    if close <= down + _EPS:
        return "跌停"
    if high >= up - _EPS and close < up - _EPS:
        return "炸板"
    return None


def classify_quote(last: float, high: float, pre_close: float, pct: float | None) -> str | None:
    if pct is None:
        return None
    up, down = limit_prices(pre_close, pct)
    if last >= up - _EPS:
        return "涨停"
    if last <= down + _EPS:
        return "跌停"
    if high >= up - _EPS and last < up - _EPS:
        return "炸板"
    return None


def next_consecutive_boards(prev: int, status: str | None) -> int:
    if status == "涨停":
        return prev + 1
    return 0
