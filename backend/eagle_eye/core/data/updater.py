from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

import pandas as pd

from eagle_eye.core.data.derived import compute_limit_daily
from eagle_eye.core.data.store import MarketStore, record_schema_version
from eagle_eye.core.symbols import board_of
from eagle_eye.core.timeutil import TZ, now_cn
from eagle_eye.db import SessionLocal
from eagle_eye.models import DataUpdateLog

logger = logging.getLogger(__name__)


class UpdateError(Exception):
    pass


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return now_cn()
    if now.tzinfo is None:
        return now.replace(tzinfo=TZ)
    return now.astimezone(TZ)


def _now_iso() -> str:
    return now_cn().isoformat(timespec="seconds")


def _write_log(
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
                    finished_at=_now_iso(),
                )
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("write data_update_logs failed: %s", exc)


def _validate_snapshot(snap: pd.DataFrame | None, min_rows: int) -> None:
    if snap is None or len(snap) < min_rows:
        count = 0 if snap is None else len(snap)
        raise UpdateError(f"snapshot rows {count} < min_rows {min_rows}")
    required = ["symbol", "close", "pre_close", "open", "high", "low"]
    for col in required:
        if col not in snap.columns:
            raise UpdateError(f"snapshot missing column: {col}")
    price_cols = ["close", "pre_close", "open", "high", "low"]
    if snap[price_cols].isna().any().any():
        raise UpdateError("snapshot contains null prices")
    if (snap[["close", "pre_close"]] <= 0).any().any():
        raise UpdateError("snapshot contains non-positive prices")
    tol = 0.01
    bad = (snap["low"] > snap[["open", "close"]].min(axis=1) + tol) | (
        snap["high"] < snap[["open", "close"]].max(axis=1) - tol
    )
    if bad.any():
        raise UpdateError(f"snapshot OHLC inconsistent for {int(bad.sum())} rows")


def _safe_pool(source: Any, method: str, trade_date: date, warnings: list[str]) -> pd.DataFrame:
    try:
        df = getattr(source, method)(trade_date)
        return df if df is not None else pd.DataFrame()
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"{method} failed: {exc}")
        logger.warning("%s failed: %s", method, exc)
        return pd.DataFrame()


def _to_map(df: pd.DataFrame) -> dict[str, dict]:
    if df is None or df.empty or "symbol" not in df.columns:
        return {}
    return {str(row["symbol"]): row for row in df.to_dict(orient="records")}


def _update_meta(
    store: MarketStore,
    snap: pd.DataFrame,
    zt_map: dict[str, dict],
    trade_date: date | None = None,
) -> None:
    meta = store.read_stock_meta()
    snap_map = {str(r["symbol"]): r for r in snap.to_dict(orient="records")}
    rows: list[dict] = []
    seen: set[str] = set()
    if not meta.empty:
        for row in meta.to_dict(orient="records"):
            sym = str(row["symbol"])
            seen.add(sym)
            snap_row = snap_map.get(sym)
            if snap_row is not None:
                row["name"] = snap_row.get("name") or row.get("name")
                row["is_st"] = bool(snap_row.get("is_st"))
            industry = zt_map.get(sym, {}).get("industry")
            if industry is not None and not pd.isna(industry):
                row["industry"] = industry
            row["updated_at"] = _now_iso()
            rows.append(row)
    for sym, snap_row in snap_map.items():
        if sym in seen:
            continue
        industry = zt_map.get(sym, {}).get("industry")
        rows.append(
            {
                "symbol": sym,
                "name": snap_row.get("name"),
                "board": board_of(sym),
                "list_date": trade_date,
                "industry": industry if industry is not None and not pd.isna(industry) else None,
                "is_st": bool(snap_row.get("is_st")),
                "updated_at": _now_iso(),
            }
        )
    if rows:
        store.write_stock_meta(pd.DataFrame(rows))


