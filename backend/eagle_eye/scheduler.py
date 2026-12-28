from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import date, datetime, time
from typing import Any

import pandas as pd
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from eagle_eye.config import Settings
from eagle_eye.core.data.derived import compute_limit_daily
from eagle_eye.core.data.meta_refresh import (
    AkShareMetaSource,
    refresh_meta,
    refresh_share_capital,
)
from eagle_eye.core.data.realtime import poll_once
from eagle_eye.core.data.store import MarketStore
from eagle_eye.core.data.updater import update_daily
from eagle_eye.core.jobs import (
    acquire_lock_with_heartbeat,
    process_job_requests,
    recover_stale_jobs,
    release_lock_with_heartbeat,
)
from eagle_eye.core.timeutil import TZ, is_poll_window, now_cn
from eagle_eye.db import SessionLocal, init_db
from eagle_eye.models import AppSetting, DataUpdateLog

logger = logging.getLogger(__name__)


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return now_cn()
    if now.tzinfo is None:
        return now.replace(tzinfo=TZ)
    return now.astimezone(TZ)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _write_update_log(
    run_date: date, status: str, detail: dict | None, error: str | None, started_at: str
) -> None:
    try:
        with SessionLocal() as session:
            session.add(
                DataUpdateLog(
                    run_date=run_date.isoformat(),
                    run_type="daily_update",
                    status=status,
                    detail_json=json.dumps(detail, ensure_ascii=False)
                    if detail is not None
                    else None,
                    error=error,
                    started_at=started_at,
                    finished_at=_iso(now_cn()),
                )
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("write data_update_logs failed: %s", exc)


def _make_daily_source():
    from eagle_eye.core.data.sources.baostock_source import BaoStockDailySource

    return BaoStockDailySource()


@contextmanager
def _held_lock(owner: str):
    stop = acquire_lock_with_heartbeat(owner)
    try:
        yield stop is not None
    finally:
        if stop is not None:
            release_lock_with_heartbeat(owner, stop)


def _already_ok_today(key: str, today: date) -> bool:
    try:
        with SessionLocal() as session:
            row = session.get(AppSetting, key)
        return row is not None and json.loads(row.value_json) == today.isoformat()
    except Exception:  # noqa: BLE001
        return False


def _mark_ok_today(key: str, today: date) -> None:
    try:
        with SessionLocal() as session:
            row = session.get(AppSetting, key)
            payload = json.dumps(today.isoformat())
            if row is None:
                session.add(AppSetting(key=key, value_json=payload))
            else:
                row.value_json = payload
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("mark %s failed: %s", key, exc)


def _status_writer(settings: Settings | None = None):
    def _write(status: dict) -> None:
        try:
            with SessionLocal() as session:
                row = session.get(AppSetting, "data_source_status")
                payload = json.dumps(status, ensure_ascii=False)
                if row is None:
                    session.add(AppSetting(key="data_source_status", value_json=payload))
                else:
                    row.value_json = payload
                session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("write data_source_status failed: %s", exc)

    return _write


def make_snapshot_source(settings: Settings | None = None):
    from eagle_eye.core.data.sources.akshare_source import AkShareSnapshotSource
    from eagle_eye.core.data.sources.eastmoney_fast import EastmoneyFastSnapshot
    from eagle_eye.core.data.sources.fallback import FallbackSnapshotSource

    return FallbackSnapshotSource(
        EastmoneyFastSnapshot(), AkShareSnapshotSource(), on_status=_status_writer(settings)
    )


def find_missing_days(store: MarketStore, calendar: Any, now: datetime | None = None) -> list[date]:
    local = _local_now(now)
    today = local.date()
    cal_dates = calendar.dates
    if not cal_dates:
        return []
    if calendar.is_trading_day(today) and local.time() >= time(15, 10):
        last_completed = today
    else:
        try:
            last_completed = calendar.prev_trading_day(today)
        except ValueError:
            return []
    window_start = last_completed
    try:
        window_start = calendar.shift(last_completed, -29)
    except ValueError:
        window_start = cal_dates[0]
    candidates = calendar.between(window_start, last_completed)
    existing_dates = store.daily_dates_between(window_start, last_completed)
    with SessionLocal() as session:
        ok_dates = set(
            session.scalars(
                select(DataUpdateLog.run_date).where(
                    DataUpdateLog.run_type == "daily_update",
                    DataUpdateLog.status == "ok",
                )
            ).all()
        )
    return [d for d in candidates if d.isoformat() not in ok_dates and d not in existing_dates]


def catch_up(
    store: MarketStore,
    daily_source: Any,
    snapshot_source: Any,
    now: datetime | None = None,
) -> dict:
    local = _local_now(now)
    calendar = store.read_calendar()
    missing = find_missing_days(store, calendar, now=local)
    filled: list[str] = []
    failed: list[str] = []
    if not missing:
        return {"missing": [], "filled": [], "failed": []}
    meta = store.read_stock_meta()
    symbols = meta["symbol"].astype(str).tolist() if not meta.empty else []
    for day in missing:
        started_at = _iso(local)
        day_rows: list[pd.DataFrame] = []
        day_failed: list[str] = []
        for sym in symbols:
            try:
                df = daily_source.fetch_daily(sym, day, day)
                if df is not None and not df.empty:
                    day_rows.append(df)
            except Exception as exc:  # noqa: BLE001
                day_failed.append(sym)
                logger.warning("catch_up fetch %s %s failed: %s", sym, day, exc)
        if not day_rows:
            _write_update_log(
                day,
                "failed",
                {"filled_rows": 0, "failed": day_failed},
                "no rows fetched for any symbol",
                started_at,
            )
            failed.append(day.isoformat())
            continue
        store.write_daily(pd.concat(day_rows, ignore_index=True))
        window_start = day
        if calendar.dates:
            try:
                window_start = calendar.shift(day, -14)
            except ValueError:
                window_start = calendar.dates[0]
        window_daily = store.read_daily(start=window_start, end=day)
        initial_boards = store.last_boards_before(window_start) if calendar.dates else {}
        limit_all = compute_limit_daily(
            window_daily, store.read_stock_meta(), calendar, initial_boards=initial_boards
        )
        if not limit_all.empty:
            limit_day = limit_all[limit_all["trade_date"] == day]
            if not limit_day.empty:
                store.write_limit_daily(limit_day)
        status = "ok" if not day_failed else "partial"
        _write_update_log(
            day,
            status,
            {"filled_rows": int(sum(len(x) for x in day_rows)), "failed": day_failed},
            None,
            started_at,
        )
        filled.append(day.isoformat())
    return {
        "missing": [d.isoformat() for d in missing],
        "filled": filled,
        "failed": failed,
    }


def run_daily_update_if_needed(settings: Settings, now: datetime | None = None) -> dict:
    local = _local_now(now)
    today = local.date()
    store = MarketStore(settings.data_dir)
    owner = f"daily_update-{local.strftime('%H%M%S')}"
    with SessionLocal() as session:
        done = session.scalar(
            select(DataUpdateLog)
            .where(
                DataUpdateLog.run_date == today.isoformat(),
                DataUpdateLog.run_type == "daily_update",
                DataUpdateLog.status == "ok",
            )
            .limit(1)
        )
        if done is not None:
            return {"skipped": True, "reason": "already_ok"}
    with _held_lock(owner) as ok:
        if not ok:
            return {"skipped": True, "reason": "locked"}
        try:
            return update_daily(store, make_snapshot_source(settings), now=local)
        except Exception as exc:
            logger.exception("daily update failed")
            return {"error": str(exc)}


def run_realtime_poll(settings: Settings, now: datetime | None = None) -> int:
    local = _local_now(now)
    store = MarketStore(settings.data_dir)
    calendar = store.read_calendar()
    if not is_poll_window(local, calendar):
        return 0
    try:
        return poll_once(store, make_snapshot_source(settings), now=local)
    except Exception:
        logger.exception("realtime poll failed")
        return 0


def run_job_requests(settings: Settings, now: datetime | None = None) -> int:
    store = MarketStore(settings.data_dir)
    return process_job_requests(
        store,
        _make_daily_source(),
        make_snapshot_source(settings),
        now=now,
        meta_source=AkShareMetaSource(),
    )


def run_meta_refresh(settings: Settings, now: datetime | None = None) -> dict:
    local = _local_now(now)
    today = local.date()
    if _already_ok_today("meta_refresh_last", today):
        return {"skipped": True, "reason": "already_ok"}
    store = MarketStore(settings.data_dir)
    owner = f"meta_refresh-{local.strftime('%H%M%S')}"
    with _held_lock(owner) as ok:
        if not ok:
            return {"skipped": True, "reason": "locked"}
        try:
            res = refresh_meta(store, _make_daily_source(), AkShareMetaSource(), now=local)
        except Exception as exc:
            logger.exception("meta refresh failed")
            return {"error": str(exc)}
        if not res.get("warnings"):
            _mark_ok_today("meta_refresh_last", today)
        return res


def run_share_capital_refresh(settings: Settings, now: datetime | None = None) -> dict:
    local = _local_now(now)
    today = local.date()
    if _already_ok_today("share_capital_last", today):
        return {"skipped": True, "reason": "already_ok"}
    store = MarketStore(settings.data_dir)
    owner = f"share_capital-{local.strftime('%H%M%S')}"
    with _held_lock(owner) as ok:
        if not ok:
            return {"skipped": True, "reason": "locked"}
        try:
            res = refresh_share_capital(store, AkShareMetaSource())
        except Exception as exc:
            logger.exception("share capital refresh failed")
            return {"error": str(exc)}
        if not res.get("failed"):
            _mark_ok_today("share_capital_last", today)
        return res


def run_catch_up(settings: Settings, now: datetime | None = None) -> dict:
    local = _local_now(now)
    store = MarketStore(settings.data_dir)
    owner = f"catch_up-{local.strftime('%H%M%S')}"
    with _held_lock(owner) as ok:
        if not ok:
            return {"skipped": True, "reason": "locked"}
        try:
            return catch_up(store, _make_daily_source(), make_snapshot_source(settings), now=local)
        except Exception as exc:
            logger.exception("catch up failed")
            return {"error": str(exc)}


def create_scheduler(settings: Settings) -> BackgroundScheduler:
    init_db(settings)
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    common = {"args": [settings], "max_instances": 1, "coalesce": True, "replace_existing": True}
    for job_id, hour, minute in [
        ("daily_update", 15, 10),
        ("daily_update_retry_1", 15, 40),
        ("daily_update_retry_2", 16, 10),
        ("daily_update_retry_3", 17, 10),
    ]:
        scheduler.add_job(
            run_daily_update_if_needed,
            CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone=TZ),
            id=job_id,
            misfire_grace_time=300,
            **common,
        )
    scheduler.add_job(
        run_realtime_poll,
        IntervalTrigger(seconds=30, timezone=TZ),
        id="realtime_poll",
        **common,
    )
    scheduler.add_job(
        run_job_requests,
        IntervalTrigger(seconds=5, timezone=TZ),
        id="job_requests",
        **common,
    )
    scheduler.add_job(
        run_meta_refresh,
        CronTrigger(day_of_week="mon-fri", hour=17, minute=30, timezone=TZ),
        id="meta_refresh",
        misfire_grace_time=600,
        **common,
    )
    scheduler.add_job(
        run_share_capital_refresh,
        CronTrigger(day_of_week="fri", hour=17, minute=40, timezone=TZ),
        id="share_capital_refresh",
        misfire_grace_time=600,
        **common,
    )
    scheduler.add_job(
        run_meta_refresh,
        CronTrigger(day_of_week="mon-fri", hour=18, minute=0, timezone=TZ),
        id="meta_refresh_retry",
        misfire_grace_time=600,
        **common,
    )
    scheduler.add_job(
        run_share_capital_refresh,
        CronTrigger(day_of_week="fri", hour=18, minute=10, timezone=TZ),
        id="share_capital_retry",
        misfire_grace_time=600,
        **common,
    )
    scheduler.add_job(
        run_catch_up,
        CronTrigger(day_of_week="mon-fri", hour=8, minute=30, timezone=TZ),
        id="catch_up",
        next_run_time=now_cn(),
        misfire_grace_time=600,
        **common,
    )
    with SessionLocal() as session:
        recover_stale_jobs(session)
    return scheduler
