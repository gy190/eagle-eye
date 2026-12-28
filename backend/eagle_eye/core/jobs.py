from __future__ import annotations

import json
import logging
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from eagle_eye.core.timeutil import TZ, now_cn
from eagle_eye.db import SessionLocal
from eagle_eye.models import JobLock, JobRequest

logger = logging.getLogger(__name__)

LOCK_NAME = "market_writer"
MAX_ATTEMPTS = 3
DEFAULT_LOCK_TTL = 7200
HEARTBEAT_INTERVAL = 30


class JobConflictError(Exception):
    def __init__(self, existing_id: int):
        super().__init__(f"job request already active: #{existing_id}")
        self.existing_id = existing_id


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return now_cn()
    if now.tzinfo is None:
        return now.replace(tzinfo=TZ)
    return now.astimezone(TZ)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def acquire_market_lock(
    session: Session, owner: str, ttl_seconds: int = DEFAULT_LOCK_TTL, now: datetime | None = None
) -> bool:
    current = _local_now(now)
    expires = _iso(current + timedelta(seconds=ttl_seconds))
    row = session.get(JobLock, LOCK_NAME)
    if row is None:
        session.add(
            JobLock(
                name=LOCK_NAME,
                owner=owner,
                acquired_at=_iso(current),
                expires_at=expires,
            )
        )
        try:
            session.commit()
            return True
        except Exception:  # noqa: BLE001
            session.rollback()
            return False
    try:
        expired = datetime.fromisoformat(row.expires_at) < current
    except ValueError:
        expired = True
    if row.owner != owner and not expired:
        return False
    row.owner = owner
    row.acquired_at = _iso(current)
    row.expires_at = expires
    session.commit()
    return True


def renew_market_lock(
    session: Session, owner: str, ttl_seconds: int = DEFAULT_LOCK_TTL, now: datetime | None = None
) -> bool:
    current = _local_now(now)
    row = session.get(JobLock, LOCK_NAME)
    if row is None or row.owner != owner:
        return False
    row.expires_at = _iso(current + timedelta(seconds=ttl_seconds))
    session.commit()
    return True


def release_market_lock(session: Session, owner: str) -> None:
    row = session.get(JobLock, LOCK_NAME)
    if row is not None and row.owner == owner:
        session.delete(row)
        session.commit()


def start_lock_heartbeat(
    owner: str,
    ttl_seconds: int = DEFAULT_LOCK_TTL,
    interval_seconds: int = HEARTBEAT_INTERVAL,
) -> threading.Event:
    stop = threading.Event()

    def _loop() -> None:
        while not stop.wait(interval_seconds):
            try:
                with SessionLocal() as session:
                    renew_market_lock(session, owner, ttl_seconds=ttl_seconds)
            except Exception as exc:  # noqa: BLE001
                logger.warning("renew market lock failed: %s", exc)

    threading.Thread(target=_loop, daemon=True, name=f"lock-heartbeat-{owner}").start()
    return stop


def acquire_lock_with_heartbeat(
    owner: str,
    ttl_seconds: int = DEFAULT_LOCK_TTL,
    interval_seconds: int = HEARTBEAT_INTERVAL,
) -> threading.Event | None:
    with SessionLocal() as session:
        if not acquire_market_lock(session, owner, ttl_seconds=ttl_seconds):
            return None
    return start_lock_heartbeat(owner, ttl_seconds=ttl_seconds, interval_seconds=interval_seconds)


def release_lock_with_heartbeat(owner: str, stop: threading.Event) -> None:
    stop.set()
    with SessionLocal() as session:
        release_market_lock(session, owner)


@contextmanager
def market_lock(
    owner: str,
    ttl_seconds: int = DEFAULT_LOCK_TTL,
    interval_seconds: int = HEARTBEAT_INTERVAL,
):
    stop = acquire_lock_with_heartbeat(
        owner, ttl_seconds=ttl_seconds, interval_seconds=interval_seconds
    )
    if stop is None:
        yield False
        return
    try:
        yield True
    finally:
        release_lock_with_heartbeat(owner, stop)