def update_daily(
    store: MarketStore,
    snapshot_source: Any,
    trade_date: date | None = None,
    now: datetime | None = None,
    min_rows: int = 3000,
) -> dict:
    started_at = _now_iso()
    local_now = _local_now(now)
    if trade_date is None:
        trade_date = local_now.date()

    calendar = store.read_calendar()
    if calendar.dates:
        if not calendar.is_trading_day(trade_date):
            return {
                "trade_date": trade_date.isoformat(),
                "skipped": True,
                "rows": 0,
                "limit_rows": 0,
                "warnings": [],
            }
    elif trade_date.weekday() >= 5:
        return {
            "trade_date": trade_date.isoformat(),
            "skipped": True,
            "rows": 0,
            "limit_rows": 0,
            "warnings": [],
        }

    try:
        snap = snapshot_source.fetch_spot()
        if snap is not None and not snap.empty:
            snap = snap.copy()
            price_cols = ["open", "high", "low", "close", "pre_close"]
            for col in price_cols:
                if col in snap.columns:
                    snap[col] = pd.to_numeric(snap[col], errors="coerce")
            if all(col in snap.columns for col in price_cols):
                tradable = (
                    snap[price_cols].notna().all(axis=1)
                    & (snap["close"] > 0)
                    & (snap["pre_close"] > 0)
                )
                snap = snap[tradable].reset_index(drop=True)
        _validate_snapshot(snap, min_rows)
    except UpdateError as exc:
        _write_log(trade_date, "failed", None, str(exc), started_at)
        raise
    except Exception as exc:
        err = UpdateError(f"snapshot fetch failed: {exc}")
        _write_log(trade_date, "failed", None, str(err), started_at)
        raise err from exc

    prev_date: date | None = None
    if calendar.dates:
        try:
            prev_date = calendar.prev_trading_day(trade_date)
        except ValueError:
            prev_date = None
    prev_map: dict[str, dict] = {}
    if prev_date is not None:
        prev_daily = store.read_daily(end=prev_date)
        if not prev_daily.empty:
            latest = prev_daily.sort_values("trade_date").groupby("symbol").tail(1)
            prev_map = {str(r["symbol"]): r for r in latest.to_dict(orient="records")}

    daily_rows: list[dict] = []
    for row in snap.to_dict(orient="records"):
        sym = str(row["symbol"])
        prev = prev_map.get(sym)
        if prev is None:
            factor = 1.0
        else:
            prev_close = float(prev["close"])
            prev_factor = float(prev.get("adj_factor") or 1.0)
            pre_close = float(row["pre_close"])
            if pre_close > 0 and abs(prev_close - pre_close) > 0.005:
                factor = round(prev_factor * prev_close / pre_close, 6)
            else:
                factor = prev_factor
        daily_rows.append(
            {
                "symbol": sym,
                "trade_date": trade_date,
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "pre_close": row["pre_close"],
                "volume": row.get("volume"),
                "amount": row.get("amount"),
                "adj_factor": factor,
                "turnover_rate": row.get("turnover_rate"),
                "volume_ratio": row.get("volume_ratio"),
                "total_mv": row.get("total_mv"),
                "circ_mv": row.get("circ_mv"),
                "pe_ttm": row.get("pe_ttm"),
                "pb_mrq": row.get("pb_mrq"),
                "is_st": bool(row.get("is_st")),
                "trade_status": "交易",
                "name": row.get("name"),
            }
        )
    today_daily = pd.DataFrame(daily_rows)
    store.write_daily(today_daily)

    window_start = trade_date
    if calendar.dates:
        try:
            window_start = calendar.shift(trade_date, -14)
        except ValueError:
            window_start = calendar.dates[0]
    window_daily = store.read_daily(start=window_start, end=trade_date)
    initial_boards = store.last_boards_before(window_start) if calendar.dates else {}
    meta = store.read_stock_meta()
    limit_all = compute_limit_daily(window_daily, meta, calendar, initial_boards=initial_boards)
    if limit_all.empty:
        limit_today = limit_all
    else:
        limit_today = limit_all[limit_all["trade_date"] == trade_date].reset_index(drop=True)

    warnings: list[str] = []
    zt = _safe_pool(snapshot_source, "fetch_zt_pool", trade_date, warnings)
    dt_pool = _safe_pool(snapshot_source, "fetch_dt_pool", trade_date, warnings)
    zb_pool = _safe_pool(snapshot_source, "fetch_zb_pool", trade_date, warnings)
    zt_map = _to_map(zt)
    dt_map = _to_map(dt_pool)
    zb_map = _to_map(zb_pool)

    if not limit_today.empty:
        enriched: list[dict] = []
        for row in limit_today.to_dict(orient="records"):
            sym = str(row["symbol"])
            if row["limit_status"] == "涨停" and sym in zt_map:
                info = zt_map[sym]
                for key in [
                    "seal_amount",
                    "first_seal_time",
                    "last_seal_time",
                    "open_times",
                    "zt_stat",
                ]:
                    if key in info:
                        row[key] = info[key]
                pool_boards = info.get("consecutive_boards")
                if (
                    pool_boards is not None
                    and not pd.isna(pool_boards)
                    and int(pool_boards) != int(row["consecutive_boards"])
                ):
                    warnings.append(
                        f"{sym} consecutive_boards mismatch: derived "
                        f"{int(row['consecutive_boards'])} vs pool {int(pool_boards)}"
                    )
            elif row["limit_status"] == "跌停" and sym in dt_map:
                info = dt_map[sym]
                for key in ["seal_amount", "last_seal_time"]:
                    if key in info:
                        row[key] = info[key]
            elif row["limit_status"] == "炸板" and sym in zb_map:
                info = zb_map[sym]
                if "open_times" in info:
                    row["open_times"] = info["open_times"]
            enriched.append(row)
        limit_today = pd.DataFrame(enriched)
        store.write_limit_daily(limit_today)

    _update_meta(store, snap, zt_map, trade_date)

    res = {
        "trade_date": trade_date.isoformat(),
        "skipped": False,
        "rows": len(today_daily),
        "limit_rows": len(limit_today),
        "warnings": warnings,
    }
    _write_log(trade_date, "ok", res, None, started_at)
    record_schema_version()
    return res
