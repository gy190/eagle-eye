from datetime import date
from typing import Literal

from fastapi import APIRouter, Request

from eagle_eye.api.deps import CurrentUser
from eagle_eye.api.errors import AppError
from eagle_eye.core.data.store import records
from eagle_eye.core.symbols import normalize_symbol
from eagle_eye.schemas import KlineItem, KlineResponse, LimitStockItem, StockDetailResponse

router = APIRouter(prefix="/stocks", tags=["stocks"])


@router.get("/{symbol}", response_model=StockDetailResponse)
def stock_detail(symbol: str, request: Request, _user: CurrentUser) -> StockDetailResponse:
    try:
        sym = normalize_symbol(symbol)
    except (ValueError, TypeError):
        raise AppError("NOT_FOUND", "股票不存在", 404)
    store = request.app.state.store
    meta = store.read_stock_meta()
    limit_df = store.read_limit_daily()
    info: dict = {}
    if not meta.empty:
        rows = meta[meta["symbol"] == sym]
        if not rows.empty:
            info = {k: _clean(v) for k, v in rows.iloc[0].to_dict().items()}
    recent: list[dict] = []
    if not limit_df.empty:
        sub = limit_df[limit_df["symbol"] == sym].sort_values("trade_date", ascending=False)
        recent = records(sub.head(20))
        if not sub.empty:
            latest = sub.iloc[0].to_dict()
            if not info:
                info = {k: _clean(v) for k, v in latest.items()}
            else:
                for key in [
                    "close",
                    "pct_chg",
                    "consecutive_boards",
                    "limit_status",
                    "limit_up_price",
                    "limit_down_price",
                    "industry",
                    "list_days",
                ]:
                    if info.get(key) is None:
                        info[key] = _clean(latest.get(key))
    if not info:
        raise AppError("NOT_FOUND", "股票不存在", 404)
    concepts_df = store.read_stock_concepts()
    if not concepts_df.empty:
        info["concepts"] = concepts_df.loc[concepts_df["symbol"] == sym, "concept"].tolist()
    else:
        info["concepts"] = []
    return StockDetailResponse(
        info=info,
        recent_limits=[LimitStockItem.model_validate(r) for r in recent],
    )


@router.get("/{symbol}/kline", response_model=KlineResponse)
def stock_kline(
    symbol: str,
    request: Request,
    _user: CurrentUser,
    start: date | None = None,
    end: date | None = None,
    adjust: Literal["qfq", "hfq", "none"] = "qfq",
) -> KlineResponse:
    try:
        sym = normalize_symbol(symbol)
    except (ValueError, TypeError):
        raise AppError("NOT_FOUND", "股票不存在", 404)
    items = request.app.state.store.query_kline(sym, start=start, end=end, adjust=adjust)
    return KlineResponse(
        symbol=sym,
        adjust=adjust,
        items=[KlineItem.model_validate(item) for item in items],
    )


def _clean(value):
    import pandas as pd

    if value is None:
        return None
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value
