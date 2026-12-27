from eagle_eye.core.limit_rules import (
    classify_bar,
    classify_quote,
    limit_pct,
    limit_prices,
    next_consecutive_boards,
)


def test_limit_pct_by_board_and_st():
    assert limit_pct("600000.SH", False, 100) == 0.10
    assert limit_pct("600000.SH", True, 100) == 0.05
    assert limit_pct("300750.SZ", False, 100) == 0.20
    assert limit_pct("300750.SZ", True, 100) == 0.20
    assert limit_pct("688981.SH", False, 100) == 0.20
    assert limit_pct("830799.BJ", False, 100) == 0.30


def test_new_stock_no_limit_period():
    assert limit_pct("600000.SH", False, 5) is None
    assert limit_pct("600000.SH", False, 6) == 0.10
    assert limit_pct("300750.SZ", False, 5) is None
    assert limit_pct("830799.BJ", False, 1) is None
    assert limit_pct("830799.BJ", False, 2) == 0.30


def test_limit_prices_rounding_half_up():
    assert limit_prices(10.05, 0.10) == (11.06, 9.05)
    assert limit_prices(7.77, 0.10) == (8.55, 6.99)


def test_classify_bar_boundaries():
    assert classify_bar(11.00, 11.00, 10.00, 0.10) == "涨停"
    assert classify_bar(10.50, 11.00, 10.00, 0.10) == "涨停"
    assert classify_bar(9.00, 9.00, 10.00, 0.10) == "跌停"
    assert classify_bar(11.00, 10.80, 10.00, 0.10) == "炸板"
    assert classify_bar(10.50, 10.20, 10.00, 0.10) is None
    assert classify_bar(15.00, 15.00, 10.00, None) is None


def test_classify_quote():
    assert classify_quote(11.00, 11.00, 10.00, 0.10) == "涨停"
    assert classify_quote(10.80, 11.00, 10.00, 0.10) == "炸板"
    assert classify_quote(9.00, 9.50, 10.00, 0.10) == "跌停"
    assert classify_quote(10.20, 10.50, 10.00, 0.10) is None


def test_consecutive_boards():
    assert next_consecutive_boards(0, "涨停") == 1
    assert next_consecutive_boards(2, "涨停") == 3
    assert next_consecutive_boards(3, "炸板") == 0
    assert next_consecutive_boards(3, None) == 0
