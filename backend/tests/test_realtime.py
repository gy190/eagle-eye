from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from eagle_eye.config import Settings
from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.data.realtime import (
    build_realtime_pool,
    get_realtime_status,
    load_realtime_pool,
    poll_once,
)
from eagle_eye.core.data.store import MarketStore
from eagle_eye.core.timeutil import is_poll_window
from eagle_eye.db import init_db

TZ = ZoneInfo("Asia/Shanghai")
CAL = TradingCalendar([date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)])


def dt(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=TZ)


def spot_df(rows):
    records = []
    for r in rows:
        pre_close = r["pre_close"]
        last = r["last"]
        high = r["high"]
        records.append(
            {
                "symbol": r["symbol"],
                "name": r["name"],
                "close": last,
                "pct_chg": round((last / pre_close - 1) * 100, 2),
                "open": pre_close,
                "high": high,
                "low": min(pre_close, last),
                "pre_close": pre_close,
                "volume": 1e6,
                "amount": 1e7,
                "turnover_rate": 5.0,
                "volume_ratio": 2.0,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "is_st": "ST" in r["name"],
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


def _snap():
    return spot_df(
        [
            {"symbol": "600001.SH", "last": 11.0, "high": 11.0, "pre_close": 10.0, "name": "甲"},
            {"symbol": "600002.SH", "last": 10.8, "high": 11.0, "pre_close": 10.0, "name": "乙"},
            {"symbol": "600003.SH", "last": 9.0, "high": 9.5, "pre_close": 10.0, "name": "丙"},
            {"symbol": "600004.SH", "last": 20.0, "high": 20.0, "pre_close": 10.0, "name": "丁"},
        ]
    )


def _meta():
    return meta_rows(
        [
            ("600001.SH", "主板", date(2020, 1, 1)),
            ("600002.SH", "主板", date(2020, 1, 1)),
            ("600003.SH", "主板", date(2020, 1, 1)),
            ("600004.SH", "主板", date(2026, 12, 24)),
        ]
    )


class FakeSnap:
    def __init__(self, snap):
        self._snap = snap

    def fetch_spot(self):
        return self._snap


def test_build_realtime_pool_sealed_broken_and_new_stock():
    pool = build_realtime_pool(_snap(), {"600001.SH": 2}, _meta(), CAL, date(2026, 12, 25))
    got = {r.symbol: r for r in pool.itertuples()}
    assert set(got) == {"600001.SH", "600002.SH", "600003.SH"}
    assert got["600001.SH"].limit_status == "涨停" and got["600001.SH"].consecutive_boards == 3
    assert got["600002.SH"].limit_status == "炸板" and got["600002.SH"].consecutive_boards == 0
    assert got["600003.SH"].limit_status == "跌停"


def _seed(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    store = MarketStore(tmp_path / "data")
    store.write_calendar(CAL.dates)
    store.write_stock_meta(_meta())
    store.write_limit_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "trade_date": date(2026, 12, 24),
                    "limit_status": "涨停",
                    "consecutive_boards": 2,
                }
            ]
        )
    )
    return store


def test_poll_once_upserts_and_status_modes(tmp_path):
    store = _seed(tmp_path)
    n = poll_once(store, FakeSnap(_snap()), now=dt(2026, 12, 25, 10, 0))
    assert n == 3
    pool = load_realtime_pool(store, now=dt(2026, 12, 25, 10, 0, 20))
    assert len(pool) == 3
    assert get_realtime_status(store, now=dt(2026, 12, 25, 10, 0, 20))["mode"] == "realtime"
    assert get_realtime_status(store, now=dt(2026, 12, 25, 15, 30))["mode"] == "closed"
    store.write_daily(pd.DataFrame({"symbol": ["600001.SH"], "trade_date": [date(2026, 12, 25)]}))
    assert get_realtime_status(store, now=dt(2026, 12, 25, 15, 30))["mode"] == "final"
    assert get_realtime_status(store, now=dt(2026, 12, 26, 10, 0))["mode"] == "closed"


def test_poll_window_boundaries():
    assert is_poll_window(dt(2026, 12, 25, 9, 25), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 9, 24), CAL) is False
    assert is_poll_window(dt(2026, 12, 25, 11, 35), CAL) is True
    assert is_poll_window(dt(2026, 12, 25, 12, 30), CAL) is False
    assert is_poll_window(dt(2026, 12, 26, 10, 0), CAL) is False


def test_unknown_new_symbol_without_list_date_skipped():
    snap = spot_df(
        [{"symbol": "600009.SH", "last": 14.4, "high": 14.4, "pre_close": 10.0, "name": "新股"}]
    )
    empty_meta = pd.DataFrame(columns=["symbol", "name", "board", "list_date", "industry"])
    pool = build_realtime_pool(snap, {}, empty_meta, CAL, date(2026, 12, 25))
    assert pool.empty


def test_empty_store_status_is_not_final(tmp_path):
    store = _seed(tmp_path)
    st = get_realtime_status(store, now=dt(2026, 12, 25, 15, 30))
    assert st["mode"] == "closed" and st["trade_date"] is None
