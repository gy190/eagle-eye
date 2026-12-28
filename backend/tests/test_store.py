from datetime import date

import pandas as pd
import pytest

from eagle_eye.core.data.store import MarketStore
from eagle_eye.schemas import LimitQuery


def make_limit_rows():
    return pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "trade_date": date(2026, 12, 25),
                "name": "甲",
                "board": "主板",
                "is_st": False,
                "list_days": 100,
                "close": 11.0,
                "pct_chg": 10.0,
                "open": 10.2,
                "high": 11.0,
                "low": 10.1,
                "pre_close": 10.0,
                "amplitude": 9.0,
                "volume": 1e6,
                "amount": 1e7,
                "turnover_rate": 5.0,
                "volume_ratio": 2.0,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "industry": "电子",
                "limit_status": "涨停",
                "consecutive_boards": 3,
                "limit_up_price": 11.0,
                "limit_down_price": 9.0,
                "zt_count_10d": 3,
                "seal_amount": 1e8,
                "first_seal_time": "09:35:00",
                "last_seal_time": "09:35:00",
                "open_times": 0,
                "zt_stat": "5/3",
            },
            {
                "symbol": "300001.SZ",
                "trade_date": date(2026, 12, 25),
                "name": "乙",
                "board": "创业板",
                "is_st": False,
                "list_days": 50,
                "close": 12.0,
                "pct_chg": 20.0,
                "open": 10.5,
                "high": 12.0,
                "low": 10.4,
                "pre_close": 10.0,
                "amplitude": 16.0,
                "volume": 2e6,
                "amount": 2e7,
                "turnover_rate": 8.0,
                "volume_ratio": 3.0,
                "total_mv": 5e9,
                "circ_mv": 5e9,
                "pe_ttm": None,
                "pb_mrq": None,
                "industry": "计算机",
                "limit_status": "涨停",
                "consecutive_boards": 2,
                "limit_up_price": 12.0,
                "limit_down_price": 8.0,
                "zt_count_10d": 2,
                "seal_amount": 5e7,
                "first_seal_time": None,
                "last_seal_time": None,
                "open_times": 1,
                "zt_stat": None,
            },
            {
                "symbol": "600002.SH",
                "trade_date": date(2026, 12, 25),
                "name": "丙",
                "board": "主板",
                "is_st": False,
                "list_days": 200,
                "close": 9.0,
                "pct_chg": -10.0,
                "open": 10.0,
                "high": 10.1,
                "low": 9.0,
                "pre_close": 10.0,
                "amplitude": 11.0,
                "volume": 1e6,
                "amount": 9e6,
                "turnover_rate": 3.0,
                "volume_ratio": 1.0,
                "total_mv": 3e9,
                "circ_mv": 3e9,
                "pe_ttm": None,
                "pb_mrq": None,
                "industry": "电子",
                "limit_status": "跌停",
                "consecutive_boards": 0,
                "limit_up_price": 11.0,
                "limit_down_price": 9.0,
                "zt_count_10d": 0,
                "seal_amount": None,
                "first_seal_time": None,
                "last_seal_time": None,
                "open_times": None,
                "zt_stat": None,
            },
        ]
    )


def test_empty_store_queries_do_not_raise(tmp_path):
    s = MarketStore(tmp_path / "data")
    rows, total = s.query_limit_stocks(LimitQuery())
    assert rows == [] and total == 0
    assert s.latest_daily_date() is None
    assert s.list_limit_dates() == []
    assert s.query_limit_summary(date(2026, 12, 25))["limit_up_count"] == 0
    assert s.last_boards_before(date(2026, 12, 28)) == {}


def test_write_and_query_filters_sort_pagination(tmp_path):
    s = MarketStore(tmp_path / "data")
    s.write_limit_daily(make_limit_rows())
    s.write_stock_concepts(pd.DataFrame({"symbol": ["600001.SH"], "concept": ["芯片"]}))
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026, 12, 25), kind="up"))
    assert total == 2 and [r["symbol"] for r in rows] == ["600001.SH", "300001.SZ"]
    rows, total = s.query_limit_stocks(
        LimitQuery(trade_date=date(2026, 12, 25), kind="consecutive", min_boards=3)
    )
    assert [r["symbol"] for r in rows] == ["600001.SH"]
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026, 12, 25), concept="芯片"))
    assert [r["symbol"] for r in rows] == ["600001.SH"]
    rows, total = s.query_limit_stocks(
        LimitQuery(
            trade_date=date(2026, 12, 25), sort_by="amount", order="asc", page=1, page_size=1
        )
    )
    assert total == 3 and rows[0]["symbol"] == "600002.SH"
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026, 12, 25), keyword="乙"))
    assert [r["symbol"] for r in rows] == ["300001.SZ"]


