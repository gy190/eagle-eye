import logging
import time
from datetime import date

import pandas as pd

from eagle_eye.core.data.sources.base import retry
from eagle_eye.core.symbols import normalize_symbol

logger = logging.getLogger(__name__)

SPOT_COLUMNS = [
    "symbol",
    "name",
    "close",
    "pct_chg",
    "open",
    "high",
    "low",
    "pre_close",
    "volume",
    "amount",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "pe_ttm",
    "pb_mrq",
    "is_st",
]
ZT_POOL_COLUMNS = [
    "symbol",
    "seal_amount",
    "first_seal_time",
    "last_seal_time",
    "open_times",
    "zt_stat",
    "consecutive_boards",
    "industry",
]
DT_POOL_COLUMNS = ["symbol", "seal_amount", "last_seal_time"]
ZB_POOL_COLUMNS = ["symbol", "open_times"]
INDEX_COLUMNS = ["trade_date", "open", "high", "low", "close", "volume", "amount"]
INDUSTRY_COLUMNS = ["symbol", "industry"]
CONCEPT_COLUMNS = ["symbol", "concept"]
SHARE_CAPITAL_COLUMNS = ["symbol", "change_date", "total_shares", "float_shares"]


def _empty(columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(columns=columns)


def _to_symbol_or_none(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return normalize_symbol(str(value).split(".")[0].strip())
    except (ValueError, TypeError):
        return None


def _col(raw: pd.DataFrame, name: str) -> pd.Series:
    if name in raw.columns:
        return raw[name]
    return pd.Series([None] * len(raw), index=raw.index)


def _num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def normalize_spot_df(raw: pd.DataFrame | None) -> pd.DataFrame:
    if raw is None or raw.empty:
        return _empty(SPOT_COLUMNS)
    df = pd.DataFrame(index=raw.index)
    df["symbol"] = [_to_symbol_or_none(v) for v in _col(raw, "代码")]
    df["name"] = _col(raw, "名称").astype("string")
    df["close"] = _num(_col(raw, "最新价"))
    df["pct_chg"] = _num(_col(raw, "涨跌幅"))
    df["open"] = _num(_col(raw, "今开"))
    df["high"] = _num(_col(raw, "最高"))
    df["low"] = _num(_col(raw, "最低"))
    df["pre_close"] = _num(_col(raw, "昨收"))
    df["volume"] = _num(_col(raw, "成交量")) * 100
    df["amount"] = _num(_col(raw, "成交额"))
    df["turnover_rate"] = _num(_col(raw, "换手率"))
    df["volume_ratio"] = _num(_col(raw, "量比"))
    df["total_mv"] = _num(_col(raw, "总市值"))
    df["circ_mv"] = _num(_col(raw, "流通市值"))
    df["pe_ttm"] = _num(_col(raw, "市盈率-动态"))
    df["pb_mrq"] = _num(_col(raw, "市净率"))
    df["is_st"] = df["name"].fillna("").str.contains("ST|退", regex=True)
    df = df[df["symbol"].notna()].reset_index(drop=True)
    return df[SPOT_COLUMNS]


def normalize_zt_pool(raw: pd.DataFrame | None) -> pd.DataFrame:
    if raw is None or raw.empty:
        return _empty(ZT_POOL_COLUMNS)
    df = pd.DataFrame(index=raw.index)
    df["symbol"] = [_to_symbol_or_none(v) for v in _col(raw, "代码")]
    df["seal_amount"] = _num(_col(raw, "封板资金"))
    df["first_seal_time"] = _col(raw, "首次封板时间")
    df["last_seal_time"] = _col(raw, "最后封板时间")
    df["open_times"] = _num(_col(raw, "炸板次数"))
    df["zt_stat"] = _col(raw, "涨停统计")
    df["consecutive_boards"] = _num(_col(raw, "连板数")).fillna(0).astype(int)
    df["industry"] = _col(raw, "所属行业")
    df = df[df["symbol"].notna()].reset_index(drop=True)
    return df[ZT_POOL_COLUMNS]


def normalize_dt_pool(raw: pd.DataFrame | None) -> pd.DataFrame:
    if raw is None or raw.empty:
        return _empty(DT_POOL_COLUMNS)
    df = pd.DataFrame(index=raw.index)
    df["symbol"] = [_to_symbol_or_none(v) for v in _col(raw, "代码")]
    seal = _col(raw, "封单资金")
    if seal.isna().all():
        seal = _col(raw, "封板资金")
    df["seal_amount"] = _num(seal)
    df["last_seal_time"] = _col(raw, "最后封板时间")
    df = df[df["symbol"].notna()].reset_index(drop=True)
    return df[DT_POOL_COLUMNS]


def normalize_zb_pool(raw: pd.DataFrame | None) -> pd.DataFrame:
    if raw is None or raw.empty:
        return _empty(ZB_POOL_COLUMNS)
    df = pd.DataFrame(index=raw.index)
    df["symbol"] = [_to_symbol_or_none(v) for v in _col(raw, "代码")]
    df["open_times"] = _num(_col(raw, "炸板次数"))
    df = df[df["symbol"].notna()].reset_index(drop=True)
    return df[ZB_POOL_COLUMNS]


def normalize_index_daily(raw: pd.DataFrame | None) -> pd.DataFrame:
    if raw is None or raw.empty:
        return _empty(INDEX_COLUMNS)
    df = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(_col(raw, "日期"), errors="coerce").dt.date,
            "open": _num(_col(raw, "开盘")),
            "high": _num(_col(raw, "最高")),
            "low": _num(_col(raw, "最低")),
            "close": _num(_col(raw, "收盘")),
            "volume": _num(_col(raw, "成交量")),
            "amount": _num(_col(raw, "成交额")),
        }
    )
    return df.dropna(subset=["trade_date"])[INDEX_COLUMNS].reset_index(drop=True)


