from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
import pandas as pd

from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.schemas import LimitQuery

SORT_COLUMNS = {
    "consecutive_boards",
    "close",
    "pct_chg",
    "amount",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "list_days",
    "first_seal_time",
}

META_COLUMNS = ["symbol", "name", "board", "list_date", "industry", "is_st", "updated_at"]
CONCEPT_COLUMNS = ["symbol", "concept"]
SHARE_CAPITAL_COLUMNS = ["symbol", "change_date", "total_shares", "float_shares"]
CALENDAR_COLUMNS = ["trade_date"]
INDEX_COLUMNS = ["trade_date", "open", "high", "low", "close", "volume", "amount"]

DATA_SCHEMA_VERSION = 1

_KIND_SQL = {
    "up": "l.limit_status = '涨停'",
    "down": "l.limit_status = '跌停'",
    "broken": "l.limit_status = '炸板'",
    "consecutive": "l.limit_status = '涨停' AND l.consecutive_boards >= 2",
}


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return value
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean_value(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


def apply_limit_filters(
    df: pd.DataFrame,
    q: LimitQuery,
    trade_date: date | None = None,
    concepts: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Apply LimitQuery filters/sorting to an in-memory frame (used for the realtime pool)."""
    if df is None or df.empty:
        return pd.DataFrame(columns=df.columns if df is not None else [])
    out = df.copy()
    if "trade_date" in out.columns:
        out["trade_date"] = pd.to_datetime(out["trade_date"]).dt.date
    target_date = q.trade_date or trade_date
    if target_date is not None and "trade_date" in out.columns:
        out = out[out["trade_date"] == target_date]
    if q.kind == "up":
        out = out[out["limit_status"] == "涨停"]
    elif q.kind == "down":
        out = out[out["limit_status"] == "跌停"]
    elif q.kind == "broken":
        out = out[out["limit_status"] == "炸板"]
    elif q.kind == "consecutive":
        out = out[(out["limit_status"] == "涨停") & (out["consecutive_boards"] >= 2)]
    if q.board:
        out = out[out["board"] == q.board]
    if q.industry:
        out = out[out["industry"] == q.industry]
    if q.is_st is not None:
        out = out[out["is_st"].astype(bool) == q.is_st]
    if q.min_boards is not None:
        out = out[out["consecutive_boards"] >= q.min_boards]
    if q.min_mv is not None:
        out = out[out["circ_mv"] >= q.min_mv]
    if q.max_mv is not None:
        out = out[out["circ_mv"] <= q.max_mv]
    if q.min_amount is not None:
        out = out[out["amount"] >= q.min_amount]
    if q.max_amount is not None:
        out = out[out["amount"] <= q.max_amount]
    if q.min_turnover is not None:
        out = out[out["turnover_rate"] >= q.min_turnover]
    if q.max_turnover is not None:
        out = out[out["turnover_rate"] <= q.max_turnover]
    if q.min_volume_ratio is not None:
        out = out[out["volume_ratio"] >= q.min_volume_ratio]
    if q.max_volume_ratio is not None:
        out = out[out["volume_ratio"] <= q.max_volume_ratio]
    if q.min_price is not None:
        out = out[out["close"] >= q.min_price]
    if q.max_price is not None:
        out = out[out["close"] <= q.max_price]
    if q.min_list_days is not None:
        out = out[out["list_days"] >= q.min_list_days]
    if q.keyword:
        kw = str(q.keyword)
        mask = out["symbol"].astype(str).str.contains(kw, case=False, regex=False) | out[
            "name"
        ].astype(str).str.contains(kw, case=False, regex=False)
        out = out[mask]
    if q.concept:
        if concepts is None or concepts.empty:
            return out.iloc[0:0]
        symbols = set(concepts.loc[concepts["concept"] == q.concept, "symbol"].astype(str))
        out = out[out["symbol"].astype(str).isin(symbols)]
    sort_col = q.sort_by if q.sort_by in SORT_COLUMNS else "consecutive_boards"
    ascending = q.order == "asc"
    if sort_col in out.columns:
        out = out.sort_values([sort_col, "symbol"], ascending=[ascending, True], kind="mergesort")
    return out.reset_index(drop=True)


class MarketStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.market_dir = self.data_dir / "market"
        self.daily_dir = self.market_dir / "daily"
        self.limit_dir = self.market_dir / "limit_daily"
        self.index_dir = self.market_dir / "index"

    # ---- file helpers ----
    def _write_atomic(self, df: pd.DataFrame, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        df.to_parquet(tmp, index=False)
        os.replace(tmp, path)

    def _read_file(self, path: Path, columns: list[str]) -> pd.DataFrame:
        if not path.is_file():
            return pd.DataFrame(columns=columns)
        return pd.read_parquet(path)

    def _write_partitioned(self, df: pd.DataFrame, base_dir: Path) -> None:
        if df is None or df.empty:
            return
        work = df.copy()
        years = pd.to_datetime(work["trade_date"], errors="coerce").dt.year
        for year in sorted(years.dropna().unique()):
            part = work[years == year].copy()
            path = base_dir / f"{int(year)}.parquet"
            if path.is_file():
                existing = pd.read_parquet(path)
                merged = pd.concat([existing, part], ignore_index=True)
            else:
                merged = part.reset_index(drop=True)
            merged = merged.drop_duplicates(subset=["symbol", "trade_date"], keep="last")
            merged = merged.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
            self._write_atomic(merged, path)

    def _read_partitioned(self, base_dir: Path) -> pd.DataFrame:
        if not base_dir.is_dir():
            return pd.DataFrame()
        files = sorted(base_dir.glob("*.parquet"))
        if not files:
            return pd.DataFrame()
        return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)

    def _glob(self, base_dir: Path) -> str | None:
        if not base_dir.is_dir():
            return None
        if not any(base_dir.glob("*.parquet")):
            return None
        return str(base_dir / "*.parquet").replace("\\", "/")

    def _con(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect()

    # ---- daily ----
    def write_daily(self, df: pd.DataFrame) -> None:
        self._write_partitioned(df, self.daily_dir)

    def read_daily(
        self,
        start: date | None = None,
        end: date | None = None,
        symbols: list[str] | None = None,
    ) -> pd.DataFrame:
        df = self._read_partitioned(self.daily_dir)
        if df.empty:
            return df
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        if start is not None:
            df = df[df["trade_date"] >= start]
        if end is not None:
            df = df[df["trade_date"] <= end]
        if symbols:
            df = df[df["symbol"].isin(symbols)]
        return df.sort_values(["symbol", "trade_date"]).reset_index(drop=True)

    def latest_daily_date(self) -> date | None:
        glob = self._glob(self.daily_dir)
        if glob is None:
            return None
        with self._con() as con:
            row = con.execute("SELECT max(trade_date) FROM read_parquet(?)", [glob]).fetchone()
        if not row or row[0] is None:
            return None
        value = row[0]
        return value if isinstance(value, date) else pd.Timestamp(value).date()

    def daily_dates_between(self, start: date, end: date) -> set[date]:
        glob = self._glob(self.daily_dir)
        if glob is None:
            return set()
        with self._con() as con:
            rows = con.execute(
                "SELECT DISTINCT trade_date FROM read_parquet(?) WHERE trade_date BETWEEN ? AND ?",
                [glob, start, end],
            ).fetchall()
        out: set[date] = set()
        for (value,) in rows:
            if value is None:
                continue
            out.add(value if isinstance(value, date) else pd.Timestamp(value).date())
        return out

    def latest_daily(self, symbol: str) -> dict | None:
        glob = self._glob(self.daily_dir)
        if glob is None:
            return None
        with self._con() as con:
            df = con.execute(
                "SELECT * FROM read_parquet(?) WHERE symbol = ? ORDER BY trade_date DESC LIMIT 1",
                [glob, symbol],
            ).fetchdf()
        if df.empty:
            return None
        return records(df)[0]

    # ---- limit_daily ----
    def write_limit_daily(self, df: pd.DataFrame) -> None:
        self._write_partitioned(df, self.limit_dir)

    def read_limit_daily(self, trade_date: date | None = None) -> pd.DataFrame:
        df = self._read_partitioned(self.limit_dir)
        if df.empty:
            return df
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        if trade_date is not None:
            df = df[df["trade_date"] == trade_date]
        return df.reset_index(drop=True)

    def list_limit_dates(self) -> list[str]:
        glob = self._glob(self.limit_dir)
        if glob is None:
            return []
        with self._con() as con:
            rows = con.execute(
                "SELECT DISTINCT strftime(trade_date, '%Y-%m-%d') AS d "
                "FROM read_parquet(?) ORDER BY d DESC",
                [glob],
            ).fetchall()
        return [r[0] for r in rows if r[0] is not None]

    def last_boards_before(self, trade_date: date) -> dict[str, int]:
        glob = self._glob(self.limit_dir)
        if glob is None:
            return {}
        prev: date | None = None
        cal = self.read_calendar()
        if cal.dates:
            try:
                prev = cal.prev_trading_day(trade_date)
            except ValueError:
                prev = None
        with self._con() as con:
            if prev is not None:
                rows = con.execute(
                    "SELECT symbol, consecutive_boards FROM read_parquet(?) "
                    "WHERE trade_date = ? AND limit_status = '涨停'",
                    [glob, prev],
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT symbol, consecutive_boards FROM read_parquet(?) "
                    "WHERE trade_date = (SELECT max(trade_date) FROM read_parquet(?) "
                    "WHERE trade_date < ?) AND limit_status = '涨停'",
                    [glob, glob, trade_date],
                ).fetchall()
        return {str(s): int(b or 0) for s, b in rows}

    def _latest_limit_date(self) -> date | None:
        dates = self.list_limit_dates()
        if not dates:
            return None
        return date.fromisoformat(dates[0])

    def query_limit_stocks(self, q: LimitQuery) -> tuple[list[dict], int]:
        glob = self._glob(self.limit_dir)
        if glob is None:
            return [], 0
        target_date = q.trade_date or self._latest_limit_date()
        if target_date is None:
            return [], 0
        where: list[str] = ["l.trade_date = ?"]
        params: list[Any] = [glob, target_date]
        if q.kind:
            where.append(_KIND_SQL[q.kind])
        if q.board:
            where.append("l.board = ?")
            params.append(q.board)
        if q.industry:
            where.append("l.industry = ?")
            params.append(q.industry)
        if q.is_st is not None:
            where.append("l.is_st = ?")
            params.append(bool(q.is_st))
        if q.min_boards is not None:
            where.append("l.consecutive_boards >= ?")
            params.append(q.min_boards)
        if q.min_mv is not None:
            where.append("l.circ_mv >= ?")
            params.append(q.min_mv)
        if q.max_mv is not None:
            where.append("l.circ_mv <= ?")
            params.append(q.max_mv)
        if q.min_amount is not None:
            where.append("l.amount >= ?")
            params.append(q.min_amount)
        if q.max_amount is not None:
            where.append("l.amount <= ?")
            params.append(q.max_amount)
        if q.min_turnover is not None:
            where.append("l.turnover_rate >= ?")
            params.append(q.min_turnover)
        if q.max_turnover is not None:
            where.append("l.turnover_rate <= ?")
            params.append(q.max_turnover)
        if q.min_volume_ratio is not None:
            where.append("l.volume_ratio >= ?")
            params.append(q.min_volume_ratio)
        if q.max_volume_ratio is not None:
            where.append("l.volume_ratio <= ?")
            params.append(q.max_volume_ratio)
        if q.min_price is not None:
            where.append("l.close >= ?")
            params.append(q.min_price)
        if q.max_price is not None:
            where.append("l.close <= ?")
            params.append(q.max_price)
        if q.min_list_days is not None:
            where.append("l.list_days >= ?")
            params.append(q.min_list_days)
        if q.keyword:
            where.append("(l.symbol LIKE ? OR l.name LIKE ?)")
            like = f"%{q.keyword}%"
            params.extend([like, like])
        if q.concept:
            concepts_path = self.market_dir / "stock_concepts.parquet"
            if not concepts_path.is_file():
                return [], 0
            where.append(
                "EXISTS (SELECT 1 FROM read_parquet(?) c "
                "WHERE c.symbol = l.symbol AND c.concept = ?)"
            )
            params.extend([str(concepts_path).replace("\\", "/"), q.concept])
        where_sql = " AND ".join(where)
        sort_col = q.sort_by if q.sort_by in SORT_COLUMNS else "consecutive_boards"
        order = "ASC" if q.order == "asc" else "DESC"
        page = max(1, q.page)
        page_size = min(max(1, q.page_size), 500)
        with self._con() as con:
            total = con.execute(
                f"SELECT COUNT(*) FROM read_parquet(?) l WHERE {where_sql}", params
            ).fetchone()[0]
            df = con.execute(
                f"SELECT l.* FROM read_parquet(?) l WHERE {where_sql} "
                f"ORDER BY l.{sort_col} {order}, l.symbol ASC LIMIT ? OFFSET ?",
                [*params, page_size, (page - 1) * page_size],
            ).fetchdf()
        return records(df), int(total)

    def query_limit_summary(self, trade_date: date) -> dict:
        glob = self._glob(self.limit_dir)
        empty = {
            "limit_up_count": 0,
            "limit_down_count": 0,
            "broken_count": 0,
            "consecutive_count": 0,
            "max_boards": 0,
            "ladder": [],
        }
        if glob is None:
            return empty
        with self._con() as con:
            row = con.execute(
                "SELECT "
                "COALESCE(SUM(CASE WHEN limit_status = '涨停' THEN 1 ELSE 0 END), 0), "
                "COALESCE(SUM(CASE WHEN limit_status = '跌停' THEN 1 ELSE 0 END), 0), "
                "COALESCE(SUM(CASE WHEN limit_status = '炸板' THEN 1 ELSE 0 END), 0), "
                "COALESCE(SUM(CASE WHEN limit_status = '涨停' AND consecutive_boards >= 2 "
                "THEN 1 ELSE 0 END), 0), "
                "COALESCE(MAX(CASE WHEN limit_status = '涨停' THEN consecutive_boards ELSE 0 END), 0) "
                "FROM read_parquet(?) WHERE trade_date = ?",
                [glob, trade_date],
            ).fetchone()
            ladder_rows = con.execute(
                "SELECT consecutive_boards, symbol, name, industry FROM read_parquet(?) "
                "WHERE trade_date = ? AND limit_status = '涨停' AND consecutive_boards >= 2 "
                "ORDER BY consecutive_boards DESC, symbol ASC",
                [glob, trade_date],
            ).fetchall()
        ladder: dict[int, list[dict]] = {}
        for boards, symbol, name, industry in ladder_rows:
            ladder.setdefault(int(boards), []).append(
                {"symbol": symbol, "name": name, "industry": industry}
            )
        return {
            "limit_up_count": int(row[0]),
            "limit_down_count": int(row[1]),
            "broken_count": int(row[2]),
            "consecutive_count": int(row[3]),
            "max_boards": int(row[4]),
            "ladder": [
                {"boards": boards, "stocks": stocks}
                for boards, stocks in sorted(ladder.items(), reverse=True)
            ],
        }

    def query_kline(
        self,
        symbol: str,
        start: date | None = None,
        end: date | None = None,
        adjust: Literal["qfq", "hfq", "none"] = "qfq",
    ) -> list[dict]:
        glob = self._glob(self.daily_dir)
        if glob is None:
            return []
        where = ["symbol = ?"]
        params: list[Any] = [glob, symbol]
        if start is not None:
            where.append("trade_date >= ?")
            params.append(start)
        if end is not None:
            where.append("trade_date <= ?")
            params.append(end)
        with self._con() as con:
            df = con.execute(
                f"SELECT * FROM read_parquet(?) WHERE {' AND '.join(where)} "
                "ORDER BY trade_date ASC",
                params,
            ).fetchdf()
            latest_row = con.execute(
                "SELECT max(adj_factor) FROM read_parquet(?) WHERE symbol = ?", [glob, symbol]
            ).fetchone()
        if df.empty:
            return []
        df = df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
        if df.empty:
            return []
        limit_glob = self._glob(self.limit_dir)
        limit_map: dict[str, str] = {}
        if limit_glob is not None:
            with self._con() as con2:
                rows = con2.execute(
                    "SELECT trade_date, limit_status FROM read_parquet(?) WHERE symbol = ?",
                    [limit_glob, symbol],
                ).fetchall()
            for d, st in rows:
                if d is None:
                    continue
                key = d.isoformat() if isinstance(d, date) else pd.Timestamp(d).date().isoformat()
                limit_map[key] = st
        latest_adj = float(latest_row[0]) if latest_row and latest_row[0] is not None else 1.0
        items: list[dict] = []
        for row in df.to_dict(orient="records"):
            factor = float(row.get("adj_factor") or 1.0)
            if adjust == "qfq":
                scale = factor / latest_adj if latest_adj else 1.0
            elif adjust == "hfq":
                scale = factor
            else:
                scale = 1.0
            pre_close = row.get("pre_close")
            close = row.get("close")
            pct_chg = None
            if (
                pre_close is not None
                and not pd.isna(pre_close)
                and pre_close > 0
                and close is not None
            ):
                pct_chg = round((float(close) / float(pre_close) - 1) * 100, 2)
            trade_date = row.get("trade_date")
            if isinstance(trade_date, pd.Timestamp):
                trade_date = trade_date.date().isoformat()
            elif isinstance(trade_date, date):
                trade_date = trade_date.isoformat()
            items.append(
                {
                    "trade_date": trade_date,
                    "open": round(float(row["open"]) * scale, 4),
                    "high": round(float(row["high"]) * scale, 4),
                    "low": round(float(row["low"]) * scale, 4),
                    "close": round(float(row["close"]) * scale, 4),
                    "volume": _clean_value(row.get("volume")),
                    "amount": _clean_value(row.get("amount")),
                    "pct_chg": pct_chg,
                    "limit_status": limit_map.get(trade_date),
                }
            )
        return items

    # ---- meta / concepts / share capital / calendar / index ----
    def write_stock_meta(self, df: pd.DataFrame) -> None:
        self._write_atomic(df, self.market_dir / "stock_meta.parquet")

    def read_stock_meta(self) -> pd.DataFrame:
        return self._read_file(self.market_dir / "stock_meta.parquet", META_COLUMNS)

    def write_stock_concepts(self, df: pd.DataFrame) -> None:
        self._write_atomic(df, self.market_dir / "stock_concepts.parquet")

    def read_stock_concepts(self) -> pd.DataFrame:
        return self._read_file(self.market_dir / "stock_concepts.parquet", CONCEPT_COLUMNS)

    def write_share_capital(self, df: pd.DataFrame) -> None:
        self._write_atomic(df, self.market_dir / "share_capital.parquet")

    def read_share_capital(self) -> pd.DataFrame:
        return self._read_file(self.market_dir / "share_capital.parquet", SHARE_CAPITAL_COLUMNS)

    def write_calendar(self, dates: list[date]) -> None:
        df = pd.DataFrame({"trade_date": sorted(set(dates))})
        self._write_atomic(df, self.market_dir / "calendar.parquet")

    def read_calendar(self) -> TradingCalendar:
        df = self._read_file(self.market_dir / "calendar.parquet", CALENDAR_COLUMNS)
        if df.empty:
            return TradingCalendar([])
        return TradingCalendar(pd.to_datetime(df["trade_date"]).dt.date.tolist())

    def write_index(self, symbol: str, df: pd.DataFrame) -> None:
        self._write_atomic(df, self.index_dir / f"{symbol}.parquet")

    def read_index(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        df = self._read_file(self.index_dir / f"{symbol}.parquet", INDEX_COLUMNS)
        if df.empty:
            return df
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        return df[(df["trade_date"] >= start) & (df["trade_date"] <= end)].reset_index(drop=True)


def record_schema_version() -> None:
    """Best-effort write of DATA_SCHEMA_VERSION into app_settings."""
    import json
    import logging

    from eagle_eye.db import SessionLocal
    from eagle_eye.models import AppSetting

    try:
        with SessionLocal() as session:
            row = session.get(AppSetting, "data_schema_version")
            payload = json.dumps(DATA_SCHEMA_VERSION)
            if row is None:
                session.add(AppSetting(key="data_schema_version", value_json=payload))
            else:
                row.value_json = payload
            session.commit()
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).warning("record schema version failed: %s", exc)
