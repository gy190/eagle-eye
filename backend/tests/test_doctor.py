from datetime import date, time, timedelta

import pandas as pd

from eagle_eye.cli import main as cli_main
from eagle_eye.config import Settings
from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.data.doctor import run_doctor
from eagle_eye.core.data.store import DATA_SCHEMA_VERSION, MarketStore
from eagle_eye.core.timeutil import now_cn
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import AppSetting, RealtimePool


def _test_settings(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    return settings


def _calendar_dates():
    today = now_cn().date()
    return [today - timedelta(days=i) for i in range(9, -1, -1)]


def _last_completed(cal):
    local = now_cn()
    today = local.date()
    if cal.is_trading_day(today) and local.time() >= time(15, 10):
        return today
    try:
        return cal.prev_trading_day(today)
    except ValueError:
        return cal.dates[-1]


def seed_complete_store(tmp_path, duplicate=False):
    settings = _test_settings(tmp_path)
    store = MarketStore(tmp_path / "data")
    dates = _calendar_dates()
    cal = TradingCalendar(dates)
    store.write_calendar(dates)
    last = _last_completed(cal)
    daily = pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "trade_date": last,
                "open": 10.0,
                "high": 10.5,
                "low": 9.9,
                "close": 10.2,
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
        ]
    )
    store.write_daily(daily)
    store.write_limit_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "trade_date": last,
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
                    "limit_up_price": 11.0,
                    "limit_down_price": 9.0,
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
                    "updated_at": now_cn().isoformat(timespec="seconds"),
                }
            ]
        )
    )
    if duplicate:
        path = store.daily_dir / f"{last.year}.parquet"
        raw = pd.read_parquet(path)
        pd.concat([raw, raw], ignore_index=True).to_parquet(path, index=False)
    with SessionLocal() as session:
        session.merge(AppSetting(key="data_schema_version", value_json=str(DATA_SCHEMA_VERSION)))
        session.merge(
            RealtimePool(
                id=1,
                trade_date=last.isoformat(),
                updated_at=now_cn().isoformat(timespec="seconds"),
                rows_json="[]",
            )
        )
        session.commit()
    return store, settings


def test_doctor_empty_store_reports_failures(tmp_path):
    settings = _test_settings(tmp_path)
    res = {r.name: r for r in run_doctor(MarketStore(tmp_path / "data"), settings)}
    assert res["calendar"].status == "FAIL"
    assert res["daily"].status == "FAIL"


def test_doctor_healthy_store_passes(tmp_path):
    store, settings = seed_complete_store(tmp_path)
    res = run_doctor(store, settings)
    assert all(r.status == "PASS" for r in res), [(r.name, r.status, r.detail) for r in res]


def test_doctor_detects_duplicate_rows(tmp_path):
    store, settings = seed_complete_store(tmp_path, duplicate=True)
    res = {r.name: r for r in run_doctor(store, settings)}
    assert res["duplicates"].status == "FAIL"


def test_doctor_cli_exit_code(settings):
    assert cli_main(["doctor"]) == 1


def test_doctor_missing_db_does_not_create_file(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "missing.db", jwt_secret="x" * 32
    )
    res = {r.name: r for r in run_doctor(MarketStore(tmp_path / "data"), settings)}
    assert not settings.db_path.exists()
    assert res["sqlite_integrity"].status == "FAIL"


def test_cli_poll_realtime_binds_session(settings, monkeypatch):
    import pandas as pd

    class FakeSnap:
        def fetch_spot(self):
            return pd.DataFrame()

    monkeypatch.setattr("eagle_eye.cli._make_snapshot_source", lambda: FakeSnap())
    monkeypatch.setattr(
        "eagle_eye.core.data.realtime.now_cn",
        lambda: __import__("datetime").datetime(
            2026,
            12,
            28,
            10,
            0,
            tzinfo=__import__("datetime").timezone(__import__("datetime").timedelta(hours=8)),
        ),
    )
    assert cli_main(["poll-realtime", "--once"]) == 0
