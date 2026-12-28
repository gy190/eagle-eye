from __future__ import annotations

import json
import logging
from datetime import date, datetime, time
from typing import Any

import pandas as pd

from eagle_eye.core.data.derived import LIMIT_COLUMNS
from eagle_eye.core.limit_rules import (
    classify_quote,
    limit_pct,
    limit_prices,
    next_consecutive_boards,
)
from eagle_eye.core.timeutil import TZ, is_poll_window, now_cn
from eagle_eye.db import SessionLocal
from eagle_eye.models import RealtimePool

logger = logging.getLogger(__name__)

POOL_TTL_SECONDS = 120


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return now_cn()
    if now.tzinfo is None:
        return now.replace(tzinfo=TZ)
    return now.astimezone(TZ)


def _to_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    if isinstance(value, pd.Timestamp):
        return value.date()
    if isinstance(value, date):
        return value
    if pd.isna(value):
        return None
    return None


def build_realtime_pool(
    snapshot: pd.DataFrame | None,
    prev_boards: dict[str, int],
    meta: pd.DataFrame | None,
    calendar: Any,
    trade_date: date,
) -> pd.DataFrame:
    if snapshot is None or snapshot.empty:
        return pd.DataFrame(columns=LIMIT_COLUMNS)
    meta_map: dict[str, dict] = {}
    if meta is not None and not meta.empty:
        meta_map = {str(r["symbol"]): r for r in meta.to_dict(orient="records")}
    cal_dates = calendar.dates
    cal_first = cal_dates[0] if cal_dates else None
    rows: list[dict] = []
    for r in snapshot.to_dict(orient="records"):
        sym = str(r["symbol"])
        m = meta_map.get(sym, {})
        list_date = _to_date(m.get("list_date"))
        if list_date is None:
            continue
        if cal_first is not None and list_date < cal_first:
            list_days = 9999
        else:
            list_days = calendar.count_trading_days(list_date, trade_date)
        is_st = bool(r.get("is_st"))
        pct = limit_pct(sym, is_st, list_days)
        last = float(r["close"])
        high = float(r["high"])
        pre_close = float(r["pre_close"])
        status = classify_quote(last, high, pre_close, pct)
        if status is None:
            continue
        prev = int(prev_boards.get(sym, 0))
        boards = next_consecutive_boards(prev, status)
        up, down = limit_prices(pre_close, pct) if pct is not None else (None, None)
        low = float(r.get("low") if r.get("low") is not None else min(pre_close, last))
        rows.append(
            {
                "symbol": sym,
                "trade_date": trade_date,
                "name": r.get("name") or m.get("name"),
                "board": m.get("board"),
                "is_st": is_st,
                "list_days": list_days,
                "close": last,
                "pct_chg": round((last / pre_close - 1) * 100, 2) if pre_close else None,
                "open": r.get("open"),
                "high": high,
                "low": low,
                "pre_close": pre_close,
                "amplitude": round((high - low) / pre_close * 100, 2) if pre_close else None,
                "volume": r.get("volume"),
                "amount": r.get("amount"),
                "turnover_rate": r.get("turnover_rate"),
                "volume_ratio": r.get("volume_ratio"),
                "total_mv": r.get("total_mv"),
                "circ_mv": r.get("circ_mv"),
                "pe_ttm": r.get("pe_ttm"),
                "pb_mrq": r.get("pb_mrq"),
                "industry": m.get("industry"),
                "limit_status": status,
                "consecutive_boards": boards,
                "limit_up_price": up,
                "limit_down_price": down,
                "zt_count_10d": None,
                "seal_amount": None,
                "first_seal_time": None,
                "last_seal_time": None,
                "open_times": None,
                "zt_stat": None,
            }
        )
    if not rows:
        return pd.DataFrame(columns=LIMIT_COLUMNS)
    return pd.DataFrame(rows)[LIMIT_COLUMNS].reset_index(drop=True)


def poll_once(store: Any, snapshot_source: Any, now: datetime | None = None) -> int:
    local = _local_now(now)
    today = local.date()
    calendar = store.read_calendar()
    if calendar.dates and not calendar.is_trading_day(today):
        return 0
    if not calendar.dates and today.weekday() >= 5:
        return 0
    snap = snapshot_source.fetch_spot()
    prev_boards = store.last_boards_before(today)
    meta = store.read_stock_meta()
    pool = build_realtime_pool(snap, prev_boards, meta, calendar, today)
    rows_json = pool.to_json(orient="records", date_format="iso", force_ascii=False)
    updated_at = local.isoformat(timespec="seconds")
    with SessionLocal() as session:
        row = session.get(RealtimePool, 1)
        if row is None:
            row = RealtimePool(
                id=1,
                trade_date=today.isoformat(),
                updated_at=updated_at,
                rows_json=rows_json,
            )
            session.add(row)
        else:
            row.trade_date = today.isoformat()
            row.updated_at = updated_at
            row.rows_json = rows_json
        session.commit()
    return len(pool)


def load_realtime_pool(store: Any, now: datetime | None = None) -> pd.DataFrame | None:
    with SessionLocal() as session:
        row = session.get(RealtimePool, 1)
    if row is None:
        return None
    try:
        records = json.loads(row.rows_json) if row.rows_json else []
    except json.JSONDecodeError:
        records = []
    if not records:
        return pd.DataFrame(columns=LIMIT_COLUMNS)
    df = pd.DataFrame(records)
    if "trade_date" in df.columns:
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    return df


def get_realtime_status(store: Any, now: datetime | None = None) -> dict:
    local = _local_now(now)
    today = local.date()
    calendar = store.read_calendar()
    latest = store.latest_daily_date()
    latest_str = latest.isoformat() if latest else None
    with SessionLocal() as session:
        row = session.get(RealtimePool, 1)
    data_time = row.updated_at if row is not None else None
    pool_date = date.fromisoformat(row.trade_date) if row is not None and row.trade_date else None
    if calendar.dates:
        is_trading_day = calendar.is_trading_day(today)
    else:
        is_trading_day = today.weekday() < 5
    if (
        is_trading_day
        and row is not None
        and is_poll_window(local, calendar)
        and pool_date == today
    ):
        try:
            updated = datetime.fromisoformat(row.updated_at)
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=TZ)
            fresh = abs((local - updated).total_seconds()) <= POOL_TTL_SECONDS
        except (ValueError, TypeError):
            fresh = False
        if fresh:
            return {
                "mode": "realtime",
                "data_time": data_time,
                "trade_date": today.isoformat(),
                "latest_daily_date": latest_str,
            }
    if is_trading_day and latest is not None and (latest == today or local.time() >= time(15, 10)):
        return {
            "mode": "final",
            "data_time": data_time,
            "trade_date": latest.isoformat(),
            "latest_daily_date": latest_str,
        }
    return {
        "mode": "closed",
        "data_time": data_time,
        "trade_date": latest_str,
        "latest_daily_date": latest_str,
    }
