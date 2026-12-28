from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from eagle_eye.config import Settings
from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.data.meta_refresh import refresh_meta
from eagle_eye.core.data.store import MarketStore
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import DataUpdateLog
from eagle_eye.scheduler import catch_up, create_scheduler, find_missing_days

TZ = ZoneInfo("Asia/Shanghai")
CAL = TradingCalendar([date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)])


def dt(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=TZ)


class FakeDailySource:
    def fetch_stock_basic(self):
        return pd.DataFrame(
            [
                {
                    "symbol": "600999.SH",
                    "name": "新甲",
                    "board": "主板",
                    "list_date": date(2026, 12, 20),
                }
            ]
        )

    def fetch_daily(self, symbol, start, end):
        day = start
        if day == date(2026, 12, 24):
            pre_close, high, close, open_ = 10.0, 11.0, 11.0, 10.2
        else:
            pre_close, high, close, open_ = 10.0, 10.2, 10.1, 10.0
        return pd.DataFrame(
            [
                {
                    "symbol": symbol,
                    "trade_date": day,
                    "open": open_,
                    "high": high,
                    "low": min(open_, close),
                    "close": close,
                    "pre_close": pre_close,
                    "volume": 1e5,
                    "amount": 1e6,
                    "adj_factor": 1.0,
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


class FakeSnap:
    def fetch_spot(self):
        return pd.DataFrame()

    def fetch_zt_pool(self, d):
        return pd.DataFrame()

    def fetch_dt_pool(self, d):
        return pd.DataFrame()

    def fetch_zb_pool(self, d):
        return pd.DataFrame()

    def fetch_index_daily(self, symbol, start, end):
        return pd.DataFrame()


class FakeAkshare:
    def fetch_industry_map(self):
        return pd.DataFrame([{"symbol": "600999.SH", "industry": "电子"}])

    def fetch_concept_map(self):
        return pd.DataFrame([{"symbol": "600999.SH", "concept": "芯片"}])

    def fetch_trade_calendar(self):
        return [date(2026, 12, 21) + timedelta(days=i) for i in range(101)]

    def fetch_share_capital(self, symbol):
        return pd.DataFrame(columns=["symbol", "change_date", "total_shares", "float_shares"])


def _setup(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    return settings


def _write_log(day: date, status: str):
    with SessionLocal() as session:
        session.add(
            DataUpdateLog(
                run_date=day.isoformat(),
                run_type="daily_update",
                status=status,
                started_at=day.isoformat() + "T15:10:00+08:00",
                finished_at=day.isoformat() + "T15:12:00+08:00",
            )
        )
        session.commit()


def _seed(tmp_path):
    _setup(tmp_path)
    store = MarketStore(tmp_path / "data")
    store.write_calendar(CAL.dates)
    store.write_stock_meta(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "name": "甲",
                    "board": "主板",
                    "list_date": date(2020, 1, 1),
                    "industry": "旧行业",
                    "is_st": False,
                    "updated_at": "2026-12-20T17:00:00+08:00",
                }
            ]
        )
    )
    _write_log(date(2026, 12, 21), "ok")
    _write_log(date(2026, 12, 22), "ok")
    _write_log(date(2026, 12, 25), "ok")
    return store


def test_find_missing_days(tmp_path):
    store = _seed(tmp_path)
    missing = find_missing_days(store, CAL, now=dt(2026, 12, 28, 8, 30))
    assert missing == [date(2026, 12, 23), date(2026, 12, 24)]


def test_catch_up_fills_each_missing_day(tmp_path):
    store = _seed(tmp_path)
    res = catch_up(store, FakeDailySource(), FakeSnap(), now=dt(2026, 12, 28, 8, 30))
    assert res["filled"] == ["2026-12-23", "2026-12-24"]
    assert store.latest_daily_date() == date(2026, 12, 24)


def test_scheduler_job_ids_and_times(settings):
    sched = create_scheduler(settings)
    jobs = {j.id: j for j in sched.get_jobs()}
    expected = {
        "daily_update",
        "daily_update_retry_1",
        "daily_update_retry_2",
        "daily_update_retry_3",
        "realtime_poll",
        "job_requests",
        "meta_refresh",
        "share_capital_refresh",
        "meta_refresh_retry",
        "share_capital_retry",
        "catch_up",
    }
    assert expected <= set(jobs)
    assert str(jobs["daily_update"].trigger.fields[5]) == "15"
    assert str(jobs["daily_update"].trigger.fields[6]) == "10"


def test_refresh_meta_adds_new_stock_and_extends_calendar(tmp_path):
    store = _seed(tmp_path)
    res = refresh_meta(store, FakeDailySource(), FakeAkshare(), now=dt(2026, 12, 25, 17, 30))
    assert res["new_symbols"] == ["600999.SH"]
    meta = store.read_stock_meta()
    new_row = meta[meta["symbol"] == "600999.SH"].iloc[0]
    assert new_row["list_date"] == date(2026, 12, 20)
    assert new_row["industry"] == "电子"
    assert "600001.SH" in set(meta["symbol"])
    assert store.read_calendar().dates[-1] == date(2027, 3, 31)
    concepts = store.read_stock_concepts()
    assert len(concepts) == 1 and concepts.iloc[0]["concept"] == "芯片"
    res2 = refresh_meta(store, FakeDailySource(), FakeAkshare(), now=dt(2026, 12, 25, 17, 31))
    assert res2["new_symbols"] == []


def _daily_row(day, symbol="600001.SH"):
    return {
        "symbol": symbol,
        "trade_date": day,
        "open": 10.0,
        "high": 10.2,
        "low": 9.9,
        "close": 10.1,
        "pre_close": 10.0,
        "volume": 1e5,
        "amount": 1e6,
        "adj_factor": 1.0,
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


class FailingDailySource:
    def fetch_daily(self, symbol, start, end):
        raise RuntimeError("down")


def test_find_missing_days_skips_days_present_in_daily(tmp_path):
    store = _seed(tmp_path)
    store.write_daily(
        pd.DataFrame([_daily_row(date(2026, 12, 23)), _daily_row(date(2026, 12, 24))])
    )
    assert find_missing_days(store, CAL, now=dt(2026, 12, 28, 8, 30)) == []


def test_catch_up_all_failed_is_not_marked_ok(tmp_path):
    store = _seed(tmp_path)
    res = catch_up(store, FailingDailySource(), FakeSnap(), now=dt(2026, 12, 28, 8, 30))
    assert res["filled"] == []
    assert res["failed"] == ["2026-12-23", "2026-12-24"]
    assert find_missing_days(store, CAL, now=dt(2026, 12, 28, 8, 30)) == [
        date(2026, 12, 23),
        date(2026, 12, 24),
    ]
