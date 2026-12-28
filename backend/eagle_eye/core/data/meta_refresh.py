from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from eagle_eye.core.data.store import MarketStore
from eagle_eye.core.timeutil import TZ, now_cn

logger = logging.getLogger(__name__)


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return now_cn()
    if now.tzinfo is None:
        return now.replace(tzinfo=TZ)
    return now.astimezone(TZ)


def refresh_meta(
    store: MarketStore, daily_source: Any, akshare_source: Any, now: datetime | None = None
) -> dict:
    local = _local_now(now)
    today = local.date()
    warnings: list[str] = []

    existing = store.read_stock_meta()
    existing_map = (
        {str(r["symbol"]): r for r in existing.to_dict(orient="records")}
        if not existing.empty
        else {}
    )

    try:
        basic = daily_source.fetch_stock_basic()
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"fetch_stock_basic failed: {exc}")
        logger.warning("fetch_stock_basic failed: %s", exc)
        basic = pd.DataFrame(columns=["symbol", "name", "board", "list_date"])

    industry_map: dict[str, str] = {}
    try:
        ind_df = akshare_source.fetch_industry_map()
        if ind_df is not None and not ind_df.empty:
            industry_map = dict(zip(ind_df["symbol"], ind_df["industry"], strict=False))
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"fetch_industry_map failed: {exc}")
        logger.warning("fetch_industry_map failed: %s", exc)

    new_symbols: list[str] = []
    rows: list[dict] = []
    seen: set[str] = set()
    for row in basic.to_dict(orient="records"):
        sym = str(row["symbol"])
        seen.add(sym)
        old = existing_map.get(sym, {})
        list_date = row.get("list_date")
        if list_date is None or (not isinstance(list_date, str) and pd.isna(list_date)):
            list_date = old.get("list_date")
        name = row.get("name") or old.get("name")
        rows.append(
            {
                "symbol": sym,
                "name": name,
                "board": row.get("board") or old.get("board"),
                "list_date": list_date,
                "industry": industry_map.get(sym) or old.get("industry"),
                "is_st": "ST" in str(name) or "退" in str(name),
                "updated_at": local.isoformat(timespec="seconds"),
            }
        )
        if sym not in existing_map:
            new_symbols.append(sym)
    for sym, old in existing_map.items():
        if sym in seen:
            continue
        row = dict(old)
        if industry_map.get(sym):
            row["industry"] = industry_map[sym]
        rows.append(row)
    if rows:
        store.write_stock_meta(pd.DataFrame(rows))

    concepts_count = 0
    try:
        concepts = akshare_source.fetch_concept_map()
        if concepts is not None and not concepts.empty:
            store.write_stock_concepts(concepts)
            concepts_count = len(concepts)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"fetch_concept_map failed: {exc}")
        logger.warning("fetch_concept_map failed: %s", exc)

    calendar_updated = False
    try:
        calendar = store.read_calendar()
        max_date = max(calendar.dates) if calendar.dates else None
        if max_date is None or max_date < today + timedelta(days=30):
            dates = akshare_source.fetch_trade_calendar()
            if dates:
                store.write_calendar(list(dates))
                calendar_updated = True
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"calendar refresh failed: {exc}")
        logger.warning("calendar refresh failed: %s", exc)

    return {
        "stocks": len(rows),
        "new_symbols": new_symbols,
        "concepts": concepts_count,
        "calendar_updated": calendar_updated,
        "warnings": warnings,
    }


def refresh_share_capital(
    store: MarketStore, akshare_source: Any, symbols: list[str] | None = None
) -> dict:
    existing = store.read_share_capital()
    have = (
        set(existing["symbol"].astype(str))
        if not existing.empty and "symbol" in existing.columns
        else set()
    )
    if symbols is None:
        meta = store.read_stock_meta()
        targets = (
            [str(s) for s in meta["symbol"].tolist() if str(s) not in have]
            if not meta.empty
            else []
        )
    else:
        targets = list(symbols)
    frames: list[pd.DataFrame] = []
    failed: list[str] = []
    for sym in targets:
        try:
            df = akshare_source.fetch_share_capital(sym)
            if df is not None and not df.empty:
                frames.append(df)
        except Exception as exc:  # noqa: BLE001
            failed.append(sym)
            logger.warning("fetch_share_capital(%s) failed: %s", sym, exc)
    if frames:
        parts = [existing] if not existing.empty else []
        combined = pd.concat([*parts, *frames], ignore_index=True)
        combined = combined.drop_duplicates(subset=["symbol", "change_date"], keep="last")
        store.write_share_capital(combined)
    return {"updated": len(frames), "failed": failed}


class AkShareMetaSource:
    def fetch_trade_calendar(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_trade_calendar()

    def fetch_industry_map(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_industry_map()

    def fetch_concept_map(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_concept_map()

    def fetch_share_capital(self, symbol: str):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_share_capital(symbol)
