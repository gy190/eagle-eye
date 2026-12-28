import logging
from contextlib import contextmanager
from datetime import date

import pandas as pd

from eagle_eye.core.data.sources.base import retry
from eagle_eye.core.symbols import board_of, normalize_symbol, to_baostock

logger = logging.getLogger(__name__)

DAILY_COLUMNS = [
    "symbol",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "volume",
    "amount",
    "adj_factor",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "pe_ttm",
    "pb_mrq",
    "is_st",
    "trade_status",
    "name",
]
BASIC_COLUMNS = ["symbol", "name", "board", "list_date"]

_DAILY_FIELDS = (
    "date,open,high,low,close,preclose,volume,amount,turn,tradestatus,pctChg,peTTM,pbMRQ,isST"
)


@contextmanager
def _bs_session():
    import baostock as bs

    lg = bs.login()
    if getattr(lg, "error_code", "0") != "0":
        raise RuntimeError(f"baostock login failed: {lg.error_msg}")
    try:
        yield bs
    finally:
        bs.logout()


def normalize_baostock_daily(
    raw: pd.DataFrame | None, hfq: pd.DataFrame | None, symbol: str
) -> pd.DataFrame:
    if raw is None or raw.empty:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    df = pd.DataFrame(index=raw.index)
    df["symbol"] = normalize_symbol(symbol)
    df["trade_date"] = pd.to_datetime(raw["date"], errors="coerce").dt.date
    for col in [
        "open",
        "high",
        "low",
        "close",
        "preclose",
        "volume",
        "amount",
        "turn",
        "peTTM",
        "pbMRQ",
    ]:
        df[col] = pd.to_numeric(raw[col], errors="coerce")
    df = df.rename(
        columns={
            "preclose": "pre_close",
            "turn": "turnover_rate",
            "peTTM": "pe_ttm",
            "pbMRQ": "pb_mrq",
        }
    )
    if "isST" in raw.columns:
        df["is_st"] = raw["isST"].astype(str).eq("1").to_numpy()
    else:
        df["is_st"] = False
    if "tradestatus" in raw.columns:
        df["trade_status"] = ["交易" if str(v) == "1" else "停牌" for v in raw["tradestatus"]]
    else:
        df["trade_status"] = "交易"
    price_cols = ["open", "high", "low", "close", "pre_close"]
    df = df.dropna(subset=price_cols)
    df = df[(df["close"] > 0) & (df["pre_close"] > 0)]
    df = df.dropna(subset=["trade_date"]).sort_values("trade_date").reset_index(drop=True)
    if df.empty:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    hfq_map: dict[date, float] = {}
    if hfq is not None and not hfq.empty:
        hfq_close = pd.to_numeric(hfq["close"], errors="coerce")
        dates = pd.to_datetime(hfq["date"], errors="coerce").dt.date
        hfq_map = {
            d: c for d, c in zip(dates, hfq_close, strict=False) if pd.notna(d) and pd.notna(c)
        }
    factors = []
    for d, c in zip(df["trade_date"], df["close"], strict=False):
        if d in hfq_map and pd.notna(c) and c > 0:
            factors.append(round(float(hfq_map[d]) / float(c), 6))
        else:
            factors.append(1.0)
    df["adj_factor"] = factors
    prev_mean = df["volume"].shift(1).rolling(5, min_periods=5).mean()
    df["volume_ratio"] = (df["volume"] / prev_mean).round(2)
    df["total_mv"] = float("nan")
    df["circ_mv"] = float("nan")
    df["name"] = None
    return df[DAILY_COLUMNS].reset_index(drop=True)


class BaoStockDailySource:
    def _query(
        self, bs, code: str, fields: str, start: date, end: date, adjustflag: str
    ) -> pd.DataFrame:
        rs = bs.query_history_k_data_plus(
            code,
            fields,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            frequency="d",
            adjustflag=adjustflag,
        )
        if rs.error_code != "0":
            raise RuntimeError(f"baostock query failed: {rs.error_msg}")
        rows = []
        while rs.next():
            rows.append(rs.get_row_data())
        return pd.DataFrame(rows, columns=rs.fields)

    @retry(times=3)
    def fetch_stock_basic(self) -> pd.DataFrame:
        with _bs_session() as bs:
            rs = bs.query_stock_basic()
            rows = []
            while rs.error_code == "0" and rs.next():
                row = rs.get_row_data()
                if len(row) > 4 and row[4] not in ("1",):
                    continue
                try:
                    sym = normalize_symbol(row[0])
                except ValueError:
                    continue
                list_dt = pd.to_datetime(row[2], errors="coerce")
                rows.append(
                    {
                        "symbol": sym,
                        "name": row[1],
                        "board": board_of(sym),
                        "list_date": list_dt.date() if pd.notna(list_dt) else None,
                    }
                )
        return pd.DataFrame(rows, columns=BASIC_COLUMNS)

    @retry(times=3)
    def fetch_daily(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        code = to_baostock(symbol)
        with _bs_session() as bs:
            raw = self._query(bs, code, _DAILY_FIELDS, start, end, "3")
            hfq = self._query(bs, code, "date,close", start, end, "1")
        return normalize_baostock_daily(raw, hfq, symbol)
