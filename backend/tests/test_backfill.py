import json
from datetime import date

import pandas as pd
import pytest

from eagle_eye.cli import main as cli_main
from eagle_eye.config import Settings
from eagle_eye.core.data.backfill import backfill
from eagle_eye.core.data.store import MarketStore
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import DataUpdateLog

CAL_DATES = [date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)]


class FakeDailySource:
    def fetch_stock_basic(self):
        return pd.DataFrame(
            [
                {
                    "symbol": "600001.SH",
                    "name": "甲",
                    "board": "主板",
                    "list_date": date(2020, 1, 1),
                },
                {
                    "symbol": "600002.SH",
                    "name": "乙",
                    "board": "主板",
                    "list_date": date(2020, 1, 1),
                },
            ]
        )

    def fetch_daily(self, symbol, start, end):
        if symbol == "600002.SH":
            raise RuntimeError("boom")
        rows = [
            (date(2026, 12, 23), 10.0, 10.2, 10.1, 10.0),
            (date(2026, 12, 24), 10.1, 11.11, 11.11, 10.1),
            (date(2026, 12, 25), 11.11, 12.22, 12.22, 11.11),
        ]
        return pd.DataFrame(
            [
                {
                    "symbol": symbol,
                    "trade_date": d,
                    "open": o,
                    "high": h,
                    "low": o,
                    "close": c,
                    "pre_close": pc,
                    "volume": 1e6,
                    "amount": 1e7,
                    "adj_factor": 1.0,
                    "turnover_rate": 5.0,
                    "volume_ratio": 1.0,
                    "total_mv": 1e10,
                    "circ_mv": 8e9,
                    "pe_ttm": 20.0,
                    "pb_mrq": 2.0,
                    "is_st": False,
                    "trade_status": "交易",
                    "name": "甲",
                }
                for d, pc, h, c, o in rows
            ]
        )


class FakeSnapshotSource:
    def fetch_spot(self):
        return pd.DataFrame(columns=["symbol"])

    def fetch_zt_pool(self, d):
        return pd.DataFrame()

    def fetch_dt_pool(self, d):
        return pd.DataFrame()

    def fetch_zb_pool(self, d):
        return pd.DataFrame()

    def fetch_index_daily(self, symbol, start, end):
        return pd.DataFrame()


class FakeCalendarSource:
    def fetch_trade_calendar(self):
        return list(CAL_DATES)


def _setup_db(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    return settings


def test_backfill_writes_store_and_continues_on_failure(tmp_path):
    _setup_db(tmp_path)
    store = MarketStore(tmp_path / "data")
    res = backfill(
        store,
        FakeDailySource(),
        FakeSnapshotSource(),
        FakeCalendarSource(),
        date(2026, 12, 21),
        date(2026, 12, 25),
    )
    assert res["failed"] == ["600002.SH"]
    assert len(store.read_daily()) == 3
    ld = store.read_limit_daily()
    assert set(ld["symbol"]) == {"600001.SH"} and list(ld["consecutive_boards"]) == [1, 2]
    assert store.read_stock_meta().shape[0] == 2
    with SessionLocal() as session:
        logs = session.query(DataUpdateLog).filter(DataUpdateLog.run_type == "backfill").all()
    assert len(logs) == 1 and logs[0].status == "partial"


def test_backfill_is_idempotent(tmp_path):
    _setup_db(tmp_path)
    store = MarketStore(tmp_path / "data")
    args = (
        store,
        FakeDailySource(),
        FakeSnapshotSource(),
        FakeCalendarSource(),
        date(2026, 12, 21),
        date(2026, 12, 25),
    )
    backfill(*args)
    backfill(*args)
    assert len(store.read_daily()) == 3
    assert len(store.read_limit_daily()) == 2


def test_cli_dump_openapi(tmp_path, settings):
    out = tmp_path / "openapi.json"
    assert cli_main(["dump-openapi", "--out", str(out)]) == 0
    spec = json.loads(out.read_text(encoding="utf-8"))
    assert "/api/health" in spec["paths"] and "/api/auth/login" in spec["paths"]


class FakeMetaSource:
    def fetch_trade_calendar(self):
        return list(CAL_DATES)

    def fetch_industry_map(self):
        return pd.DataFrame(columns=["symbol", "industry"])

    def fetch_concept_map(self):
        return pd.DataFrame(columns=["symbol", "concept"])

    def fetch_share_capital(self, symbol):
        return pd.DataFrame(
            [
                {
                    "symbol": symbol,
                    "change_date": date(2020, 1, 1),
                    "total_shares": 1e9,
                    "float_shares": 8e8,
                }
            ]
        )


def test_backfill_with_meta_source_computes_market_cap(tmp_path):
    _setup_db(tmp_path)
    store = MarketStore(tmp_path / "data")
    meta_source = FakeMetaSource()
    backfill(
        store,
        FakeDailySource(),
        FakeSnapshotSource(),
        meta_source,
        date(2026, 12, 21),
        date(2026, 12, 25),
        meta_source=meta_source,
    )
    daily = store.read_daily()
    row = daily[
        (daily["symbol"] == "600001.SH") & (daily["trade_date"] == date(2026, 12, 24))
    ].iloc[0]
    assert row["total_mv"] == pytest.approx(11.11e9)
    assert row["circ_mv"] == pytest.approx(8.888e9)
