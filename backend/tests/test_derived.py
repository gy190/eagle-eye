from datetime import date

import pandas as pd
import pytest

from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.data.derived import compute_limit_daily

CAL = TradingCalendar([date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)])


def daily_rows(rows):
    records = []
    for item in rows:
        symbol, trade_date, pre_close, high, close, open_ = item[:6]
        is_st = item[6] if len(item) > 6 else False
        records.append(
            {
                "symbol": symbol,
                "trade_date": trade_date,
                "open": open_,
                "high": high,
                "low": min(open_, close),
                "close": close,
                "pre_close": pre_close,
                "volume": 1e6,
                "amount": 1e7,
                "adj_factor": 1.0,
                "turnover_rate": 5.0,
                "volume_ratio": 1.0,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "is_st": is_st,
                "trade_status": "交易",
                "name": symbol,
            }
        )
    return pd.DataFrame(records)


def meta_rows(rows):
    return pd.DataFrame(
        [
            {"symbol": s, "name": s, "board": b, "list_date": ld, "industry": "测试"}
            for s, b, ld in rows
        ]
    )


def test_consecutive_boards_and_break():
    df = daily_rows(
        [
            ("600001.SH", date(2026, 12, 21), 10.0, 11.0, 11.0, 10.0),
            ("600001.SH", date(2026, 12, 22), 11.0, 12.1, 12.1, 11.0),
            ("600001.SH", date(2026, 12, 23), 12.1, 13.31, 12.8, 12.1),
            ("600001.SH", date(2026, 12, 24), 12.8, 12.9, 12.7, 12.8),
            ("600001.SH", date(2026, 12, 25), 12.7, 13.97, 13.97, 12.7),
        ]
    )
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020, 1, 1))]), CAL)
    by_date = {r.trade_date: r for r in out.itertuples()}
    assert by_date[date(2026, 12, 21)].consecutive_boards == 1
    assert by_date[date(2026, 12, 22)].consecutive_boards == 2
    assert by_date[date(2026, 12, 23)].limit_status == "炸板"
    assert date(2026, 12, 24) not in by_date
    assert by_date[date(2026, 12, 25)].consecutive_boards == 1


def test_suspension_breaks_streak():
    df = daily_rows(
        [
            ("600001.SH", date(2026, 12, 22), 10.0, 11.0, 11.0, 10.0),
            ("600001.SH", date(2026, 12, 24), 11.0, 12.1, 12.1, 11.0),
        ]
    )
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020, 1, 1))]), CAL)
    assert list(out.consecutive_boards) == [1, 1]


def test_initial_boards_continues_streak():
    df = daily_rows([("600001.SH", date(2026, 12, 25), 10.0, 11.0, 11.0, 10.0)])
    out = compute_limit_daily(
        df,
        meta_rows([("600001.SH", "主板", date(2020, 1, 1))]),
        CAL,
        initial_boards={"600001.SH": 4},
    )
    assert out.iloc[0].consecutive_boards == 5


def test_board_rules_st_and_new_stock():
    df = daily_rows(
        [
            ("300001.SZ", date(2026, 12, 25), 10.0, 12.0, 12.0, 10.0),
            ("600002.SH", date(2026, 12, 25), 10.0, 10.5, 10.5, 10.0, True),
            ("600003.SH", date(2026, 12, 25), 10.0, 20.0, 20.0, 10.0),
            ("830799.BJ", date(2026, 12, 25), 10.0, 13.0, 13.0, 10.0),
        ]
    )
    meta = meta_rows(
        [
            ("300001.SZ", "创业板", date(2020, 1, 1)),
            ("600002.SH", "主板", date(2020, 1, 1)),
            ("600003.SH", "主板", date(2026, 12, 23)),
            ("830799.BJ", "北交所", date(2020, 1, 1)),
        ]
    )
    out = compute_limit_daily(df, meta, CAL)
    got = {r.symbol: r for r in out.itertuples()}
    assert set(got) == {"300001.SZ", "600002.SH", "830799.BJ"}
    assert got["600002.SH"].limit_status == "涨停" and got["600002.SH"].limit_up_price == 10.5
    assert got["300001.SZ"].limit_up_price == 12.0


def test_zt_count_10d_and_amplitude():
    df = daily_rows(
        [
            ("600001.SH", date(2026, 12, 22), 10.0, 11.0, 11.0, 10.0),
            ("600001.SH", date(2026, 12, 25), 10.0, 11.0, 11.0, 10.0),
        ]
    )
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020, 1, 1))]), CAL)
    assert list(out.zt_count_10d) == [1, 2]
    assert out.iloc[0].amplitude == pytest.approx((11.0 - 10.0) / 10.0 * 100)


def test_missing_list_date_is_skipped_not_mature():
    df = daily_rows([("600001.SH", date(2026, 12, 25), 10.0, 11.0, 11.0, 10.0)])
    meta = pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "name": "甲",
                "board": "主板",
                "list_date": None,
                "industry": "测试",
            }
        ]
    )
    out = compute_limit_daily(df, meta, CAL)
    assert out.empty


def test_initial_boards_not_applied_after_suspension_at_window_start():
    df = pd.concat(
        [
            daily_rows([("600001.SH", date(2026, 12, 25), 10.0, 11.0, 11.0, 10.0)]),
            daily_rows([("600002.SH", date(2026, 12, 24), 10.0, 10.2, 10.1, 10.0)]),
        ],
        ignore_index=True,
    )
    meta = meta_rows(
        [("600001.SH", "主板", date(2020, 1, 1)), ("600002.SH", "主板", date(2020, 1, 1))]
    )
    out = compute_limit_daily(df, meta, CAL, initial_boards={"600001.SH": 4})
    row = out[out["symbol"] == "600001.SH"].iloc[0]
    assert row["consecutive_boards"] == 1
