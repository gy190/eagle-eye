from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from eagle_eye.config import Settings
from eagle_eye.core.data.store import MarketStore
from eagle_eye.core.jobs import (
    JobConflictError,
    acquire_market_lock,
    enqueue_job_request,
    process_job_requests,
    recover_stale_jobs,
    release_market_lock,
)
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import DataUpdateLog, JobLock, JobRequest

TZ = ZoneInfo("Asia/Shanghai")
CAL_DATES = [date(2026, 12, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)]


def dt(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=TZ)


@pytest.fixture
def session_factory(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    return SessionLocal


class FakeDailySource:
    def fetch_daily(self, symbol, start, end):
        return pd.DataFrame()


class FakeSnap:
    def __init__(self, spot):
        self._spot = spot

    def fetch_spot(self):
        return self._spot

    def fetch_zt_pool(self, d):
        return pd.DataFrame()

    def fetch_dt_pool(self, d):
        return pd.DataFrame()

    def fetch_zb_pool(self, d):
        return pd.DataFrame()

    def fetch_index_daily(self, symbol, start, end):
        return pd.DataFrame()


def test_market_lock_acquire_release_and_expiry(session_factory):
    s = session_factory()
    t0 = dt(2026, 12, 25, 15, 0)
    assert acquire_market_lock(s, "a", ttl_seconds=60, now=t0) is True
    assert acquire_market_lock(s, "b", ttl_seconds=60, now=t0) is False
    assert acquire_market_lock(s, "b", ttl_seconds=60, now=t0 + timedelta(seconds=61)) is True
    release_market_lock(s, "b")
    assert acquire_market_lock(s, "a", ttl_seconds=60, now=t0 + timedelta(seconds=62)) is True


def test_enqueue_rejects_duplicate_active_request(session_factory):
    s = session_factory()
    r1 = enqueue_job_request(s, "daily_update", {}, "admin")
    with pytest.raises(JobConflictError) as ei:
        enqueue_job_request(s, "daily_update", {}, "admin")
    assert ei.value.existing_id == r1.id


def _seed_update_store(tmp_path):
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
    return store


def _spot_df(n=3000):
    row = {
        "symbol": "600001.SH",
        "name": "甲",
        "close": 11.0,
        "pct_chg": 10.0,
        "open": 10.0,
        "high": 11.0,
        "low": 10.0,
        "pre_close": 10.0,
        "volume": 1e5,
        "amount": 1e6,
        "turnover_rate": 2.0,
        "volume_ratio": 1.0,
        "total_mv": 1e10,
        "circ_mv": 8e9,
        "pe_ttm": 20.0,
        "pb_mrq": 2.0,
        "is_st": False,
    }
    return pd.DataFrame([row] * n)


def test_process_job_requests_runs_update_and_marks_done(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", db_path=tmp_path / "test.db", jwt_secret="x" * 32
    )
    init_db(settings)
    store = _seed_update_store(tmp_path)
    with SessionLocal() as session:
        req = enqueue_job_request(session, "daily_update", {}, "admin")
        rid = req.id
    processed = process_job_requests(
        store, FakeDailySource(), FakeSnap(_spot_df()), now=dt(2026, 12, 25, 15, 20)
    )
    assert processed == 1
    with SessionLocal() as session:
        assert session.get(JobRequest, rid).status == "done"
        assert session.get(JobLock, "market_writer") is None
        logs = session.query(DataUpdateLog).filter(DataUpdateLog.status == "ok").all()
    assert len(logs) == 1


def test_recover_stale_running_jobs(session_factory):
    s = session_factory()
    now = dt(2026, 12, 25, 15, 10)
    req1 = JobRequest(
        job_type="daily_update",
        params_json="{}",
        status="running",
        attempts=0,
        started_at=dt(2026, 12, 25, 15, 0).isoformat(timespec="seconds"),
    )
    s.add(req1)
    s.flush()
    s.add(
        JobLock(
            name="market_writer",
            owner=f"job-{req1.id}",
            acquired_at=dt(2026, 12, 25, 15, 0).isoformat(timespec="seconds"),
            expires_at=dt(2026, 12, 25, 15, 1).isoformat(timespec="seconds"),
        )
    )
    s.commit()
    assert recover_stale_jobs(s, now=now) == 1
    s.refresh(req1)
    assert req1.status == "queued" and req1.attempts == 1
    assert s.get(JobLock, "market_writer") is None

    req2 = JobRequest(
        job_type="daily_update",
        params_json="{}",
        status="running",
        attempts=2,
        started_at=dt(2026, 12, 25, 15, 0).isoformat(timespec="seconds"),
    )
    s.add(req2)
    s.commit()
    assert recover_stale_jobs(s, now=now) == 1
    s.refresh(req2)
    assert req2.status == "failed" and req2.error
