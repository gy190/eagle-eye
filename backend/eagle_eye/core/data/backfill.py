from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from eagle_eye.core.data.derived import compute_limit_daily
from eagle_eye.core.data.store import MarketStore, record_schema_version
from eagle_eye.core.timeutil import now_cn
from eagle_eye.db import SessionLocal
from eagle_eye.models import DataUpdateLog, JobProgress

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return now_cn().isoformat(timespec="seconds")


def _write_progress(progress_data: dict) -> None:
    try:
        with SessionLocal() as session:
            row = session.get(JobProgress, "backfill")
            payload = json.dumps(progress_data, ensure_ascii=False)
            if row is None:
                session.add(JobProgress(key="backfill", value_json=payload))
            else:
                row.value_json = payload
                row.updated_at = _now_iso()
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("write job_progress failed: %s", exc)


def _write_log(
    run_date: date, status: str, detail: dict, error: str | None, started_at: str
) -> None:
    try:
        with SessionLocal() as session:
            session.add(
                DataUpdateLog(
                    run_date=run_date.isoformat(),
                    run_type="backfill",
                    status=status,
                    detail_json=json.dumps(detail, ensure_ascii=False),
                    error=error,
                    started_at=started_at,
                    finished_at=_now_iso(),
                )
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("write data_update_logs failed: %s", exc)


def _apply_share_capital(store: MarketStore) -> None:
    share = store.read_share_capital()
    if share is None or share.empty:
        return
    daily = store.read_daily()
    if daily.empty:
        return
    share = share.copy()
    share["change_date"] = pd.to_datetime(share["change_date"], errors="coerce").dt.date
    share = share.dropna(subset=["change_date"])
    share["symbol"] = share["symbol"].astype(str)
    frames: list[pd.DataFrame] = []
    for sym, grp in share.groupby("symbol"):
        sub = daily[daily["symbol"] == sym]
        if sub.empty:
            continue
        left = sub.sort_values("trade_date").copy()
        left["_td"] = pd.to_datetime(left["trade_date"])
        right = grp.sort_values("change_date")[
            ["change_date", "total_shares", "float_shares"]
        ].copy()
        right["_cd"] = pd.to_datetime(right["change_date"])
        merged = pd.merge_asof(
            left, right.sort_values("_cd"), left_on="_td", right_on="_cd", direction="backward"
        )
        merged["total_mv"] = (
            pd.to_numeric(merged["close"], errors="coerce")
            * pd.to_numeric(merged["total_shares"], errors="coerce")
        ).round(2)
        merged["circ_mv"] = (
            pd.to_numeric(merged["close"], errors="coerce")
            * pd.to_numeric(merged["float_shares"], errors="coerce")
        ).round(2)
        frames.append(
            merged.drop(columns=["_td", "_cd", "change_date", "total_shares", "float_shares"])
        )
    if frames:
        store.write_daily(pd.concat(frames, ignore_index=True))


def _build_meta(basic: pd.DataFrame, meta_source: Any) -> pd.DataFrame:
    meta = basic.copy()
    meta["industry"] = None
    if meta_source is not None:
        try:
            industry_map = meta_source.fetch_industry_map()
            if industry_map is not None and not industry_map.empty:
                ind = dict(zip(industry_map["symbol"], industry_map["industry"], strict=False))
                meta["industry"] = meta["symbol"].map(lambda s: ind.get(s))
        except Exception as exc:  # noqa: BLE001
            logger.warning("industry map fetch failed: %s", exc)
    meta["is_st"] = meta["name"].fillna("").str.contains("ST|退", regex=True)
    meta["updated_at"] = _now_iso()
    return meta[["symbol", "name", "board", "list_date", "industry", "is_st", "updated_at"]]


def backfill(
    store: MarketStore,
    daily_source: Any,
    snapshot_source: Any,
    calendar_source: Any = None,
    start: date | None = None,
    end: date | None = None,
    symbols: list[str] | None = None,
    batch_size: int = 50,
    progress: Callable[[str, dict], None] | None = None,
    meta_source: Any = None,
) -> dict:
    if start is None or end is None:
        raise ValueError("start and end are required")
    started_at = _now_iso()
    failed: list[str] = []
    total_rows = 0

    basic = daily_source.fetch_stock_basic()
    meta = _build_meta(basic, meta_source)
    store.write_stock_meta(meta)

    if calendar_source is not None:
        try:
            dates = calendar_source.fetch_trade_calendar()
            if dates:
                store.write_calendar(list(dates))
        except Exception as exc:  # noqa: BLE001
            logger.warning("calendar fetch failed: %s", exc)

    targets = list(symbols) if symbols else basic["symbol"].tolist()
    buffer: list[pd.DataFrame] = []
    processed = 0
    for i, sym in enumerate(targets, start=1):
        try:
            df = daily_source.fetch_daily(sym, start, end)
            if df is not None and not df.empty:
                buffer.append(df)
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_daily(%s) failed: %s", sym, exc)
            failed.append(sym)
        if buffer and (len(buffer) >= batch_size or i == len(targets)):
            merged = pd.concat(buffer, ignore_index=True)
            store.write_daily(merged)
            total_rows += len(merged)
            buffer = []
        processed = i
        snapshot = {"done": processed, "total": len(targets), "failed": failed}
        _write_progress(snapshot)
        if progress is not None:
            progress("daily", snapshot)

    if meta_source is not None:
        try:
            concepts = meta_source.fetch_concept_map()
            if concepts is not None and not concepts.empty:
                store.write_stock_concepts(concepts)
        except Exception as exc:  # noqa: BLE001
            logger.warning("concept map fetch failed: %s", exc)
        sc_frames: list[pd.DataFrame] = []
        for sym in basic["symbol"].tolist():
            try:
                sc = meta_source.fetch_share_capital(sym)
                if sc is not None and not sc.empty:
                    sc_frames.append(sc)
            except Exception as exc:  # noqa: BLE001
                logger.warning("share capital(%s) failed: %s", sym, exc)
        if sc_frames:
            store.write_share_capital(pd.concat(sc_frames, ignore_index=True))
            _apply_share_capital(store)

    if snapshot_source is not None and hasattr(snapshot_source, "fetch_index_daily"):
        try:
            idx = snapshot_source.fetch_index_daily("000300.SH", start, end)
            if idx is not None and not idx.empty:
                store.write_index("000300.SH", idx)
        except Exception as exc:  # noqa: BLE001
            logger.warning("index fetch failed: %s", exc)

    daily_all = store.read_daily()
    meta_all = store.read_stock_meta()
    calendar = store.read_calendar()
    limit_df = compute_limit_daily(daily_all, meta_all, calendar)
    store.write_limit_daily(limit_df)

    result = {"symbols": processed, "rows": total_rows, "failed": failed}
    status = "ok" if not failed else "partial"
    _write_log(end, status, result, None, started_at)
    _write_progress({"done": processed, "total": len(targets), "failed": failed, "status": status})
    record_schema_version()
    return result
