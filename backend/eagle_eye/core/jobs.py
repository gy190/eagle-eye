from __future__ import annotations

import json
import logging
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
    session: Session, owner: str, ttl_seconds: int = 7200, now: datetime | None = None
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
    session: Session, owner: str, ttl_seconds: int = 7200, now: datetime | None = None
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
        timed_out = False
        if req.started_at:
            try:
                started = datetime.fromisoformat(req.started_at)
                if started.tzinfo is None:
                    started = started.replace(tzinfo=TZ)
                timed_out = (current - started).total_seconds() > running_timeout_minutes * 60
            except ValueError:
                timed_out = True
        if lock_ok and not timed_out:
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
) -> None:
    params = json.loads(req.params_json or "{}")
    if req.job_type == "daily_update":
        from eagle_eye.core.data.updater import update_daily

        update_daily(store, snapshot_source, now=now)
    elif req.job_type == "backfill":
        from eagle_eye.core.data.backfill import backfill

        start = (
            date.fromisoformat(params["start"])
            if params.get("start")
            else (now.date() - timedelta(days=730))
        )
        end = date.fromisoformat(params["end"]) if params.get("end") else now.date()
        backfill(
            store,
            daily_source,
            snapshot_source,
            None,
            start,
            end,
            symbols=params.get("symbols"),
        )
    else:
        raise ValueError(f"unknown job_type: {req.job_type}")


def process_job_requests(
    store: Any,
    daily_source: Any,
    snapshot_source: Any,
    now: datetime | None = None,
) -> int:
    current = _local_now(now)
    with SessionLocal() as session:
        recover_stale_jobs(session, now=current)
        req = session.scalar(
            select(JobRequest).where(JobRequest.status == "queued").order_by(JobRequest.id).limit(1)
        )
        if req is None:
            return 0
        owner = f"job-{req.id}"
        if not acquire_market_lock(session, owner, now=current):
            return 0
        req.status = "running"
        req.started_at = _iso(current)
        req.error = None
        session.commit()
        req_id = req.id
    try:
        _run_request(store, req, daily_source, snapshot_source, current)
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
        release_market_lock(session, owner)
    return 1
