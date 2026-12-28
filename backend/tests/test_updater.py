from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from eagle_eye.config import Settings
from eagle_eye.core.data.store import MarketStore
from eagle_eye.core.data.updater import UpdateError, update_daily
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import DataUpdateLog

TZ = ZoneInfo("Asia/Shanghai")
CAL_DATES = [date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)]
SPOT_COLUMNS = [
    "symbol",
    "name",
    "close",
    "pct_chg",
    "open",
    "high",
    "low",
    "pre_close",
    "volume",
    "amount",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "pe_ttm",
    "pb_mrq",
    "is_st",
]


def dt(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=TZ)


def spot_df(rows):
    records = []
    for symbol, pre_close, close, high, open_, name in rows:
        records.append(
            {
                "symbol": symbol,
                "name": name,
                "close": close,
                "pct_chg": round((close / pre_close - 1) * 100, 2),
                "open": open_,
                "high": high,
                "low": min(open_, close),
                "pre_close": pre_close,
                "volume": 100000.0,
                "amount": 1e6,
                "turnover_rate": 2.0,
                "volume_ratio": 1.5,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "is_st": False,
            }
        )
    return pd.DataFrame(records, columns=SPOT_COLUMNS)


class FakeSnap:
    def __init__(self, spot, zt=None, fail_pool=False):
        self._spot = spot
        self._zt = zt if zt is not None else pd.DataFrame()
        self._fail_pool = fail_pool

    def fetch_spot(self):
        return self._spot

    def fetch_zt_pool(self, trade_date):
        if self._fail_pool:
            raise RuntimeError("pool down")
        return self._zt

    def fetch_dt_pool(self, trade_date):
        return pd.DataFrame(columns=["symbol", "seal_amount", "last_seal_time"])

    def fetch_zb_pool(self, trade_date):
        return pd.DataFrame(columns=["symbol", "open_times"])

    def fetch_index_daily(self, symbol, start, end):
        return pd.DataFrame()


def seed_store_with_prev_day(tmp_path, prev_close=10.0, prev_factor=1.5):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    store = MarketStore(tmp_path / "data")
    store.write_calendar(CAL_DATES)
    store.write_stock_meta(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "name": "甲",
                    "board": "主板",
                    "list_date": date(2020, 1, 1),
                    "industry": "电子",
                    "is_st": False,
                    "updated_at": "2026-12-24T17:00:00+08:00",
                }
            ]
        )
    )
    store.write_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "trade_date": date(2026, 12, 24),
                    "open": 9.5,
                    "high": 10.0,
                    "low": 9.5,
                    "close": prev_close,
                    "pre_close": 9.09,
                    "volume": 1e5,
                    "amount": 1e6,
                    "adj_factor": prev_factor,
                    "turnover_rate": 2.0,
                    "volume_ratio": 1.0,
                    "total_mv": 1e10,
                    "circ_mv": 8e9,
                    "pe_ttm": 20.0,
                    "pb_mrq": 2.0,
                    "is_st": False,
                    "trade_status": "交易",
                    "name": "甲",
                }
            ]
        )
    )
    store.write_limit_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "trade_date": date(2026, 12, 24),
                    "name": "甲",
                    "board": "主板",
                    "is_st": False,
                    "list_days": 9999,
                    "close": prev_close,
                    "pct_chg": 10.0,
                    "open": 9.5,
                    "high": 10.0,
                    "low": 9.5,
                    "pre_close": 9.09,
                    "amplitude": 5.0,
                    "volume": 1e5,
                    "amount": 1e6,
                    "turnover_rate": 2.0,
                    "volume_ratio": 1.0,
                    "total_mv": 1e10,
                    "circ_mv": 8e9,
                    "pe_ttm": 20.0,
                    "pb_mrq": 2.0,
                    "industry": "电子",
                    "limit_status": "涨停",
                    "consecutive_boards": 1,
                    "limit_up_price": prev_close,
                    "limit_down_price": 8.18,
                    "zt_count_10d": 1,
                    "seal_amount": None,
                    "first_seal_time": None,
                    "last_seal_time": None,
                    "open_times": None,
                    "zt_stat": None,
                }
            ]
        )
    )
    return store


