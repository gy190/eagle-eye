from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

import duckdb
from sqlalchemy import text
from sqlalchemy.orm import Session

from eagle_eye.config import Settings
from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.data.store import DATA_SCHEMA_VERSION, MarketStore
from eagle_eye.core.timeutil import now_cn
from eagle_eye.db import make_engine
from eagle_eye.models import AppSetting, RealtimePool

logger = logging.getLogger(__name__)

Status = Literal["PASS", "WARN", "FAIL"]


@dataclass
class CheckResult:
    name: str
    status: Status
    detail: str


def _latest_completed(calendar: TradingCalendar) -> date | None:
    local: datetime = now_cn()
    today = local.date()
    cal_dates = calendar.dates
    if not cal_dates:
        return None
    if calendar.is_trading_day(today) and local.time() >= time(15, 10):
        return today
    try:
        return calendar.prev_trading_day(today)
    except ValueError:
        return cal_dates[-1]


@contextmanager
def _db_session(settings: Settings) -> Iterator[Session | None]:
    if not settings.db_path.is_file():
        yield None
        return
    engine = make_engine(settings.db_path)
    session = Session(bind=engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _check_calendar(store: MarketStore) -> CheckResult:
    dates = store.read_calendar().dates
    if not dates:
        return CheckResult("calendar", "FAIL", "calendar.parquet missing or empty")
    return CheckResult("calendar", "PASS", f"{len(dates)} days, {dates[0]}..{dates[-1]}")


def _check_table(store: MarketStore, base_dir, required: list[str], name: str) -> CheckResult:
    glob = store._glob(base_dir)
    if glob is None:
        return CheckResult(name, "FAIL", f"{base_dir.name} parquet missing")
    with duckdb.connect() as con:
        desc = con.execute("SELECT * FROM read_parquet(?) LIMIT 0", [glob]).description
        cols = [d[0] for d in desc]
        missing = [c for c in required if c not in cols]
        if missing:
            return CheckResult(name, "FAIL", f"missing columns: {', '.join(missing)}")
        rows = con.execute("SELECT COUNT(*) FROM read_parquet(?)", [glob]).fetchone()[0]
    if int(rows) == 0:
        return CheckResult(name, "FAIL", "no rows")
    return CheckResult(name, "PASS", f"{int(rows)} rows")


def _check_duplicates(store: MarketStore) -> CheckResult:
    total = 0
    for base in (store.daily_dir, store.limit_dir):
        glob = store._glob(base)
        if glob is None:
            continue
        with duckdb.connect() as con:
            n = con.execute(
                "SELECT COUNT(*) FROM (SELECT symbol, trade_date FROM read_parquet(?) "
                "GROUP BY 1, 2 HAVING COUNT(*) > 1)",
                [glob],
            ).fetchone()[0]
        total += int(n)
    if total > 0:
        return CheckResult("duplicates", "FAIL", f"{total} duplicate (symbol, trade_date) keys")
    return CheckResult("duplicates", "PASS", "no duplicates")


def _check_missing_days(store: MarketStore) -> CheckResult:
    cal = store.read_calendar()
    latest = store.latest_daily_date()
    last_completed = _latest_completed(cal)
    if latest is None:
        return CheckResult("missing_days", "FAIL", "no daily data")
    if last_completed is None:
        return CheckResult("missing_days", "WARN", "calendar empty; cannot verify")
    if latest >= last_completed:
        return CheckResult("missing_days", "PASS", f"up to date ({latest})")
    try:
        start = cal.shift(latest, 1)
    except ValueError:
        start = latest + timedelta(days=1)
    missing = cal.between(start, last_completed)
    if not missing:
        missing = [
            latest + timedelta(days=i)
            for i in range(1, 15)
            if latest + timedelta(days=i) <= last_completed
        ]
    detail = f"latest {latest}, missing: {', '.join(d.isoformat() for d in missing[:10])}"
    return CheckResult("missing_days", "WARN", detail)


def _check_stock_meta(store: MarketStore) -> CheckResult:
    meta = store.read_stock_meta()
    if meta.empty:
        return CheckResult("stock_meta", "FAIL", "stock_meta.parquet missing or empty")
    return CheckResult("stock_meta", "PASS", f"{len(meta)} stocks")


def _check_realtime_pool(settings: Settings) -> CheckResult:
    with _db_session(settings) as session:
        if session is None:
            return CheckResult("realtime_pool", "WARN", "database not initialized")
        row = session.get(RealtimePool, 1)
    if row is None:
        return CheckResult("realtime_pool", "WARN", "no realtime pool yet")
    return CheckResult(
        "realtime_pool", "PASS", f"trade_date {row.trade_date}, updated {row.updated_at}"
    )


def _check_schema_version(settings: Settings) -> CheckResult:
    with _db_session(settings) as session:
        if session is None:
            return CheckResult("schema_version", "WARN", "database not initialized")
        row = session.get(AppSetting, "data_schema_version")
    if row is None:
        return CheckResult(
            "schema_version", "WARN", f"not recorded (expected {DATA_SCHEMA_VERSION})"
        )
    try:
        value = int(json.loads(row.value_json))
    except (ValueError, TypeError):
        value = None
    if value == DATA_SCHEMA_VERSION:
        return CheckResult("schema_version", "PASS", f"version {value}")
    return CheckResult(
        "schema_version",
        "FAIL",
        f"stored {row.value_json} != expected {DATA_SCHEMA_VERSION}",
    )


def _check_sqlite_integrity(settings: Settings) -> CheckResult:
    if not settings.db_path.is_file():
        return CheckResult("sqlite_integrity", "FAIL", "database file missing")
    engine = make_engine(settings.db_path)
    try:
        with engine.connect() as conn:
            result = conn.execute(text("PRAGMA integrity_check")).fetchone()
        value = result[0] if result else "unknown"
        if str(value).lower() == "ok":
            return CheckResult("sqlite_integrity", "PASS", "ok")
        return CheckResult("sqlite_integrity", "FAIL", str(value))
    finally:
        engine.dispose()


def run_doctor(store: MarketStore, settings: Settings) -> list[CheckResult]:
    checks: list[tuple[str, Callable[[], CheckResult]]] = [
        ("calendar", lambda: _check_calendar(store)),
        (
            "daily",
            lambda: _check_table(
                store,
                store.daily_dir,
                ["symbol", "trade_date", "close", "pre_close", "adj_factor", "is_st"],
                "daily",
            ),
        ),
        (
            "limit_daily",
            lambda: _check_table(
                store,
                store.limit_dir,
                ["symbol", "trade_date", "limit_status", "consecutive_boards", "name", "board"],
                "limit_daily",
            ),
        ),
        ("duplicates", lambda: _check_duplicates(store)),
        ("missing_days", lambda: _check_missing_days(store)),
        ("stock_meta", lambda: _check_stock_meta(store)),
        ("realtime_pool", lambda: _check_realtime_pool(settings)),
        ("schema_version", lambda: _check_schema_version(settings)),
        ("sqlite_integrity", lambda: _check_sqlite_integrity(settings)),
    ]
    results: list[CheckResult] = []
    for name, fn in checks:
        try:
            results.append(fn())
        except Exception as exc:  # noqa: BLE001
            results.append(CheckResult(name, "FAIL", f"error: {exc}"))
    return results
