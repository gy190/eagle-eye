from datetime import date
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Query, Request

from eagle_eye.api.deps import CurrentUser
from eagle_eye.core.data.realtime import get_realtime_status, load_realtime_pool
from eagle_eye.core.data.store import apply_limit_filters, records
from eagle_eye.schemas import (
    LimitDatesResponse,
    LimitQuery,
    LimitStockItem,
    LimitStocksResponse,
    LimitSummaryResponse,
    RealtimeStatusResponse,
)

router = APIRouter(prefix="/limit-stocks", tags=["limit-stocks"])

_EMPTY_SUMMARY = {
    "limit_up_count": 0,
    "limit_down_count": 0,
    "broken_count": 0,
    "consecutive_count": 0,
    "max_boards": 0,
    "ladder": [],
}


def _summary_from_df(df: pd.DataFrame | None, trade_date: date) -> dict:
    if df is None or df.empty:
        return dict(_EMPTY_SUMMARY)
    work = df.copy()
    if "trade_date" in work.columns:
        work["trade_date"] = pd.to_datetime(work["trade_date"]).dt.date
        work = work[work["trade_date"] == trade_date]
    up = work[work["limit_status"] == "涨停"]
    down = work[work["limit_status"] == "跌停"]
    broken = work[work["limit_status"] == "炸板"]
    cons = up[up["consecutive_boards"] >= 2]
    max_boards = int(up["consecutive_boards"].max()) if not up.empty else 0
    ladder = []
    if not cons.empty:
        ordered = cons.sort_values(["consecutive_boards", "symbol"], ascending=[False, True])
        for boards, group in ordered.groupby("consecutive_boards", sort=False):
            ladder.append(
                {
                    "boards": int(boards),
                    "stocks": [
                        {
                            "symbol": r["symbol"],
                            "name": r.get("name"),
                            "industry": r.get("industry"),
                        }
                        for r in group.to_dict(orient="records")
                    ],
                }
            )
    return {
        "limit_up_count": len(up),
        "limit_down_count": len(down),
        "broken_count": len(broken),
        "consecutive_count": len(cons),
        "max_boards": max_boards,
        "ladder": ladder,
    }


@router.get("", response_model=LimitStocksResponse)
def list_limit_stocks(
    request: Request, query: Annotated[LimitQuery, Query()], _user: CurrentUser
) -> LimitStocksResponse:
    store = request.app.state.store
    status = get_realtime_status(store)
    use_realtime = status["mode"] == "realtime" and (
        query.trade_date is None or query.trade_date.isoformat() == status["trade_date"]
    )
    if use_realtime:
        pool = load_realtime_pool(store)
        if pool is not None:
            target = query.trade_date or date.fromisoformat(status["trade_date"])
            filtered = apply_limit_filters(
                pool, query, trade_date=target, concepts=store.read_stock_concepts()
            )
            page = max(1, query.page)
            page_size = min(max(1, query.page_size), 500)
            total = len(filtered)
            page_df = filtered.iloc[(page - 1) * page_size : page * page_size]
            items = [LimitStockItem.model_validate(r) for r in records(page_df)]
            return LimitStocksResponse(
                items=items,
                total=total,
                page=page,
                page_size=page_size,
                mode="realtime",
                data_time=status["data_time"],
                trade_date=target.isoformat(),
            )
    rows, total = store.query_limit_stocks(query)
    target_date = query.trade_date
    if target_date is None and status.get("trade_date"):
        target_date = date.fromisoformat(status["trade_date"])
    if target_date is None:
        target_date = store.latest_daily_date()
    return LimitStocksResponse(
        items=[LimitStockItem.model_validate(r) for r in rows],
        total=total,
        page=query.page,
        page_size=query.page_size,
        mode="final",
        data_time=status.get("data_time"),
        trade_date=target_date.isoformat() if target_date else None,
    )


@router.get("/summary", response_model=LimitSummaryResponse)
def limit_summary(
    request: Request, _user: CurrentUser, trade_date: date | None = None
) -> LimitSummaryResponse:
    store = request.app.state.store
    status = get_realtime_status(store)
    target = trade_date
    if target is None and status.get("trade_date"):
        target = date.fromisoformat(status["trade_date"])
    if target is None:
        target = store.latest_daily_date()
    if target is None:
        return LimitSummaryResponse(
            **_EMPTY_SUMMARY,
            mode="final",
            data_time=status.get("data_time"),
            trade_date=None,
        )
    if status["mode"] == "realtime" and (
        trade_date is None or target.isoformat() == status["trade_date"]
    ):
        pool = load_realtime_pool(store)
        if pool is not None:
            summary = _summary_from_df(pool, target)
            return LimitSummaryResponse(
                **summary,
                mode="realtime",
                data_time=status["data_time"],
                trade_date=target.isoformat(),
            )
    summary = store.query_limit_summary(target)
    return LimitSummaryResponse(
        **summary,
        mode="final",
        data_time=status.get("data_time"),
        trade_date=target.isoformat(),
    )


@router.get("/dates", response_model=LimitDatesResponse)
def limit_dates(request: Request, _user: CurrentUser) -> LimitDatesResponse:
    return LimitDatesResponse(dates=request.app.state.store.list_limit_dates())


@router.get("/realtime-status", response_model=RealtimeStatusResponse)
def realtime_status(request: Request, _user: CurrentUser) -> RealtimeStatusResponse:
    return RealtimeStatusResponse(**get_realtime_status(request.app.state.store))