def test_normal_day_adj_factor_unchanged_and_limits_written(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")])
    update_daily(
        store,
        FakeSnap(snap),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    row = store.read_daily(start=date(2026, 12, 25)).iloc[0]
    assert row.adj_factor == pytest.approx(1.5)
    ld = store.read_limit_daily(date(2026, 12, 25))
    assert ld.iloc[0].limit_status == "涨停" and ld.iloc[0].consecutive_boards == 2


def test_ex_rights_day_updates_adj_factor(tmp_path):
    store = seed_store_with_prev_day(tmp_path, prev_close=10.0, prev_factor=1.5)
    snap = spot_df([("600001.SH", 5.0, 5.5, 5.5, 5.2, "甲")])
    update_daily(
        store,
        FakeSnap(snap),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    row = store.read_daily(start=date(2026, 12, 25)).iloc[0]
    assert row.adj_factor == pytest.approx(3.0)
    ld = store.read_limit_daily(date(2026, 12, 25))
    assert ld.iloc[0].limit_up_price == 5.5


def test_pool_failure_keeps_core_limit_rows_and_warns(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")])
    res = update_daily(
        store,
        FakeSnap(snap, fail_pool=True),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    assert res["warnings"]
    ld = store.read_limit_daily(date(2026, 12, 25))
    assert len(ld) == 1 and ld.iloc[0].limit_status == "涨停"


def test_validation_failure_raises_and_logs(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")] * 10)
    with pytest.raises(UpdateError):
        update_daily(
            store,
            FakeSnap(snap),
            trade_date=date(2026, 12, 25),
            now=dt(2026, 12, 25, 15, 10),
        )
    with SessionLocal() as session:
        logs = session.query(DataUpdateLog).filter(DataUpdateLog.status == "failed").all()
    assert len(logs) == 1


def test_non_trading_day_skips(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    res = update_daily(
        store,
        FakeSnap(spot_df([])),
        trade_date=date(2026, 12, 26),
        now=dt(2026, 12, 26, 10, 0),
    )
    assert res["skipped"] is True


def test_zt_pool_enrichment_and_board_mismatch_warning(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")])
    zt = pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "seal_amount": 1e8,
                "first_seal_time": "09:35:00",
                "last_seal_time": "09:35:00",
                "open_times": 0,
                "zt_stat": "3/2",
                "consecutive_boards": 3,
                "industry": "电子",
            }
        ]
    )
    res = update_daily(
        store,
        FakeSnap(snap, zt=zt),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    ld = store.read_limit_daily(date(2026, 12, 25)).iloc[0]
    assert ld.seal_amount == 1e8 and ld.zt_stat == "3/2"
    assert any("mismatch" in w for w in res["warnings"])


def test_suspended_stock_rows_are_dropped_before_validation(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")])
    suspended = snap.iloc[0].to_dict()
    suspended.update(
        {
            "symbol": "600002.SH",
            "name": "停牌股",
            "close": None,
            "open": None,
            "high": None,
            "low": None,
            "pct_chg": None,
        }
    )
    full = pd.concat([snap, pd.DataFrame([suspended])], ignore_index=True)
    res = update_daily(
        store,
        FakeSnap(full),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    assert res["rows"] == 1
    assert set(store.read_daily(start=date(2026, 12, 25))["symbol"]) == {"600001.SH"}


def test_new_symbol_without_meta_list_date_is_not_misclassified(tmp_path):
    store = seed_store_with_prev_day(tmp_path)
    snap = spot_df([("600009.SH", 10.0, 14.4, 14.4, 12.0, "新股")])
    res = update_daily(
        store,
        FakeSnap(snap),
        trade_date=date(2026, 12, 25),
        now=dt(2026, 12, 25, 15, 10),
        min_rows=1,
    )
    assert res["limit_rows"] == 0
    meta = store.read_stock_meta()
    row = meta[meta["symbol"] == "600009.SH"].iloc[0]
    assert row["list_date"] == date(2026, 12, 25)
