from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    is_active: bool
    created_at: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["admin", "user"] = "user"


class UserUpdate(BaseModel):
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


class LimitQuery(BaseModel):
    trade_date: date | None = None
    kind: Literal["up", "down", "consecutive", "broken"] | None = None
    board: str | None = None
    industry: str | None = None
    concept: str | None = None
    is_st: bool | None = None
    min_boards: int | None = None
    min_mv: float | None = None
    max_mv: float | None = None
    min_amount: float | None = None
    max_amount: float | None = None
    min_turnover: float | None = None
    max_turnover: float | None = None
    min_volume_ratio: float | None = None
    max_volume_ratio: float | None = None
    min_price: float | None = None
    max_price: float | None = None
    min_list_days: int | None = None
    keyword: str | None = None
    sort_by: str = "consecutive_boards"
    order: Literal["asc", "desc"] = "desc"
    page: int = 1
    page_size: int = 50


class LadderStock(BaseModel):
    symbol: str
    name: str | None = None
    industry: str | None = None


class LadderGroup(BaseModel):
    boards: int
    stocks: list[LadderStock]


class LimitStockItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    symbol: str
    trade_date: str | None = None
    name: str | None = None
    board: str | None = None
    is_st: bool | None = None
    list_days: int | None = None
    close: float | None = None
    pct_chg: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    pre_close: float | None = None
    amplitude: float | None = None
    volume: float | None = None
    amount: float | None = None
    turnover_rate: float | None = None
    volume_ratio: float | None = None
    total_mv: float | None = None
    circ_mv: float | None = None
    pe_ttm: float | None = None
    pb_mrq: float | None = None
    industry: str | None = None
    limit_status: str | None = None
    consecutive_boards: int | None = None
    limit_up_price: float | None = None
    limit_down_price: float | None = None
    zt_count_10d: int | None = None
    seal_amount: float | None = None
    first_seal_time: str | None = None
    last_seal_time: str | None = None
    open_times: int | None = None
    zt_stat: str | None = None


class LimitStocksResponse(BaseModel):
    items: list[LimitStockItem]
    total: int
    page: int
    page_size: int
    mode: Literal["realtime", "final"]
    data_time: str | None = None
    trade_date: str | None = None


class LimitSummaryResponse(BaseModel):
    limit_up_count: int
    limit_down_count: int
    broken_count: int
    consecutive_count: int
    max_boards: int
    ladder: list[LadderGroup]
    mode: Literal["realtime", "final"]
    data_time: str | None = None
    trade_date: str | None = None


class LimitDatesResponse(BaseModel):
    dates: list[str]


class RealtimeStatusResponse(BaseModel):
    mode: str
    data_time: str | None = None
    trade_date: str | None = None
    latest_daily_date: str | None = None


class StockDetailResponse(BaseModel):
    info: dict[str, Any]
    recent_limits: list[LimitStockItem]


class KlineItem(BaseModel):
    trade_date: str | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: float | None = None
    amount: float | None = None
    pct_chg: float | None = None
    limit_status: str | None = None


class KlineResponse(BaseModel):
    symbol: str
    adjust: str
    items: list[KlineItem]


class JobRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: str
    status: str
    requested_by: str | None = None
    attempts: int = 0
    error: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


class JobRequestQueuedResponse(BaseModel):
    request_id: int
    status: str


class BackfillRequest(BaseModel):
    start: date | None = None
    end: date | None = None
    symbols: list[str] | None = None


class MarketStatusResponse(BaseModel):
    latest_daily_date: str | None = None
    stock_count: int
    backfill_progress: dict[str, Any] | None = None
    recent_logs: list[dict[str, Any]]
    recent_requests: list[JobRequestOut]
    data_source: dict[str, Any] | None = None
    realtime: RealtimeStatusResponse


class HealthResponse(BaseModel):
    status: str
