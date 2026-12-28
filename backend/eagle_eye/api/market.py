import json
from datetime import timedelta

from fastapi import APIRouter, Request
from sqlalchemy import select

from eagle_eye.api.deps import AdminUser, CurrentUser, SessionDep
from eagle_eye.api.errors import AppError
from eagle_eye.core.data.realtime import get_realtime_status
from eagle_eye.core.jobs import JobConflictError, enqueue_job_request
from eagle_eye.core.timeutil import today_cn
from eagle_eye.models import AppSetting, DataUpdateLog, JobProgress, JobRequest
from eagle_eye.schemas import (
    BackfillRequest,
    JobRequestOut,
    JobRequestQueuedResponse,
    MarketStatusResponse,
    RealtimeStatusResponse,
)

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/status", response_model=MarketStatusResponse)
def market_status(request: Request, _user: CurrentUser) -> MarketStatusResponse:
    store = request.app.state.store
    meta = store.read_stock_meta()
    latest = store.latest_daily_date()
    from eagle_eye.db import SessionLocal

    with SessionLocal() as session:
        progress_row = session.get(JobProgress, "backfill")
        backfill_progress = json.loads(progress_row.value_json) if progress_row else None
        logs = session.scalars(
            select(DataUpdateLog).order_by(DataUpdateLog.id.desc()).limit(20)
        ).all()
        reqs = session.scalars(select(JobRequest).order_by(JobRequest.id.desc()).limit(20)).all()
        ds_row = session.get(AppSetting, "data_source_status")
        data_source = json.loads(ds_row.value_json) if ds_row else None
    recent_logs = []
    for log in logs:
        detail = None
        if log.detail_json:
            try:
                detail = json.loads(log.detail_json)
            except (ValueError, TypeError):
                detail = None
        recent_logs.append(
            {
                "id": log.id,
                "run_date": log.run_date,
                "run_type": log.run_type,
                "status": log.status,
                "detail": detail,
                "error": log.error,
                "started_at": log.started_at,
                "finished_at": log.finished_at,
            }
        )
    return MarketStatusResponse(
        latest_daily_date=latest.isoformat() if latest else None,
        stock_count=0 if meta.empty else len(meta),
        backfill_progress=backfill_progress,
        recent_logs=recent_logs,
        recent_requests=[JobRequestOut.model_validate(r) for r in reqs],
        data_source=data_source,
        realtime=RealtimeStatusResponse(**get_realtime_status(store)),
    )


@router.post("/update", status_code=202, response_model=JobRequestQueuedResponse)
def trigger_update(session: SessionDep, admin: AdminUser) -> JobRequestQueuedResponse:
    try:
        req = enqueue_job_request(session, "daily_update", {}, admin.username)
    except JobConflictError as exc:
        raise AppError("CONFLICT", f"已有排队或运行中的请求 #{exc.existing_id}", 409)
    return JobRequestQueuedResponse(request_id=req.id, status=req.status)


@router.post("/backfill", status_code=202, response_model=JobRequestQueuedResponse)
def trigger_backfill(
    session: SessionDep, admin: AdminUser, body: BackfillRequest | None = None
) -> JobRequestQueuedResponse:
    body = body or BackfillRequest()
    today = today_cn()
    start = body.start or (today - timedelta(days=730))
    end = body.end or today
    params = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "symbols": body.symbols,
    }
    try:
        req = enqueue_job_request(session, "backfill", params, admin.username)
    except JobConflictError as exc:
        raise AppError("CONFLICT", f"已有排队或运行中的请求 #{exc.existing_id}", 409)
    return JobRequestQueuedResponse(request_id=req.id, status=req.status)


@router.get("/requests/{request_id}", response_model=JobRequestOut)
def get_request(request_id: int, session: SessionDep, admin: AdminUser) -> JobRequestOut:
    req = session.get(JobRequest, request_id)
    if req is None:
        raise AppError("NOT_FOUND", "请求不存在", 404)
    return JobRequestOut.model_validate(req)