def test_summary_ladder(tmp_path):
    s = MarketStore(tmp_path / "data")
    s.write_limit_daily(make_limit_rows())
    summary = s.query_limit_summary(date(2026, 12, 25))
    assert summary["limit_up_count"] == 2 and summary["limit_down_count"] == 1
    assert summary["max_boards"] == 3
    assert [x["boards"] for x in summary["ladder"]] == [3, 2]


def test_kline_adjust(tmp_path):
    s = MarketStore(tmp_path / "data")
    daily = pd.DataFrame(
        {
            "symbol": ["600001.SH"] * 2,
            "trade_date": [date(2026, 12, 24), date(2026, 12, 25)],
            "open": [10.0, 11.0],
            "high": [10.0, 11.0],
            "low": [10.0, 11.0],
            "close": [10.0, 11.0],
            "pre_close": [9.5, 10.0],
            "volume": [1e5, 1e5],
            "amount": [1e6, 1e6],
            "adj_factor": [1.0, 2.0],
        }
    )
    s.write_daily(daily)
    qfq = s.query_kline("600001.SH", adjust="qfq")
    assert qfq[0]["close"] == pytest.approx(5.0) and qfq[1]["close"] == pytest.approx(11.0)
    none = s.query_kline("600001.SH", adjust="none")
    assert none[0]["close"] == pytest.approx(10.0)
    hfq = s.query_kline("600001.SH", adjust="hfq")
    assert hfq[0]["close"] == pytest.approx(10.0) and hfq[1]["close"] == pytest.approx(22.0)


def test_write_daily_upserts_and_list_dates(tmp_path):
    s = MarketStore(tmp_path / "data")
    s.write_daily(
        pd.DataFrame(
            {
                "symbol": ["600001.SH"],
                "trade_date": [date(2026, 12, 24)],
                "open": [10.0],
                "high": [10.0],
                "low": [10.0],
                "close": [10.0],
                "pre_close": [9.5],
                "volume": [1e5],
                "amount": [1e6],
                "adj_factor": [1.0],
            }
        )
    )
    s.write_limit_daily(make_limit_rows())
    assert s.latest_daily_date() == date(2026, 12, 24)
    assert s.list_limit_dates() == ["2026-12-25"]
    assert s.last_boards_before(date(2026, 12, 28)) == {"600001.SH": 3, "300001.SZ": 2}


def test_kline_includes_limit_status(tmp_path):
    s = MarketStore(tmp_path / "data")
    daily = pd.DataFrame(
        {
            "symbol": ["600001.SH"] * 2,
            "trade_date": [date(2026, 12, 24), date(2026, 12, 25)],
            "open": [10.0, 11.0],
            "high": [10.0, 11.0],
            "low": [10.0, 11.0],
            "close": [10.0, 11.0],
            "pre_close": [9.5, 10.0],
            "volume": [1e5, 1e5],
            "amount": [1e6, 1e6],
            "adj_factor": [1.0, 1.0],
        }
    )
    s.write_daily(daily)
    s.write_limit_daily(
        pd.DataFrame(
            [{"symbol": "600001.SH", "trade_date": date(2026, 12, 25), "limit_status": "涨停"}]
        )
    )
    items = s.query_kline("600001.SH", adjust="none")
    assert items[0]["limit_status"] is None and items[1]["limit_status"] == "涨停"


def test_kline_skips_rows_with_missing_prices(tmp_path):
    s = MarketStore(tmp_path / "data")
    daily = pd.DataFrame(
        {
            "symbol": ["600001.SH", "600001.SH"],
            "trade_date": [date(2026, 12, 24), date(2026, 12, 25)],
            "open": [float("nan"), 11.0],
            "high": [float("nan"), 11.0],
            "low": [float("nan"), 11.0],
            "close": [float("nan"), 11.0],
            "pre_close": [10.0, 10.0],
            "volume": [0.0, 1e5],
            "amount": [0.0, 1e6],
            "adj_factor": [1.0, 1.0],
        }
    )
    s.write_daily(daily)
    items = s.query_kline("600001.SH", adjust="none")
    assert len(items) == 1 and items[0]["trade_date"] == "2026-12-25"
