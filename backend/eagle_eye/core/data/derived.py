from datetime import date

import pandas as pd

from eagle_eye.core.calendar import TradingCalendar
from eagle_eye.core.limit_rules import (
    classify_bar,
    limit_pct,
    limit_prices,
    next_consecutive_boards,
)

LIMIT_COLUMNS = [
    "symbol",
    "trade_date",
    "name",
    "board",
    "is_st",
    "list_days",
    "close",
    "pct_chg",
    "open",
    "high",
    "low",
    "pre_close",
    "amplitude",
    "volume",
    "amount",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "pe_ttm",
    "pb_mrq",
    "industry",
    "limit_status",
    "consecutive_boards",
    "limit_up_price",
    "limit_down_price",
    "zt_count_10d",
    "seal_amount",
    "first_seal_time",
    "last_seal_time",
    "open_times",
    "zt_stat",
]
_ENRICH_DEFAULTS = {
    "seal_amount": None,
    "first_seal_time": None,
    "last_seal_time": None,
    "open_times": None,
    "zt_stat": None,
}


def _to_date(value: object) -> date | None:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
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
    return None


def _as_bool(value: object) -> bool:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return False
    return bool(value)


def compute_limit_daily(
    daily: pd.DataFrame,
    meta: pd.DataFrame,
    calendar: TradingCalendar,
    initial_boards: dict[str, int] | None = None,
) -> pd.DataFrame:
    if daily is None or daily.empty:
        return pd.DataFrame(columns=LIMIT_COLUMNS)
    initial_boards = initial_boards or {}
    meta_map: dict[str, dict] = {}
    if meta is not None and not meta.empty:
        for row in meta.to_dict(orient="records"):
            meta_map[str(row["symbol"])] = row

    df = daily.copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    df = df.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    cal_dates = calendar.dates
    cal_first = cal_dates[0] if cal_dates else None
    global_first = df["trade_date"].min()

    out_rows: list[dict] = []
    for symbol, group in df.groupby("symbol", sort=False):
        group = group.sort_values("trade_date")
        m = meta_map.get(str(symbol), {})
        board = m.get("board")
        industry = m.get("industry")
        list_date = _to_date(m.get("list_date"))
        prev_boards = int(initial_boards.get(str(symbol), 0))
        prev_date: date | None = None
        limit_dates: list[date] = []
        for row in group.to_dict(orient="records"):
            trade_date = row["trade_date"]
            if prev_date is not None:
                try:
                    expected_next = calendar.next_trading_day(prev_date)
                except ValueError:
                    expected_next = None
                if trade_date != expected_next:
                    prev_boards = 0
            if prev_date is None and trade_date != global_first:
                prev_boards = 0
            if list_date is None:
                list_days = 0
            elif cal_first is not None and list_date < cal_first:
                list_days = 9999
            else:
                list_days = calendar.count_trading_days(list_date, trade_date)
            is_st = _as_bool(row.get("is_st"))
            pct = None if list_date is None else limit_pct(str(symbol), is_st, list_days)
            status = classify_bar(row["high"], row["close"], row["pre_close"], pct)
            boards = next_consecutive_boards(prev_boards, status)
            prev_boards = boards
            prev_date = trade_date
            if status is None:
                continue
            if status == "涨停":
                limit_dates.append(trade_date)
            try:
                window_start = calendar.shift(trade_date, -9)
            except ValueError:
                window_start = cal_first or trade_date
            zt_count = sum(1 for d in limit_dates if window_start <= d <= trade_date)
            up, down = limit_prices(row["pre_close"], pct) if pct is not None else (None, None)
            pre_close = row["pre_close"]
            pct_chg = round((row["close"] / pre_close - 1) * 100, 2) if pre_close else None
            amplitude = (
                round((row["high"] - row["low"]) / pre_close * 100, 2) if pre_close else None
            )
            out_rows.append(
                {
                    "symbol": symbol,
                    "trade_date": trade_date,
                    "name": row.get("name") or m.get("name"),
                    "board": board,
                    "is_st": is_st,
                    "list_days": list_days,
                    "close": row["close"],
                    "pct_chg": pct_chg,
                    "open": row["open"],
                    "high": row["high"],
                    "low": row["low"],
                    "pre_close": pre_close,
                    "amplitude": amplitude,
                    "volume": row.get("volume"),
                    "amount": row.get("amount"),
                    "turnover_rate": row.get("turnover_rate"),
                    "volume_ratio": row.get("volume_ratio"),
                    "total_mv": row.get("total_mv"),
                    "circ_mv": row.get("circ_mv"),
                    "pe_ttm": row.get("pe_ttm"),
                    "pb_mrq": row.get("pb_mrq"),
                    "industry": industry,
                    "limit_status": status,
                    "consecutive_boards": boards,
                    "limit_up_price": up,
                    "limit_down_price": down,
                    "zt_count_10d": zt_count,
                    **_ENRICH_DEFAULTS,
                }
            )
    if not out_rows:
        return pd.DataFrame(columns=LIMIT_COLUMNS)
    return pd.DataFrame(out_rows)[LIMIT_COLUMNS].reset_index(drop=True)