def enqueue_job_request(
    session: Session,
    job_type: Literal["daily_update", "backfill"],
    params: dict,
    requested_by: str,
) -> JobRequest:
    existing = session.scalar(
        select(JobRequest)
        .where(JobRequest.job_type == job_type, JobRequest.status.in_(["queued", "running"]))
        .order_by(JobRequest.id)
        .limit(1)
    )
    if existing is not None:
        raise JobConflictError(existing.id)
    req = JobRequest(
        job_type=job_type,
        params_json=json.dumps(params or {}, ensure_ascii=False),
        status="queued",
        requested_by=requested_by,
    )
    session.add(req)
    session.commit()
    session.refresh(req)
    return req


def recover_stale_jobs(
    session: Session,
    now: datetime | None = None,
    running_timeout_minutes: int = 120,
) -> int:
    del running_timeout_minutes  # liveness is decided by the heartbeat-renewed lock
    current = _local_now(now)
    for lock in session.scalars(select(JobLock)).all():
        try:
            expired = datetime.fromisoformat(lock.expires_at) < current
        except ValueError:
            expired = True
        if expired:
            session.delete(lock)
    session.flush()
    lock = session.get(JobLock, LOCK_NAME)
    recovered = 0
    running = session.scalars(select(JobRequest).where(JobRequest.status == "running")).all()
    for req in running:
        owner = f"job-{req.id}"
        lock_ok = False
        if lock is not None and lock.owner == owner:
            try:
                lock_ok = datetime.fromisoformat(lock.expires_at) >= current
            except ValueError:
                lock_ok = False
        if lock_ok:
            continue
        req.attempts = int(req.attempts or 0) + 1
        if req.attempts >= MAX_ATTEMPTS:
            req.status = "failed"
            req.error = "scheduler 中断，重试次数耗尽"
            req.finished_at = _iso(current)
        else:
            req.status = "queued"
            req.started_at = None
        recovered += 1
    session.commit()
    return recovered


def _run_request(
    store: Any,
    req: JobRequest,
    daily_source: Any,
    snapshot_source: Any,
    now: datetime,
    meta_source: Any = None,
) -> None:
    params = json.loads(req.params_json or "{}")
    if req.job_type == "daily_update":
        from eagle_eye.core.data.updater import update_daily

        update_daily(store, snapshot_source, now=now)
    elif req.job_type == "backfill":
        from eagle_eye.core.data.backfill import backfill
        from eagle_eye.core.data.meta_refresh import AkShareMetaSource

        if meta_source is None:
            meta_source = AkShareMetaSource()
        start = (
            date.fromisoformat(params["start"])
            if params.get("start")
            else now.date() - timedelta(days=730)
        )
        end = date.fromisoformat(params["end"]) if params.get("end") else now.date()
        backfill(
            store,
            daily_source,
            snapshot_source,
            meta_source,
            start,
            end,
            symbols=params.get("symbols"),
            meta_source=meta_source,
        )
    else:
        raise ValueError(f"unknown job_type: {req.job_type}")


def process_job_requests(
    store: Any,
    daily_source: Any,
    snapshot_source: Any,
    now: datetime | None = None,
    meta_source: Any = None,
) -> int:
    current = _local_now(now)
    with SessionLocal() as session:
        recover_stale_jobs(session, now=current)
        req = session.scalar(
            select(JobRequest).where(JobRequest.status == "queued").order_by(JobRequest.id).limit(1)
        )
        if req is None:
            return 0
        req_id = req.id
    owner = f"job-{req_id}"
    stop = acquire_lock_with_heartbeat(owner)
    if stop is None:
        return 0
    try:
        with SessionLocal() as session:
            req = session.get(JobRequest, req_id)
            if req is None or req.status != "queued":
                return 0
            req.status = "running"
            req.started_at = _iso(current)
            req.error = None
            session.commit()
            req_snapshot = req
        try:
            _run_request(
                store, req_snapshot, daily_source, snapshot_source, current, meta_source=meta_source
            )
            status = "done"
            error = None
        except Exception as exc:
            logger.exception("job request %s failed", req_id)
            status = "failed"
            error = str(exc)[:500]
        with SessionLocal() as session:
            req = session.get(JobRequest, req_id)
            if req is not None:
                req.status = status
                req.error = error
                req.finished_at = _iso(current)
                session.commit()
        return 1
    finally:
        release_lock_with_heartbeat(owner, stop)