class AkShareSnapshotSource:
    @retry(times=3)
    def fetch_spot(self) -> pd.DataFrame:
        import akshare as ak

        return normalize_spot_df(ak.stock_zh_a_spot_em())

    def fetch_zt_pool(self, trade_date: date) -> pd.DataFrame:
        try:
            import akshare as ak

            raw = ak.stock_zt_pool_em(date=trade_date.strftime("%Y%m%d"))
            return normalize_zt_pool(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_zt_pool(%s) failed: %s", trade_date, exc)
            return _empty(ZT_POOL_COLUMNS)

    def fetch_dt_pool(self, trade_date: date) -> pd.DataFrame:
        try:
            import akshare as ak

            raw = ak.stock_zt_pool_dtgc_em(date=trade_date.strftime("%Y%m%d"))
            return normalize_dt_pool(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_dt_pool(%s) failed: %s", trade_date, exc)
            return _empty(DT_POOL_COLUMNS)

    def fetch_zb_pool(self, trade_date: date) -> pd.DataFrame:
        try:
            import akshare as ak

            raw = ak.stock_zt_pool_zbgc_em(date=trade_date.strftime("%Y%m%d"))
            return normalize_zb_pool(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_zb_pool(%s) failed: %s", trade_date, exc)
            return _empty(ZB_POOL_COLUMNS)

    def fetch_index_daily(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        try:
            import akshare as ak

            code = normalize_symbol(symbol).split(".")[0]
            raw = ak.index_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
            )
            return normalize_index_daily(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_index_daily(%s) failed: %s", symbol, exc)
            return _empty(INDEX_COLUMNS)


@retry(times=3)
def fetch_trade_calendar() -> list[date]:
    import akshare as ak

    raw = ak.tool_trade_date_hist_sina()
    col = raw.columns[0]
    return sorted(pd.to_datetime(raw[col], errors="coerce").dropna().dt.date.tolist())


def fetch_industry_map(pause: float = 0.3) -> pd.DataFrame:
    import akshare as ak

    rows: list[dict[str, str]] = []
    boards = ak.stock_board_industry_name_em()
    for name in boards["板块名称"].tolist():
        try:
            cons = ak.stock_board_industry_cons_em(symbol=name)
            for code in cons["代码"].tolist():
                sym = _to_symbol_or_none(code)
                if sym:
                    rows.append({"symbol": sym, "industry": name})
        except Exception as exc:  # noqa: BLE001
            logger.warning("industry board %s failed: %s", name, exc)
        time.sleep(pause)
    return pd.DataFrame(rows, columns=INDUSTRY_COLUMNS)


def fetch_concept_map(pause: float = 0.3) -> pd.DataFrame:
    import akshare as ak

    rows: list[dict[str, str]] = []
    boards = ak.stock_board_concept_name_em()
    for name in boards["板块名称"].tolist():
        try:
            cons = ak.stock_board_concept_cons_em(symbol=name)
            for code in cons["代码"].tolist():
                sym = _to_symbol_or_none(code)
                if sym:
                    rows.append({"symbol": sym, "concept": name})
        except Exception as exc:  # noqa: BLE001
            logger.warning("concept board %s failed: %s", name, exc)
        time.sleep(pause)
    return pd.DataFrame(rows, columns=CONCEPT_COLUMNS)


def fetch_share_capital(symbol: str) -> pd.DataFrame:
    import akshare as ak

    code = normalize_symbol(symbol).split(".")[0]
    try:
        raw = ak.stock_share_change_cninfo(symbol=code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("fetch_share_capital(%s) failed: %s", code, exc)
        return _empty(SHARE_CAPITAL_COLUMNS)
    if raw is None or raw.empty:
        return _empty(SHARE_CAPITAL_COLUMNS)

    def pick(candidates: list[str]) -> pd.Series | None:
        for candidate in candidates:
            if candidate in raw.columns:
                return raw[candidate]
        return None

    date_col = pick(["变动日期", "公告日期", "change_date"])
    total_col = pick(["总股本", "总股本(股)", "total_shares"])
    float_col = pick(["流通A股", "已流通股份", "流通股本", "float_shares"])
    if date_col is None or total_col is None:
        return _empty(SHARE_CAPITAL_COLUMNS)
    df = pd.DataFrame(
        {
            "symbol": normalize_symbol(symbol),
            "change_date": pd.to_datetime(date_col, errors="coerce").dt.date,
            "total_shares": pd.to_numeric(total_col, errors="coerce"),
            "float_shares": pd.to_numeric(float_col, errors="coerce")
            if float_col is not None
            else float("nan"),
        }
    )
    return df.dropna(subset=["change_date"])[SHARE_CAPITAL_COLUMNS].reset_index(drop=True)
